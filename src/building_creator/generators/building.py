"""Universal component realization. Domain input produces meshes, never Blender writes."""
import math
import copy
import itertools
import json
from building_creator.core.contracts.generation import GenerationPlan, PlannedComponent
from building_creator.core.dependency.graph import DependencyGraph
from building_creator.generators.geometry import box, prism, tube, combine
from building_creator.generators.mep.routing import route,blocked
from building_creator.core.rules import apply_rules
from building_creator.core.distribution import apply_distributions
from building_creator.core.semantic.spatial import clearance_bounds,transform_point
from building_creator.generators.roof.drainage import solve_drainage
from building_creator.core.values import seed_for,digest
from building_creator.generators.site.footprint import setback


def _primary_mass(components):
    candidates=[c for c in components.values() if c['component_type']=='MASSING' and not c['parameters'].get('detail_volume')]
    return min(candidates,key=lambda c:(c['semantic']!='BUILDING.MASSING',c['component_id'])) if candidates else None


def massing_point(point, floor_height, floors, taper=0, offset=0):
    """Continuous world-space envelope shared by levels and hosted components."""
    level=max(0,min(floors,point[2]/floor_height))
    scale=max(.2,1-taper*level/max(floors,1))
    return [point[0]*scale+offset*level,point[1]*scale,point[2]]


def mesh_collision_regions(component,geometry):
    """World AABBs of connected mesh islands; never fill an entire massing volume."""
    if geometry.get('kind')!='MESH' or geometry.get('visible') is False:
        return []
    vertices=geometry['vertices']; parents=list(range(len(vertices)))
    def root(index):
        while parents[index]!=index:
            parents[index]=parents[parents[index]]; index=parents[index]
        return index
    used=set()
    for face in geometry['faces']:
        if not face:
            continue
        used.update(face)
        anchor=root(face[0])
        for index in face[1:]:
            parents[root(index)]=anchor
    groups={}
    for index in sorted(used):
        point=transform_point(vertices[index],component['transform'])
        key=root(index)
        if key not in groups:
            groups[key]=[point[:],point[:]]
        else:
            for axis in range(3):
                groups[key][0][axis]=min(groups[key][0][axis],point[axis])
                groups[key][1][axis]=max(groups[key][1][axis],point[axis])
    if component['component_type'] in ('ROOF','FIXTURE'):
        from building_creator.generators.mep.obstacles import MeshObstacle
        triangles={key:[] for key in groups}
        for face in geometry['faces']:
            points=[transform_point(vertices[index],component['transform']) for index in face]
            # Ear clipping in the face plane preserves courtyards in concave n-gons.
            normal=[0.,0.,0.]
            for a,b in zip(points,points[1:]+points[:1]):
                normal[0]+=(a[1]-b[1])*(a[2]+b[2])
                normal[1]+=(a[2]-b[2])*(a[0]+b[0])
                normal[2]+=(a[0]-b[0])*(a[1]+b[1])
            axis=max(range(3),key=lambda i:abs(normal[i]))
            axes=[i for i in range(3) if i!=axis]
            polygon=[[p[i] for i in axes] for p in points]
            area=sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(polygon,polygon[1:]+polygon[:1]))
            if abs(area)<1e-12:
                continue
            lookup={tuple(p):point for p,point in zip(polygon,points)}
            if area<0:
                polygon.reverse()
            triangles[root(face[0])].extend(tuple(lookup[tuple(p)] for p in tri) for tri in _triangles(polygon))
        groups={key:MeshObstacle(bounds,triangles[key]) for key,bounds in groups.items()}
    return [(component['component_id'],bounds) for _,bounds in sorted(groups.items())]


def _outside_route(start,end,obstacles,clearance,_local=True):
    """Bounded exterior detours when a dense visibility grid exceeds its budget."""
    def manhattan(a,b):
        for axes in itertools.permutations(range(3)):
            points=[list(a)]
            for axis in axes:
                point=points[-1][:]; point[axis]=b[axis]
                if point!=points[-1]:
                    points.append(point)
            if all(not blocked(a,b,obstacles,clearance) for a,b in zip(points,points[1:])):
                return points
        return None
    direct=manhattan(start,end)
    if direct is not None:
        return direct
    if _local:
        nearby=[]
        for distance in (.25,.5,1.):
            for axis in (2,1,0):
                for sign in (1,-1):
                    waypoint=list(start); waypoint[axis]+=sign*distance
                    if blocked(start,waypoint,obstacles,clearance):
                        continue
                    tail=manhattan(waypoint,end)
                    if tail is not None:
                        nearby.append([list(start),*tail])
        if nearby:
            return min(nearby,key=lambda points:(sum(math.dist(a,b) for a,b in zip(points,points[1:])),points))
    lows=[min([start[i],end[i]]+[low[i] for low,_ in obstacles])-clearance-.1 for i in range(3)]
    highs=[max([start[i],end[i]]+[high[i] for _,high in obstacles])+clearance+.1 for i in range(3)]
    candidates=[]
    for axis in (2,0,1):
        for boundary in (highs[axis],lows[axis]):
            a=list(start); b=list(end); a[axis]=boundary; b[axis]=boundary
            first,middle,last=manhattan(start,a),manhattan(a,b),manhattan(b,end)
            if first is not None and middle is not None and last is not None:
                candidate=first+middle[1:]+last[1:]
                candidates.append(candidate)
    if candidates:
        return min(candidates,key=lambda points:(sum(math.dist(a,b) for a,b in zip(points,points[1:])),points))
    if not _local:
        raise ValueError('No direct exterior detour')
    # A vent hood can overhang its port while a parapet blocks the outward ray.
    # Short clearance-safe doglegs leave that local pocket before taking a riser.
    for distance in (.25,.5,1.):
        for axis in (2,1,0):
            for sign in (1,-1):
                waypoint=list(start); waypoint[axis]+=sign*distance
                if blocked(start,waypoint,obstacles,clearance):
                    continue
                try:
                    tail=_outside_route(waypoint,end,obstacles,clearance,_local=False)
                except ValueError:
                    continue
                return [list(start),*tail]
    return route(start,end,obstacles,clearance=clearance)


def _port_escape(point,host,port,regions,clearance,components=None):
    """An explicit port authorizes only a short connection aperture in its host."""
    containing=[(cid,bounds) for cid,bounds in regions if blocked(point,point,[bounds],clearance)]
    if not containing:
        return list(point),[]
    allowed=set()
    current=host
    while current:
        cid=current.get('component_id')
        if cid:
            allowed.add(cid)
        parent=current.get('host_id')
        current=(components or {}).get(parent) if parent else None
    if any(cid not in allowed for cid,_ in containing):
        unrelated=[cid for cid,_ in containing if cid not in allowed]
        raise ValueError('MEP port intersects unrelated generated geometry: '+','.join(unrelated[:4]))
    if host['component_type']=='FIXTURE':
        # All pieces of the same equipment form its local connection aperture.
        containing=[(cid,bounds) for cid,bounds in regions if cid==host['component_id']]
    transform={**host['transform'],'position':[0,0,0]}
    direction=transform_point(port['direction'],transform)
    length=math.sqrt(sum(v*v for v in direction))
    if length<1e-10:
        raise ValueError('MEP connection port has no outward direction')
    direction=[v/length for v in direction]
    distance=0
    for _,(low,high) in containing:
        exits=[((high[i]+clearance-point[i]) if direction[i]>0 else (low[i]-clearance-point[i]))/direction[i]
               for i in range(3) if abs(direction[i])>1e-10]
        distance=max(distance,min(exits))
    if host['component_type']=='FIXTURE' and containing:
        low,high=0.,distance+.001
        for _ in range(32):
            middle=(low+high)/2
            candidate=[point[i]+direction[i]*middle for i in range(3)]
            if blocked(candidate,candidate,[bounds for _,bounds in containing],clearance):
                low=middle
            else:
                high=middle
        distance=high
    escape=[point[i]+direction[i]*(distance+.001) for i in range(3)]
    ignored={id(bounds) for _,bounds in containing}
    other=[bounds for _,bounds in regions if id(bounds) not in ignored]
    if blocked(point,escape,other,clearance):
        raise ValueError('MEP port aperture crosses unrelated geometry')
    return escape,[{'component_id':host['component_id'],'port_id':port['port_id'],'start':list(point),'end':escape}]


def _triangles(polygon):
    """Deterministic ear clipping of the validated CCW footprint."""
    remaining=list(range(len(polygon))); triangles=[]
    def cross(a,b,c):
        return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    while len(remaining)>3:
        for i,index in enumerate(remaining):
            a,b,c=remaining[i-1],index,remaining[(i+1)%len(remaining)]
            if cross(polygon[a],polygon[b],polygon[c])<=1e-10:
                continue
            if any(all(v>=-1e-10 for v in (cross(polygon[a],polygon[b],polygon[p]),
                        cross(polygon[b],polygon[c],polygon[p]),cross(polygon[c],polygon[a],polygon[p])))
                   for p in remaining if p not in (a,b,c)):
                continue
            triangles.append([polygon[a],polygon[b],polygon[c]])
            remaining.pop(i)
            break
        else:
            raise ValueError('Could not triangulate roof footprint')
    triangles.append([polygon[i] for i in remaining])
    return triangles


def _pitched_roof(polygon,slope):
    """Clip each footprint triangle at the ridge; concave courtyards stay open."""
    ridge=(min(v[1] for v in polygon)+max(v[1] for v in polygon))/2
    extent=(max(v[1] for v in polygon)-min(v[1] for v in polygon))/2
    def top(point):
        return [point[0],point[1],.18+(extent-abs(point[1]-ridge))*math.tan(math.radians(slope))]
    vertices=[]; faces=[]; indices={}; surface=[]; surface_ids={}; edges=set()
    def index(point):
        key=tuple(round(v,10) for v in point)
        if key not in indices:
            indices[key]=len(vertices); vertices.append(list(point))
        return indices[key]
    def clip(triangle,side):
        result=[]
        for a,b in zip(triangle,triangle[1:]+triangle[:1]):
            a_in=(a[1]-ridge)*side>=-1e-10; b_in=(b[1]-ridge)*side>=-1e-10
            if a_in:
                result.append(a)
            if a_in!=b_in:
                t=(ridge-a[1])/(b[1]-a[1])
                result.append([a[0]+t*(b[0]-a[0]),ridge])
        unique=[]
        for point in result:
            if not unique or math.dist(point,unique[-1])>1e-9:
                unique.append(point)
        if len(unique)>1 and math.dist(unique[0],unique[-1])<1e-9:
            unique.pop()
        return unique
    for triangle in _triangles(polygon):
        for side in (-1,1):
            polygon_piece=clip(triangle,side)
            if len(polygon_piece)<3:
                continue
            top_ids=[index(top(point)) for point in polygon_piece]
            faces.append(top_ids)
            local=[]
            for vertex_index in top_ids:
                if vertex_index not in surface_ids:
                    surface_ids[vertex_index]=len(surface); surface.append(vertices[vertex_index])
                local.append(surface_ids[vertex_index])
            edges.update(tuple(sorted((a,b))) for a,b in zip(local,local[1:]+local[:1]))
    for a,b in zip(polygon,polygon[1:]+polygon[:1]):
        faces.append([index([*a,0]),index([*b,0]),index(top(b)),index(top(a))])
    faces.append([index([*point,0]) for point in reversed(polygon)])
    return {'vertices':vertices,'faces':faces,'material':'roof'},surface,[list(edge) for edge in sorted(edges)]


def _envelope_mesh(geometry,component,doc):
    if component['parameters'].get('roof_detail_kind'):
        return geometry
    if any(key in component.get('extensions',{}) for key in ('org.buildingcreator.override','org.buildingcreator.fracture')):
        return geometry
    reference=component.get('extensions',{}).get('org.buildingcreator.authoring',{}).get('nominal_position')
    if reference is None or geometry['kind']!='MESH':
        return geometry
    if component['component_type'] not in ('FACADE','OPENING','EXTERIOR_STRUCTURE','RAILING','ROOF','DAMAGE'):
        return geometry
    mass=_primary_mass(doc['components'])
    if mass is None:
        return geometry
    parameters=mass['parameters']; taper=parameters.get('taper',0); offset=parameters.get('offset_x',0)
    if not taper and not offset:
        return geometry
    transform=component['transform']; original={**transform,'position':reference}
    q=transform['rotation_quaternion']; inverse={**transform,'position':[0,0,0],
                                              'rotation_quaternion':[q[0],-q[1],-q[2],-q[3]],'scale':[1,1,1]}
    def project(vertex):
        world=transform_point(vertex,original)
        mapped=massing_point(world,parameters.get('floor_height_m',3),parameters.get('floor_count',1),taper,offset)
        if component['component_type']=='ROOF':
            roof_level=parameters.get('floor_height_m',3)*parameters.get('floor_count',1)
            mapped[2]=roof_level+(world[2]-roof_level)*max(.2,1-taper)
        return transform_point([mapped[i]-transform['position'][i] for i in range(3)],inverse)
    geometry['vertices']=[project(vertex) for vertex in geometry['vertices']]
    geometry.setdefault('evidence',{})['massing_envelope']={'taper':taper,'offset_per_floor':offset}
    evidence=geometry['evidence']
    if component['component_type']=='ROOF':
        if 'detail_positions' in evidence:
            evidence['detail_positions']=[project(point) for point in evidence['detail_positions']]
        for key in ('low_points','drain_candidates'):
            if key in evidence.get('drainage',{}):
                evidence['drainage'][key]=[project(point) for point in evidence['drainage'][key]]
    return geometry


def control_dimensions(doc):
    mass=_primary_mass(doc['components'])
    mp=mass['parameters'] if mass else {}
    fh=mp.get('floor_height_m',mp.get('clear_height_m',3)); floors=mp.get('floor_count',1)
    return fh,floors


def component_controls(component, doc, *, dimensions=None):
    """Resolve rules/distributions against one slot without changing source data."""
    fh,floors=dimensions if dimensions is not None else control_dimensions(doc)
    p=component['parameters']; position=component['transform']['position']
    values={'window.probability':1.,'roof.detail_density':1.,'fixture.density':1.,'fixture.scale':1.,
            **doc['parameters'],'component.semantic':component['semantic'],
            'floor.index':max(1,int(position[2]/fh)+1),
            'floor.normalized_height':max(0,min(1,position[2]/max(fh*floors,1))),
            'facade.orientation':p.get('orientation',0),'window.width':p.get('width_m',1.2)}
    resolved=apply_rules(list(doc['rules'].values()),values).values
    relevant=[d for d in doc['distributions'].values() if
              (d['output_ref'].startswith('window.') and 'WINDOW' in component['semantic']) or
              (d['output_ref'].startswith('roof.') and component['component_type']=='ROOF') or
              (d['output_ref'].startswith('fixture.') and component['component_type']=='FIXTURE')]
    resolved=apply_distributions(relevant,resolved,seed=component.get('seed',0),mask_rules=doc['rules'])
    return values,resolved


def population_selected(component, controls):
    """Stable independent Bernoulli slot selection; insertion order has no effect."""
    key=('window.probability' if 'WINDOW' in component['semantic'] else
         'fixture.density' if component['component_type']=='FIXTURE' else None)
    if key is None:
        return True
    probability=controls[key]
    if type(probability) not in (int,float) or not math.isfinite(probability) or not 0<=probability<=1:
        raise ValueError(f'{key} must be within [0, 1]')
    return seed_for(component.get('seed',0),'population',component['component_id'],key)/2**64 < probability


def preserve_population(component,doc):
    state=component['state']
    stage=component.get('extensions',{}).get('org.buildingcreator.authoring',{}).get('stage')
    return (doc['parameters'].get('authoring.mode') in ('EXACT','MANUAL') or
            doc['asset_bindings'].get(component['component_id'],{}).get('binding_mode')=='EXACT' or
            state['generation']=='DETACHED' or state['override']!='NONE' or state['lock']=='LOCKED' or
            any(s['stage_type']==stage and s['state']=='LOCKED' for s in doc['stage_graph']['nodes'].values()))


class GeneratorRegistry:
    def __init__(self):
        self.providers = {}

    def register(self, key, provider):
        if key in self.providers:
            raise ValueError('Generator already registered: ' + key)
        self.providers[key] = provider

    def unregister(self, key):
        del self.providers[key]


class BuildingGenerator:
    def __init__(self, registry=None):
        self.registry = registry or GeneratorRegistry()

    def generate(self, context):
        blueprint = context.blueprint
        if blueprint.read_only:
            raise ValueError('Future Blueprint cannot be regenerated')
        from building_creator.core.design_identity import KEY,rebase,mapping,visit
        origin=blueprint.to_dict().get('extensions',{}).get(KEY,{})
        if blueprint.to_dict()['generator'].get('generator_api_version') in (2,3,4,5) and origin['building_id']!=blueprint.building_id:
            from building_creator.core.contracts.generation import GenerationContext
            from building_creator.core.values import canonical_json
            ids=mapping(blueprint.to_dict(),origin['building_id']);projected=rebase(blueprint,origin['building_id'])
            assets=tuple((ids.get(cid,cid),canonical_json(visit(json.loads(raw),ids))) for cid,raw in context.asset_geometry)
            plan=self.generate(GenerationContext(projected,context.profile_parameters,assets))
            return rebase(projected,blueprint.building_id,plan,restore={v:k for k,v in ids.items()})[1]
        doc = blueprint.to_dict()
        # Rule/distribution results are derived views; canonical inputs remain untouched.
        suppressed=set()
        dimensions=control_dimensions(doc)
        for component in doc['components'].values():
            p=component['parameters']
            rule_context,resolved=component_controls(component,doc,dimensions=dimensions)
            if not preserve_population(component,doc) and not population_selected(component,resolved):
                suppressed.add(component['component_id'])
            if 'WINDOW' in component['semantic']:
                p['width_m']=max(.15,resolved['window.width'])
                if p.get('facade_rect'):
                    r=p['facade_rect']; center=(r[0]+r[2])/2
                    p['facade_rect']=[center-p['width_m']/2,r[1],center+p['width_m']/2,r[3]]
            p['rule_values']={key:value for key,value in resolved.items() if key not in rule_context or value!=rule_context[key]}
            if component['component_type']=='FIXTURE':
                scale=resolved['fixture.scale']
                if type(scale) not in (int,float) or not math.isfinite(scale) or scale<=0:
                    raise ValueError('fixture.scale must be positive and finite')
                p['resolved_scale']=scale
                for point in component['anchors']+component['ports']:
                    point['transform']['position']=[value*scale for value in point['transform']['position']]
                for clearance in component['clearances']:
                    clearance['transform']['position']=[value*scale for value in clearance['transform']['position']]
                    if 'dimensions' in clearance:
                        clearance['dimensions']=[value*scale for value in clearance['dimensions']]
            if component['component_type']=='ROOF':
                density=resolved['roof.detail_density']
                if type(density) not in (int,float) or not math.isfinite(density) or not 0<=density<=1:
                    raise ValueError('roof.detail_density must be within [0, 1]')
                p['resolved_detail_density']=density
        while True:
            descendants={cid for cid,c in doc['components'].items() if not preserve_population(c,doc) and
                         (c.get('host_id') in suppressed or any(d['target_component_id'] in suppressed
                          for d in c['dependencies'] if d.get('required',True)))}
            if descendants.issubset(suppressed):
                break
            suppressed.update(descendants)
        for cid in suppressed:
            doc['components'][cid]['parameters']['population_suppressed']=True
        components = doc['components']
        if doc.get('extensions',{}).get('org.buildingcreator.architecture'):
            from building_creator.profiles.kit_assembly import validate_openings
            validate_openings(components)
        stages=doc['stage_graph']['nodes']
        stage_order=DependencyGraph({key:s['depends_on'] for key,s in stages.items()}).order
        ranks={stages[key]['stage_type']:i for i,key in enumerate(stage_order)}
        priorities={key:ranks.get(c.get('extensions',{}).get('org.buildingcreator.authoring',{}).get('stage',
                        {'FOOTPRINT':'SITE','OPENING':'OPENINGS','EXTERIOR_STRUCTURE':'EXTERIOR','MEP_ROUTE':'MEP'}.get(c['component_type'],c['component_type'])),0)
                    for key,c in components.items()}
        graph = DependencyGraph({k: ([c['host_id']] if c.get('host_id') else []) +
                                [d['target_component_id'] for d in c['dependencies'] if d.get('required',True)]
                                 for k,c in components.items()},priority=priorities)
        planned = []; collision_regions=[]
        asset_geometry={cid:json.loads(payload) for cid,payload in getattr(context,'asset_geometry',())}
        from building_creator.core.asset_image_aliases import aliases
        asset_aliases=aliases(doc)
        for key in graph.order:
            component = components[key]
            generator = component.get('generator') or {}
            provider = self.registry.providers.get(generator.get('id'))
            if component.get('extensions',{}).get('org.buildingcreator.override'):
                geometry=copy.deepcopy(component['extensions']['org.buildingcreator.override']['geometry'])
            elif key in asset_geometry:
                geometry=copy.deepcopy(asset_geometry[key])
                if geometry.get('kind')=='MATERIAL':
                    geometry=self.geometry(component,doc,collision_regions=collision_regions)
                    geometry['asset_binding']=asset_geometry[key].get('asset_binding')
                if component['component_type']=='FIXTURE' and asset_geometry[key].get('kind')=='MESH':
                    scale=component['parameters'].get('resolved_scale',1)
                    if geometry.get('kind')=='MESH':
                        geometry['vertices']=[[value*scale for value in point] for point in geometry['vertices']]
            elif provider:
                if hasattr(provider,'generate'):
                    provided=provider.generate(context)
                    if not isinstance(provided,GenerationPlan) or provided.building_id!=blueprint.building_id or key not in provided.component_index:
                        raise ValueError('Plugin generator postcondition failed')
                    geometry=provided.component_index[key].payload['geometry']
                else:
                    geometry = provider(component, doc)
            elif generator and not generator['id'].startswith('org.buildingcreator.'):
                raise ValueError('Missing generator; preserve existing realization: ' + generator['id'])
            else:
                geometry = self.geometry(component, doc, collision_regions=collision_regions)
            if key not in asset_geometry or asset_geometry[key].get('kind')=='MATERIAL':
                geometry=_envelope_mesh(geometry,component,doc)
            if key in suppressed:
                geometry['visible']=False
            geometry['appearance'] = {k:v for k,v in doc['parameters'].items()
                                      if k.startswith(('material.','aging.','lighting.'))}
            if component['component_type']=='VEGETATION' and component['parameters'].get('style') in ('URBAN','PAINTERLY'):
                geometry['appearance']['material.foliage_palette']=doc['parameters'].get('vegetation.palette','CITY')
            if key in asset_geometry and asset_geometry[key].get('kind')=='MATERIAL':
                static=asset_geometry[key].get('material_resources',{})
                if static:
                    if set(static)!={'asset'}:raise ValueError('Static material Asset needs one explicit material resource')
                    geometry['material_resources']={role:static['asset'] for role in geometry['materials']}
                geometry['appearance'].update(asset_geometry[key]['appearance'])
                for field,value in geometry['appearance'].items():
                    if field in ('material.texture_color_image','material.texture_roughness_image','material.texture_normal_image','material.texture_height_image') and value in asset_aliases:
                        geometry['appearance'][field]=asset_aliases[value]
                geometry['appearance']['material.override_all']=True
                if geometry['appearance'].get('material.surface_version')==2 and geometry['appearance'].get('material.wall_texture') in ('IMAGE','TRIM'):
                    # Explicit plan marker makes older unaffected realizations
                    # reconcile as a real change before image application.
                    geometry['appearance']['material.asset_texture_contract']=1
                geometry['appearance']['material.mode']=asset_geometry[key]['appearance'].get('material.style','PBR')
                geometry['appearance']['aging.strength']=0
            if component.get('extensions',{}).get('org.buildingcreator.simulation',{}).get('hidden'):
                geometry['visible']=False
            from building_creator.generators.surfaces import validate_surface,trim_rows
            validate_surface(geometry['appearance'])
            rows=trim_rows(geometry,geometry['appearance'])
            if rows is not None:
                geometry['surface_trim_rows']=rows
            planned.append(PlannedComponent.create(component,geometry))
            if component['component_type'] in ('MASSING','FACADE','OPENING','EXTERIOR_STRUCTURE','RAILING','ROOF','FIXTURE'):
                collision_regions.extend(mesh_collision_regions(component,geometry))
        return GenerationPlan(blueprint.building_id, blueprint.hash, tuple(planned))

    def geometry(self, c, doc, *, collision_regions=()):
        fracture=c.get('extensions',{}).get('org.buildingcreator.fracture')
        if fracture:
            return copy.deepcopy(fracture['geometry'])
        override=c.get('extensions',{}).get('org.buildingcreator.override')
        if override:
            return copy.deepcopy(override['geometry'])
        p, typ = c['parameters'], c['component_type']
        if p.get('kit_kind'):
            from building_creator.generators.facade.kit_modules import geometry
            return geometry(c,doc)
        if p.get('roof_detail_kind'):
            from building_creator.generators.roof.details import geometry as roof_detail_geometry
            return roof_detail_geometry(p)
        components = doc['components']
        foot = next((x for x in components.values() if x['component_type']=='FOOTPRINT'), None)
        fp = foot['parameters'] if foot else {}
        width, depth = fp.get('width_m',18), fp.get('depth_m',10)
        mass = _primary_mass(components)
        mp = mass['parameters'] if mass else {}
        floors, height = int(mp.get('floor_count',1)), mp.get('floor_height_m',mp.get('clear_height_m',3))
        total = floors*height
        parts, evidence = [], {}
        if typ == 'FOOTPRINT':
            polygon = p.get('polygon', [[-width/2,-depth/2],[width/2,-depth/2],[width/2,depth/2],[-width/2,depth/2]])
            parts.append(prism(polygon,-p.get('foundation_depth_m',.3),0,'foundation'))
        elif typ == 'MASSING':
            detail=bool(p.get('detail_volume'))
            if detail:
                floors=int(p.get('floor_count',1)); height=p.get('floor_height_m',3); total=floors*height
            base_polygon=(p['polygon'] if detail else fp.get('polygon',
                          [[-width/2,-depth/2],[width/2,-depth/2],[width/2,depth/2],[-width/2,depth/2]]))
            mass_taper=0 if detail else p.get('taper',0)
            mass_offset=0 if detail else p.get('offset_x',0)
            for floor in range(floors+1):
                taper = max(.2, 1-mass_taper*floor/max(floors,1))
                polygon=[[x*taper+mass_offset*floor,y*taper] for x,y in base_polygon]
                parts.append(prism(polygon,floor*height-.09,floor*height+.09,'slab'))
            original_polygon=base_polygon
            if detail:
                width=max(v[0] for v in base_polygon)-min(v[0] for v in base_polygon)
                depth=max(v[1] for v in base_polygon)-min(v[1] for v in base_polygon)
            supports=[]
            if p.get('columns_enabled',True):
                inset=min(p.get('column_inset_m',.2),width/10,depth/10)
                supports=setback(original_polygon,inset)
                column_width=min(p.get('column_width_m',.12),width/20,depth/20)
                for x,y in supports:
                    column=box((column_width,column_width,total),(x,y,total/2),'structure')
                    column['vertices']=[massing_point(v,height,floors,mass_taper,mass_offset) for v in column['vertices']]
                    parts.append(column)
            if detail and p.get('enclosed',True):
                wall_thickness=min(.18,width/20,depth/20)
                for a,b in zip(base_polygon,base_polygon[1:]+base_polygon[:1]):
                    dx,dy=b[0]-a[0],b[1]-a[1]; length=math.hypot(dx,dy)
                    nx,ny=-dy/length*wall_thickness,dx/length*wall_thickness
                    wall=[a,b,[b[0]+nx,b[1]+ny],[a[0]+nx,a[1]+ny]]
                    parts.append(prism(wall,0,total,'wall'))
            evidence = {'floor_levels':[i*height for i in range(floors+1)],
                        'structural_grid':[-width/2,0,width/2], 'core_bounds':[-1,-1,1,1],
                        'vertical_circulation_candidates':[[0,0,0]], 'structural_role':'LOAD_BEARING'}
            evidence['column_centers']=supports
            if detail:
                evidence.update(detail_volume=True,massing_family=p.get('massing_family','CUSTOM'),
                                enclosed=p.get('enclosed',True),interior_generation=False,
                                building_floor_levels=[c['transform']['position'][2]+i*height for i in range(floors+1)])
        elif typ == 'FACADE':
            w, h = p.get('width_m',width), p.get('height_m',total)
            openings = [x for x in components.values() if x.get('host_id') == c['component_id'] and x['component_type']=='OPENING'
                        and not x['parameters'].get('population_suppressed')]
            # Exact rectangular subdivision leaves actual openings in the facade mesh.
            holes = [x['parameters'].get('facade_rect') for x in openings if x['parameters'].get('facade_rect')]
            if not holes:
                for opening in openings:
                    op = opening['parameters']; pos=opening['transform']['position']; org=c['transform']['position']
                    holes.append([pos[0]-org[0]-op.get('width_m',1.2)/2,pos[2]-org[2]-op.get('height_m',1.5)/2,
                                  pos[0]-org[0]+op.get('width_m',1.2)/2,pos[2]-org[2]+op.get('height_m',1.5)/2])
            damage_holes=[x['parameters']['facade_rect'] for x in components.values() if
                          x.get('host_id')==c['component_id'] and x['component_type']=='DAMAGE' and
                          x['parameters'].get('failure_state','').upper() in ('BREACH','COLLAPSE','COLLAPSED')
                          and x['parameters'].get('facade_rect')]
            damage_holes.sort()
            holes=sorted(holes+damage_holes)
            xs = sorted({-w/2,w/2} | {max(-w/2,min(w/2,r[i])) for r in holes for i in (0,2)})
            zs = sorted({0,h} | {max(0,min(h,r[i])) for r in holes for i in (1,3)})
            for a,b in zip(xs,xs[1:]):
                for low,high in zip(zs,zs[1:]):
                    if b-a > 1e-8 and high-low > 1e-8 and not any(r[0]<(a+b)/2<r[2] and r[1]<(low+high)/2<r[3] for r in holes):
                        parts.append(box((b-a,.2,high-low),((a+b)/2,0,(low+high)/2)))
            evidence={'opening_rectangles':holes, 'damage_rectangles':damage_holes,
                      'orientation_space':'U_V_N', 'bay_count':p.get('bay_count',4)}
        elif typ == 'OPENING':
            w,h = p.get('width_m',1.2),p.get('height_m',1.5)
            frame = p.get('frame_m',.07)
            if p.get('entrance_profile'):
                from building_creator.generators.openings.entrance import entrance
                return entrance(w,h,frame,p['entrance_profile'])
            if w<=2*frame or h<=2*frame:
                raise ValueError('Opening frame exceeds dimensions')
            for x in (-w/2+frame/2,w/2-frame/2):
                parts.append(box((frame,.24,h),(x,0,0),'frame'))
            for z in (-h/2+frame/2,h/2-frame/2):
                parts.append(box((w-2*frame,.24,frame),(0,0,z),'frame'))
            door = 'DOOR' in c['semantic'] or 'LOADING' in c['semantic'] or 'GARAGE' in c['semantic']
            louver='VENT' in c['semantic'] or 'LOUVER' in c['semantic']
            proxy=not door and not louver and p.get('interior_proxy',True)
            if louver:
                count=p.get('louver_count',max(2,math.ceil((h-2*frame)/.15)))
                angle=p.get('louver_angle_deg',30); blade_depth=p.get('louver_depth_m',.16)
                if type(count) is not int or not 1<=count<=256 or not math.isfinite(angle) or not -80<=angle<=80 or not math.isfinite(blade_depth) or blade_depth<=0:
                    raise ValueError('Invalid louver count, angle or depth')
                angle=math.radians(angle)
                for index in range(count):
                    center=-h/2+frame+(index+.5)*(h-2*frame)/count
                    blade=box((w-2*frame,blade_depth,min(.025,(h-2*frame)/count*.2)),material='metal')
                    blade['vertices']=[[x,y*math.cos(angle)-z*math.sin(angle),
                                        center+y*math.sin(angle)+z*math.cos(angle)] for x,y,z in blade['vertices']]
                    parts.append(blade)
                if p.get('vent_backing',False):
                    parts.append(box((w-2*frame,.02,h-2*frame),(0,.15,0),'metal'))
            else:
                panel_material=p.get('panel_material','door' if door else 'glass')
                panel_depth=p.get('panel_depth_m',.025)
                if not isinstance(panel_material,str) or not panel_material or not math.isfinite(panel_depth) or panel_depth<=0:
                    raise ValueError('Invalid opening panel material/depth')
                parts.append(box((w-2*frame,panel_depth,h-2*frame),(0,.06,0),panel_material))
                for m in range(1,int(p.get('mullions',1))+1):
                    parts.append(box((frame*.6,.15,h-2*frame),(-w/2+m*w/(p.get('mullions',1)+1),0,0),'frame'))
            if proxy:
                parts.append(box((w-2*frame,.03,h-2*frame),(0,.35,0),'interior'))
            evidence={'interior_proxy':proxy, 'opening_class':c['semantic'],'louver_count':count if louver else 0}
        elif typ in ('EXTERIOR_STRUCTURE','RAILING'):
            if not c.get('host_id'):
                raise ValueError('Exterior structure/railing requires a host')
            w,d = p.get('width_m',3),p.get('depth_m',1.5)
            if typ != 'RAILING':
                parts.append(box((w,d,.18),(0,0,0),'slab'))
            if p.get('railing',True) or typ=='RAILING':
                edges=p.get('edges',[[[-w/2,d/2,0],[-w/2,-d/2,0],[w/2,-d/2,0],[w/2,d/2,0]]])
                for edge in edges:
                    parts.append(tube([[x,y,z+1.05] for x,y,z in edge],.025))
                    for a,b in zip(edge,edge[1:]):
                        count=max(1,math.ceil(math.dist(a,b)/.15))
                        for j in range(count+1):
                            pt=[a[i]+(b[i]-a[i])*j/count for i in range(3)]
                            parts.append(tube([pt,[pt[0],pt[1],pt[2]+1.05]],.012))
            if p.get('stairs'):
                if 'step_rise_total_m' in p:
                    rise=p['step_rise_total_m']; stair_w=p.get('stair_width_m',w/2)
                    for i in range(3):
                        height=rise*(i+1)/3
                        parts.append(box((stair_w,.28,height),(0,-d/2-.28*(2.5-i),height/2),'slab'))
                else:
                    for i in range(5):
                        parts.append(box((w/2,.28,.16*(i+1)),(0,-d/2-.28*(5-i),-.4+.08*(i+1)),'slab'))
            if p.get('canopy'):
                support_height=p.get('support_height_m',2.6); support_width=p.get('support_width_m',.08)
                if not all(type(v) in (int,float) and math.isfinite(v) and v>0 for v in (support_height,support_width)):
                    raise ValueError('Canopy supports require positive finite dimensions')
                for x in (-w/2+support_width,w/2-support_width):
                    parts.append(box((support_width,support_width,support_height),
                                     (x,-d/2+support_width,-support_height/2),'structure'))
                evidence={'canopy':True,'support_height_m':support_height,'support_count':2}
        elif typ=='ROOF':
            slope = p.get('slope_deg',32 if 'PITCHED' in c['semantic'] else 0)
            if slope:
                polygon=fp.get('polygon',[[-width/2,-depth/2],[width/2,-depth/2],[width/2,depth/2],[-width/2,depth/2]])
                q=c['transform']['rotation_quaternion']; inverse={'position':[0,0,0],'scale':[1,1,1],
                    'rotation_quaternion':[q[0],-q[1],-q[2],-q[3]]}
                polygon=[transform_point([*point,0],inverse)[:2] for point in polygon]
                mesh,surface,edges=_pitched_roof(polygon,slope)
                parts.append(mesh)
            else:
                fall=math.tan(math.radians(p.get('drain_slope_deg',1)))
                polygon=fp.get('polygon',[[-width/2,-depth/2],[width/2,-depth/2],[width/2,depth/2],[-width/2,depth/2]])
                minimum=min(x+y for x,y in polygon)
                corners=[[x,y,(x+y-minimum)*fall] for x,y in polygon]
                top=[[x,y,z+.18] for x,y,z in corners]
                n=len(corners)
                parts.append({'vertices':corners+top,'faces':[list(reversed(range(n))),list(range(n,2*n))]+
                              [[i,(i+1)%n,(i+1)%n+n,i+n] for i in range(n)],'material':'roof'})
                parapet=p.get('parapet_height_m',.6)
                for a,b in zip(top,top[1:]+top[:1]):
                    dx,dy=b[0]-a[0],b[1]-a[1]; length=math.hypot(dx,dy)
                    nx,ny=-dy/length*.075,dx/length*.075
                    wall=[[a[0]+nx,a[1]+ny],[b[0]+nx,b[1]+ny],[b[0]-nx,b[1]-ny],[a[0]-nx,a[1]-ny]]
                    parts.append(prism(wall,min(a[2],b[2]),max(a[2],b[2])+parapet,'roof'))
            if not slope:
                surface=top
                edges=[[i,(i+1)%len(top)] for i in range(len(top))]
            evidence={'drainage':solve_drainage(surface,edges)}
            details=[]
            for index,point in enumerate(surface):
                if seed_for(c.get('seed',0),'roof.detail',index)/2**64 < p.get('resolved_detail_density',1):
                    # Small drain guards on sampled roof surface points, separate from the structural roof.
                    position=[point[0]*.9,point[1]*.9,point[2]+.23]
                    parts.append(box((.24,.24,.08),position,'metal'))
                    details.append(position)
            evidence['detail_positions']=details
        elif typ=='FIXTURE':
            scale=p.get('resolved_scale',1)
            kind=p.get('fixture_kind',('VENT' if 'VENT' in c['semantic'] else 'AC'))
            if kind=='AC':
                parts.append(box(p.get('dimensions',[.9,.4,.6]), material='metal'))
                for z in (-.2,-.1,0,.1,.2):
                    parts.append(box((.7,.04,.025),(0,-.22,z),'frame'))
            elif kind=='METER':
                parts.append(box((.35,.16,.5),material='metal'))
                parts.append(tube([[0,-.09,.06],[0,-.11,.06]],.1,'glass',sides=16))
                parts.append(box((.16,.03,.05),(0,-.095,-.13),'frame'))
            elif kind=='CCTV':
                parts.append(box((.18,.035,.22),(0,.12,0),'metal'))
                parts.append(tube([[0,.1,-.08],[0,-.15,0]],.025,'metal'))
                parts.append(box((.25,.4,.18),(0,-.25,.08),'metal'))
                parts.append(tube([[0,-.46,.08],[0,-.5,.08]],.06,'glass',sides=12))
            elif kind=='VENT':
                parts.extend([box((.8,.8,.08),(0,0,-.25),'metal'),
                              box((.5,.5,.45),(0,0,-.02),'metal'),
                              box((.75,.75,.12),(0,0,.28),'metal')])
                for z in (.05,.12,.19):
                    parts.append(box((.65,.04,.025),(0,-.3,z),'frame'))
            elif kind=='ANTENNA':
                parts.append(box((.35,.35,.12),(0,0,-.24),'metal'))
                parts.append(tube([[0,0,-.18],[0,0,1.6]],.035,'metal'))
                for height,length in ((.5,.9),(.9,.7),(1.3,.5)):
                    parts.append(tube([[-length/2,0,height],[length/2,0,height]],.015,'metal'))
            else:
                raise ValueError('Unsupported fixture type: '+str(kind))
            for part in parts:
                part['vertices']=[[v*scale for v in point] for point in part['vertices']]
            evidence={'anchors':c['anchors'],'ports':c['ports'],'fixture_kind':kind}
        elif typ=='MEP_ROUTE':
            start=p.get('start',[width/2+.3,-depth/2-.3,total])
            end=p.get('end',[width/2+.3,-depth/2-.3,0])
            endpoints={}
            for key in ('source_port','target_port'):
                if not p.get(key):
                    continue
                candidates=[(host,port) for host in components.values() for port in host['ports'] if port['port_id']==p[key]]
                if len(candidates)!=1:
                    raise ValueError('MEP port missing or duplicate')
                host,port=candidates[0]
                allowed=port.get('compatible_route_types',[])
                if allowed and p.get('route_type','PIPE') not in allowed:
                    raise ValueError('Incompatible MEP port route type')
                point=transform_point(port['transform']['position'],host['transform'])
                endpoints[key]=(host,port)
                if key=='source_port':
                    start=point
                else:
                    end=point
            obstacles=list(p.get('obstacles',[]))
            obstacles.extend(clearance_bounds(host,clearance) for host in components.values() for clearance in host['clearances'])
            obstacles.extend(bounds for _,bounds in collision_regions)
            # Pipe radius and the diagonal extent of the support box must both fit.
            clearance=max(p.get('radius_m',.06),math.sqrt(.1**2+.06**2+.03**2))
            route_start,route_end=list(start),list(end); apertures=[]
            if 'source_port' in endpoints:
                route_start,evidence_start=_port_escape(start,*endpoints['source_port'],collision_regions,clearance,components)
                apertures.extend(evidence_start)
            if 'target_port' in endpoints:
                route_end,evidence_end=_port_escape(end,*endpoints['target_port'],collision_regions,clearance,components)
                apertures.extend(evidence_end)
            if p.get('branches') or p.get('junctions'):
                from building_creator.generators.mep.network import solve_network,graph_from_polylines
                branches=copy.deepcopy(p.get('branches',[])); branch_ports={}; branch_stubs={}
                for branch in branches:
                    branch.setdefault('id',digest(branch)[:24])
                    port_id=branch.pop('target_port',None)
                    if port_id:
                        matches=[(host,port) for host in components.values() for port in host['ports'] if port['port_id']==port_id]
                        if len(matches)!=1:
                            raise ValueError('Branch target port missing or duplicate')
                        host,port=matches[0]
                        if port.get('compatible_route_types') and p.get('route_type','PIPE') not in port['compatible_route_types']:
                            raise ValueError('Incompatible branch target port')
                        terminal=transform_point(port['transform']['position'],host['transform'])
                        branch['end'],branch_apertures=_port_escape(terminal,host,port,collision_regions,clearance,components)
                        apertures.extend(branch_apertures)
                        branch_stubs[branch['id']]=terminal; branch_ports[branch['id']]=port_id
                network=solve_network(route_start,route_end,junctions=p.get('junctions',[]),branches=branches,
                    pins=p.get('pins',[]),clearance=clearance,
                    router=lambda a,b:_outside_route(a,b,obstacles,clearance))
                paths=network['polylines']
                if route_start!=list(start):
                    paths[0]['points'].insert(0,list(start))
                if route_end!=list(end):
                    paths[0]['points'].append(list(end))
                for path in paths[1:]:
                    endpoint=branch_stubs.get(path['id'])
                    if endpoint is not None and endpoint!=path['points'][-1]:
                        path['points'].append(endpoint)
                graph=graph_from_polylines(paths,declared_junctions={j['id']:j['position'] for j in p.get('junctions',[])})['graph']
                for endpoint in graph['ports']:
                    endpoint['port_id']=(p.get('source_port') if endpoint['role']=='SOURCE' else
                        p.get('target_port') if endpoint['role']=='TARGET' else branch_ports.get(endpoint['branch_id']))
                segments=[(graph['nodes'][a],graph['nodes'][b]) for a,b in graph['edges']]
                parts.extend(tube([a,b],clearance) for a,b in segments)
            else:
                points=[]
                waypoints=[route_start,*p.get('pins',[]),route_end]
                for a,b in zip(waypoints,waypoints[1:]):
                    segment=_outside_route(a,b,obstacles,clearance)
                    points.extend(segment if not points else segment[1:])
                if route_start!=list(start):
                    points.insert(0,list(start))
                if route_end!=list(end):
                    points.append(list(end))
                parts.append(tube(points,clearance))
                segments=list(zip(points,points[1:]))
                graph={'nodes':points,'edges':[[i,i+1] for i in range(len(points)-1)],
                       'ports':[{'role':'SOURCE','node':0,'port_id':p.get('source_port')},
                                {'role':'TARGET','node':len(points)-1,'port_id':p.get('target_port')}],
                       'junctions':[],'trunk':list(range(len(points)-1)),'branches':{}}
            supports=[]
            for a,b in segments:
                count=max(1,math.ceil(math.dist(a,b)/p.get('support_spacing_m',1.5)))
                for i in range(count):
                    pt=[a[j]+(b[j]-a[j])*i/count for j in range(3)]
                    supports.append(pt)
                    parts.append(box((.2,.12,.06),pt,'frame'))
            evidence={'route_graph':graph,'supports':supports,
                      'collision_region_count':len(collision_regions),'port_apertures':apertures}
        elif typ=='VEGETATION':
            from building_creator.generators.vegetation.controls import reshape
            if p.get('style')=='PAINTERLY':
                from building_creator.generators.vegetation.painterly import geometry as painterly_geometry
                return reshape(painterly_geometry(p['plant_kind'],p['variant'],p.get('quality','STANDARD'),
                                           p.get('density',1.),p.get('wind',0.),p.get('planters',True)),p)
            if p.get('style')=='URBAN':
                from building_creator.generators.vegetation.urban import geometry as urban_geometry
                return reshape(urban_geometry(p['plant_kind'],p['variant'],p.get('quality','STANDARD'),p.get('planters',True)),p)
            parts.append(tube([[0,0,0],[0,0,p.get('height_m',2)]],.06,'bark'))
            parts.append(box((1.1,1.1,1.5),(0,0,1.7),'foliage'))
        elif typ=='LIGHT':
            return {'kind':'LIGHT','energy':p.get('energy',80),'color':p.get('color',[1,.75,.5]),'radius':p.get('radius',.3)}
        elif typ=='DAMAGE':
            from building_creator.generators.destruction.damage import damage_geometry
            return damage_geometry(p,c.get('seed',0))
        else:
            raise ValueError('No generator for component type: '+typ)
        result=combine(parts)
        result['evidence']=evidence
        return result
