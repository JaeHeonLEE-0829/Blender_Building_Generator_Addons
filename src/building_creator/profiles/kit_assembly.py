"""Assemble finished per-storey envelopes through the shared authoring closure."""
import math
from building_creator.generators.massing.tiers import layout, edges, difference_tiles, number, contains, projection_clear
from building_creator.generators.facade.kit_modules import MODULES
from building_creator.core.values import Transform, stable_id, seed_for


def assemble(doc, style, add):
    p=doc['parameters']; levels=layout(p)
    revision=style.get('revision',1)
    from building_creator.profiles import architectural_details as details
    use=details.ground_use(p) if revision>=2 else None
    detail=p.get('architecture.detail','DETAILED')
    if detail not in ('BLOCKOUT','DETAILED'):
        raise ValueError('Choose BLOCKOUT or DETAILED.')
    if p.get('destruction.enabled',False):
        raise ValueError('Kit v1 does not assemble destruction; use separate scene objects.')
    if p.get('facade.regions') or not p.get('facade.linked',True):
        raise ValueError('Kit v1 uses per-part overrides; legacy facade cell maps are not compatible.')
    bay_width=number(p,'architecture.bay_width',style['bay'],1.5,6)
    budget=number(p,'optimization.component_budget',5000,100,50000,True)
    estimate=sum(sum(max(1,math.ceil(e['length']/bay_width))*5+5 for e in
                     edges(level['polygon'],level['edge_ids']))+12 for level in levels)
    if estimate>budget and not p.get('optimization.allow_large_generation',False):
        raise ValueError(f'Estimated kit size {estimate} exceeds component budget {budget}.')
    orientation=math.radians(p.get('site.orientation',0))
    cs,sn=math.cos(orientation),math.sin(orientation)
    raw_add=add
    def add(slot,typ,semantic,stage,host=None,pos=(0,0,0),angle=0,params=None):
        return raw_add(slot,typ,semantic,stage,host,
                       (pos[0]*cs-pos[1]*sn,pos[0]*sn+pos[1]*cs,pos[2]),
                       angle+orientation,params)
    def slab(slot,typ,semantic,stage,host,polygons,z,bottom=-.2,top=0,material='slab',**extra):
        return add(slot,typ,semantic,stage,host,pos=(0,0,z),
                   params={'kit_kind':'SLAB','polygons':polygons,'bottom':bottom,'top':top,
                           'material':material,**extra})
    def block(slot,semantic,host,pos,dimensions,angle=0,material='wall',stage='EXTERIOR'):
        return add(slot,'EXTERIOR_STRUCTURE',semantic,stage,host,pos,angle,
                   {'kit_kind':'BOX','dimensions':dimensions,'material':material})
    base=levels[0]['polygon']
    foot=slab('site','FOOTPRINT','SITE.FOOTPRINT','SITE',None,[base],0,-.35,-.2,'foundation',
              polygon=[[x*cs-y*sn,x*sn+y*cs] for x,y in base],
              width_m=p['site.width'],depth_m=p['site.depth'])
    mass=slab('massing','MASSING','BUILDING.MASSING','MASSING',foot,[base],0,
              floor_count=len(levels),floor_height_m=p['building.floor_height'])
    face_manifest=[]; omitted=[]
    entrance=p.get('entrance.facade','front')
    if entrance not in levels[0]['edge_ids']:
        raise ValueError('Entrance face is unavailable on this footprint: '+entrance)
    max_projection=max(style['cornice'],style['balcony_depth'] if p.get('balcony.enabled') else 0)
    for index,level in enumerate(levels):
        floor=level['floor']; z=level['z']; h=level['height']; poly=level['polygon']
        if index:
            # The slab also supports the exposed lower terrace, once, at this level.
            slab(f'kit.slab.{floor:02}','MASSING','MASSING.FLOOR','MASSING',mass,
                 [levels[index-1]['polygon']],z,detail_volume=True)
        upper=levels[index+1]['polygon'] if index+1<len(levels) else []
        top=z+h
        exposed=difference_tiles(poly,upper)
        if exposed:
            roof=slab(f'kit.roof.{floor:02}','ROOF','ROOF.TERRACE' if upper else 'ROOF.FLAT',
                      'ROOF',mass,exposed,top,0,.12,'roof')
            pitched=revision>=2 and style['roof']=='GABLE' and not upper
            if pitched:
                add(f'kit.pitched.{floor:02}','ROOF','ROOF.RESIDENTIAL.GABLE','ROOF',roof,
                    pos=(0,0,top+.12),params={'kit_kind':'PITCHED_CAP','polygon':poly,
                    'pitch_deg':number(p,'architecture.roof_pitch',28,10,45),'seams':detail=='DETAILED'})
            if not upper:
                slab(f'kit.cap.{floor:02}','MASSING','MASSING.CAP','MASSING',mass,[poly],top,
                     detail_volume=True)
            # Perimeter guards only on exposed boundaries, never across the U void
            # or inside the upper volume. Tiled intersection keeps lower-wing seams open.
            for edge in edges(poly,level['edge_ids']):
                if pitched:continue
                a,b=edge['a'],edge['b']; angle=edge['angle']
                nx,ny=-math.sin(angle),math.cos(angle)
                t=.16 if style['roof']=='FLAT' else .12
                tangent=(math.cos(angle),math.sin(angle))
                first=-1 if edge['concave_start'] else 1
                last=-1 if edge['concave_end'] else 1
                strip=[a,b,[b[0]+nx*t-tangent[0]*last*t,b[1]+ny*t-tangent[1]*last*t],
                       [a[0]+nx*t+tangent[0]*first*t,a[1]+ny*t+tangent[1]*first*t]]
                from building_creator.generators.facade.kit_modules import clip_rectangle
                pieces=[piece for tile in exposed if (piece:=clip_rectangle(strip,tile))]
                for j,tile in enumerate(pieces):
                    add(f'kit.guard.{floor:02}.{edge["id"]}.{j}','RAILING','ROOF.PARAPET','ROOF',
                        roof,pos=(0,0,top+.12),params={'kit_kind':'PARAPET','polygon':tile,
                        'height_m':number(p,'roof.parapet',style['parapet'],.2,1.8)})
            if detail=='DETAILED' and not upper and not pitched and p.get('architecture.rooftop',True):
                # Stair-head sits inside the solid front bar, never at polygon centroid.
                a,b=poly[:2]; centre=[(a[i]+b[i])/2 for i in (0,1)]
                centre[1]+=1.25
                if all(contains((centre[0]+dx,centre[1]+dy),poly)
                       for dx,dy in ((-1,-.9),(1,-.9),(1,.9),(-1,.9))):
                    self_contained_rooftop(add,block,floor,roof,centre,top+.12,style)
                else:
                    omitted.append({'face':'roof','floor':floor,'bay':0,'reason':'ROOFTOP_CLEARANCE'})
        for edge in edges(poly,level['edge_ids']):
            eid=edge['id']; w=edge['length']; angle=edge['angle']
            if not edge['concave_start'] and not edge['concave_end'] and w<=style['wall']*2+.05:
                raise ValueError('This short wall cannot fit the kit corner sections; widen the wing or reduce the setback.')
            origin=[(edge['a'][i]+edge['b'][i])/2 for i in (0,1)]
            def position(u,v,out=0):
                return (origin[0]+u*math.cos(angle)+out*math.sin(angle),
                        origin[1]+u*math.sin(angle)-out*math.cos(angle),z+v)
            slot=f'kit.face.{eid}.floor.{floor:02}'
            wall=add(slot,'FACADE','FACADE.REGION.'+eid.upper(),'FACADE',mass,(*origin,z),angle,
                     {'kit_kind':'WALL','width_m':w,'height_m':h-.2,'wall_m':style['wall'],
                      'edge_id':eid,'floor':floor,
                      'start_sign':-1 if edge['concave_start'] else 1,
                      'end_sign':-1 if edge['concave_end'] else 1})
            face_manifest.append({'edge_id':eid,'floor':floor,'component_id':wall,
                                  'a':edge['a'],'b':edge['b'],'z':z})
            if detail=='BLOCKOUT':
                continue
            # Trim and corner modules use fixed cross-sections and deliberate end gaps.
            block(slot+'.band','FACADE.BAND',wall,position(0,h-style['band']/2),
                  (max(.1,w-.04),style['cornice']+.04,style['band']),angle,'slab')
            if revision>=2:
                details.facade(add,block,slot,wall,position,angle,edge,floor,h,p,style)
                if style['roof']=='GABLE' and not upper and abs(edge['a'][1]-edge['b'][1])<1e-8:
                    # Horizontal eaves follow the roof height at this boundary.
                    ys=[v[1] for v in poly];rise=min(origin[1]-min(ys),max(ys)-origin[1])*math.tan(math.radians(p.get('architecture.roof_pitch',28)))
                    depth=min(.45,number(p,'architecture.eave',.48,0,.8))
                    if depth and projection_clear(poly,origin,angle,max(.1,w-.3),depth):
                        add(slot+'.roof-eave','EXTERIOR_STRUCTURE','ROOF.RESIDENTIAL.EAVE','ROOF',wall,
                            position(0,h+.24+rise),angle,{'kit_kind':'AWNING','width_m':max(.1,w-.08),'depth_m':depth})
            if style['window']=='DEEP':
                for j,u in enumerate((-w/2+.3,w/2-.3)):
                    if w>1.4:
                        block(slot+f'.pier.{j}','FACADE.PIER',wall,position(u,(h-.2)/2,.14),
                              (.38,.3,h-.2),angle)
            elif style['roof']=='KANBAN':
                for j,u in enumerate((-w/2+.08,w/2-.08)):
                    block(slot+f'.corner.{j}','FACADE.CORNER',wall,position(u,(h-.2)/2,.035),
                          (.12,.09,h-.2),angle,'frame')
            # Corner reservations include the full projecting depth. Inner balconies
            # cannot meet those on the perpendicular return at the concave joint.
            clearance=max(.35,style['wall']+.12)
            projection=max_projection
            if floor==1 and eid==entrance:
                projection=max(projection,.8 if style['roof']=='KANBAN' else .55 if style['window']=='SLIDING' else 1.1)
            left=max(clearance,projection+.22 if edge['concave_start'] else clearance)
            right=max(clearance,projection+.22 if edge['concave_end'] else clearance)
            usable=w-left-right
            count=max(1,math.floor(max(0,usable)/bay_width))
            pitch=usable/count
            door_index=(count//2 if p.get('entrance.bay',0)<=0 else int(p['entrance.bay'])-1)
            if floor==1 and eid==entrance and not 0<=door_index<count:
                raise ValueError('Entrance bay is outside this face; use 0 for centre.')
            for bay in range(count):
                u=-w/2+left+(bay+.5)*pitch
                is_door=floor==1 and eid==entrance and bay==door_index
                is_shop=floor==1 and eid in ('front',entrance) and (use=='SHOP' if revision>=2 else p['building.type']!='HOUSE')
                module='DOOR' if is_door else 'SHOP' if is_shop else p.get('architecture.window_module',style['window'])
                if module=='STYLE': module=style['window']
                if module not in MODULES:
                    raise ValueError('Unknown window module: '+module)
                spec=MODULES[module]
                target_width=p.get('door.width',1.5) if is_door else pitch-.22 if is_shop else p.get('window.width',style['window_width'])
                ow=min(target_width,pitch-.2,spec['width'][1])
                oh=min(p.get('door.height',2.35) if is_door else h-.85 if is_shop else p.get('window.height',style['window_height']),
                       h-.65,spec['height'][1])
                if ow<spec['width'][0] or oh<spec['height'][0]:
                    if is_door: raise ValueError('Entrance cannot fit this short face. Widen it or select another face.')
                    omitted.append({'face':eid,'floor':floor,'bay':bay+1,'reason':'MODULE_CLEARANCE'})
                    continue
                v=oh/2 if is_door else oh/2+.18 if is_shop else max(oh/2+.5,h*.52)
                rect=[u-ow/2,v-oh/2,u+ow/2,v+oh/2]
                opening_slot=slot+f'.bay.{bay+1:02}.opening'
                opening_params={'kit_kind':'OPENING','module':module,'width_m':ow,'height_m':oh,
                         'reveal_m':style['reveal'],'frame_m':p.get('window.frame',.065),
                         'facade_rect':rect,'edge_id':eid,'floor':floor}
                if revision>=2 and is_door and use=='RESIDENTIAL' and style['key']=='TOKYO_SHOWA':
                    opening_params['door_panel']='TIMBER'
                oid=add(opening_slot,'OPENING','OPENING.DOOR.MAIN' if is_door else
                        'OPENING.WINDOW.SHOP' if is_shop else 'OPENING.WINDOW.'+module,
                        'DOORS' if is_door else 'OPENINGS',wall,position(u,v),angle,
                        opening_params)
                if is_door or is_shop:
                    depth=.8 if style['roof']=='KANBAN' else .55 if style['window']=='SLIDING' else 1.1
                    add(opening_slot+'.awning','EXTERIOR_STRUCTURE','EXTERIOR.AWNING','EXTERIOR',oid,
                        position(u,min(h-.3,oh+.3)),angle,
                        {'kit_kind':'AWNING','width_m':min(ow+.12,pitch-.06),'depth_m':depth})
                    if revision<2 or use=='SHOP':
                        block(opening_slot+'.sign','EXTERIOR.SIGNBOARD',oid,
                              position(u,h-.48,.12),(min(pitch-.12,ow+.2),.10,.36),angle,'frame')
                if revision>=2:
                    details.opening(add,block,opening_slot,oid,position,angle,u,v,ow,oh,pitch,floor,eid,p,style,is_door,is_shop)
                if floor>1 and p.get('balcony.enabled') and style['balcony']!='NONE':
                    # Deterministic whole-bay decisions, never random per vertex.
                    selected=(style['balcony']=='SOLID' or seed_for(p['building.seed'],eid,bay)%3==0)
                    bw=min(pitch-.24,ow+.3); bd=style['balcony_depth']
                    # A recessed storey already opens onto its lower roof terrace.
                    # A second projecting balcony would intersect that perimeter guard.
                    if revision>=2 and index and any(contains(position(u+offset,0,.03)[:2],
                            levels[index-1]['polygon']) for offset in (-bw/2,0,bw/2)):
                        continue
                    if selected and not projection_clear(poly,position(u,0)[:2],angle,bw,bd):
                        omitted.append({'face':eid,'floor':floor,'bay':bay+1,'reason':'OPPOSING_BALCONY_CLEARANCE'})
                        continue
                    if selected and bw>=1.1 and not (edge['concave_start'] and u-bw/2<-w/2+bd+.15) and not (
                            edge['concave_end'] and u+bw/2>w/2-bd-.15):
                        add(opening_slot+'.balcony','EXTERIOR_STRUCTURE','EXTERIOR.BALCONY','EXTERIOR',
                            wall,position(u,.05),angle,{'kit_kind':'BALCONY','width_m':bw,'depth_m':bd,
                            'solid':style['balcony']=='SOLID','edge_id':eid,'floor':floor})
                elif floor>1 and style['roof']=='KANBAN':
                    add(opening_slot+'.eave','EXTERIOR_STRUCTURE','EXTERIOR.EAVE','EXTERIOR',
                        wall,position(u,v+oh/2+.12),angle,
                        {'kit_kind':'AWNING','width_m':min(ow+.15,pitch-.1),'depth_m':.42})
            if style['roof']=='KANBAN' and not upper and eid=='front':
                # False-front crest: explicitly a kanban parapet, no invented temple roof.
                block(slot+'.crest','ROOF.KANBAN.CREST',wall,position(0,h+.48,.04),
                      (max(.2,w-.2),.22,.72),angle,'wall',stage='ROOF')
                block(slot+'.cornice','ROOF.KANBAN.CORNICE',wall,position(0,h+.88,.08),
                      (w,.36,.12),angle,'frame',stage='ROOF')
    doc['extensions']['org.buildingcreator.architecture'].update(
        faces=face_manifest,omitted=omitted,levels=levels,
        module_contract={'version':1,'axes':'+X along wall / -Y outward / +Z up','units':'METRE',
                         'fitting':'repeat fixed sections; unsupported openings omitted with reason'},
    )
    return levels


def assemble_cached(doc, style, add, cache):
    """Reuse layout of the built-in kit. Replay owner-sensitive work in add()."""
    if not cache.kit_recipe_enabled:return assemble(doc,style,add)
    from copy import deepcopy
    import json
    # This is an exact typed JSON input key. In particular 1 and 1.0 stay
    # distinct because several dimension/count validators distinguish them.
    key=json.dumps([doc['parameters'],style],ensure_ascii=False,allow_nan=False,separators=(',',':'))
    if style.get('revision',1) not in (1,2) or len(key)>65536:
        return assemble(doc,style,add)
    arch=doc['extensions']['org.buildingcreator.architecture']
    recipe=cache.kit_recipe(key)
    if recipe is not None:
        calls,output=recipe
        ids={}
        for slot,typ,semantic,stage,host_slot,pos,angle,params in calls:
            host=ids[host_slot] if host_slot is not None else None
            ids[slot]=add(slot,typ,semantic,stage,host,pos,angle,params)
        for face in output['faces']:
            face['component_id']=ids[face['component_id']]
        arch.update(output)
        return output['levels']

    calls=[]
    slots={}
    portable=True
    def record(slot,typ,semantic,stage,host,pos,angle,params):
        # The existing authoring closure still applies lock/override/extension
        # handling and generates physical component IDs for the current owner.
        nonlocal portable
        physical_id=add(slot,typ,semantic,stage,host,pos,angle,params)
        if not portable:return physical_id
        if len(calls)>=min(cache.max_components,2048) or physical_id in slots or (host is not None and host not in slots):
            portable=False
            return physical_id
        calls.append((slot,typ,semantic,stage,slots[host] if host is not None else None,pos,angle,params))
        slots[physical_id]=slot
        return physical_id
    levels=assemble(doc,style,record)
    if not portable or any(face['component_id'] not in slots for face in arch['faces']):return levels
    output={k:deepcopy(arch[k]) for k in ('faces','omitted','levels','module_contract')}
    # The only owner-bearing output is the documented face component pointer.
    # No recursive or textual replacement is made in parameters or extensions.
    for face in output['faces']:
        face['component_id']=slots[face['component_id']]
    cache.store_kit_recipe(key,(calls,output))
    return levels


def self_contained_rooftop(add,block,floor,host,xy,z,style):
    """Small stair head with a real opening; it is never an unfenestrated proxy."""
    w,d,h=2.,1.8,2.25
    slot=f'kit.stairhead.{floor:02}'
    points=[[-w/2,-d/2],[w/2,-d/2],[w/2,d/2],[-w/2,d/2]]
    for i,edge in enumerate(edges(points,['front','right','back','left'])):
        origin=[xy[k]+(edge['a'][k]+edge['b'][k])/2 for k in (0,1)]
        wall=add(slot+'.'+edge['id'],'FACADE','FACADE.STAIRHEAD','FACADE',host,(*origin,z),edge['angle'],
                 {'kit_kind':'WALL','width_m':edge['length'],'height_m':h,'wall_m':.18,
                  'start_sign':1,'end_sign':1,'edge_id':'stairhead.'+edge['id'],'floor':floor+1})
        if i in (0,2):
            door=i==0; ow,oh=(.85,1.95) if door else (.7,.7); v=oh/2 if door else 1.3
            add(slot+'.'+edge['id']+'.opening','OPENING','OPENING.DOOR.ROOF' if door else 'OPENING.WINDOW.ROOF',
                'DOORS' if door else 'OPENINGS',wall,(*origin,z+v),edge['angle'],
                {'kit_kind':'OPENING','module':'DOOR' if door else 'SLIDING','width_m':ow,'height_m':oh,
                 'reveal_m':.1,'frame_m':.045,'facade_rect':[-ow/2,v-oh/2,ow/2,v+oh/2]})
    block(slot+'.cap','ROOF.STAIRHEAD.CAP',host,(*xy,z+h+.08),(w+.12,d+.12,.16),material='roof',stage='ROOF')


def validate_edits(doc, components, old):
    """A topology change must not strand protected parts or silently re-host them."""
    from building_creator.generators.building import preserve_population
    structural=('site.width','site.depth','site.orientation','site.setback','building.archetype',
                'architecture.wing_width','architecture.bar_depth','architecture.wing_drop',
                'architecture.setback_floors','architecture.setback','architecture.detail',
                'building.floor_height','architecture.ground_height','building.style')
    if doc['parameters'].get('architecture.version',1)>=2:
        structural+=('architecture.version','building.type','architecture.ground_use','architecture.roof_pitch')
    prior=doc['extensions']['org.buildingcreator.architecture'].get('structural_parameters')
    current={key:doc['parameters'].get(key) for key in structural}
    protected=[c for c in old.values() if preserve_population(c,doc)]
    if protected and (prior is None or current!=prior):
        raise ValueError('Protected components prevent this footprint/style/height change. Save a preset and release locks/overrides, or edit an unprotected copy.')
    missing=[c['slot_key'] for c in protected if c['component_id'] not in components]
    if missing:
        raise ValueError('This change removes protected slots: '+', '.join(missing[:4]))
    doc['extensions']['org.buildingcreator.architecture']['structural_parameters']=current
    validate_openings(components)


def validate_openings(components):
    from building_creator.generators.facade.kit_modules import validate_opening
    from building_creator.core.semantic.spatial import transform_point
    groups={}
    for c in components.values():
        p=c['parameters']
        if p.get('kit_kind')!='OPENING': continue
        validate_opening(p)
        host=components.get(c.get('host_id'))
        if host is None or host['parameters'].get('kit_kind')!='WALL':
            raise ValueError('Opening has no compatible kit wall.')
        hp=host['parameters']; r=p['facade_rect']
        expected=transform_point(((r[0]+r[2])/2,0,(r[1]+r[3])/2),host['transform'])
        if math.dist(expected,c['transform']['position'])>.02:
            raise ValueError('Protected opening no longer aligns with its wall; release it before this mass change: '+c['slot_key'])
        if r[0]<-hp['width_m']/2+.15-1e-6 or r[2]>hp['width_m']/2-.15+1e-6 or r[1]<-1e-6 or r[3]>hp['height_m']-.08+1e-6:
            raise ValueError('Edited opening no longer fits its wall: '+c['slot_key'])
        others=groups.setdefault(c['host_id'],[])
        if any(max(a[0],r[0])<min(a[2],r[2])-.001 and max(a[1],r[1])<min(a[3],r[3])-.001 for a in others):
            raise ValueError('Edited openings overlap on '+host['slot_key'])
        others.append(r)
