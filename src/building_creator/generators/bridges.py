"""Bridge geometry and exact ground/water support. No Blender dependency."""
from copy import deepcopy
import math
from building_creator.core.bridges import shape,validate_record,free,deck_joints,deck_openings
from building_creator.core.environment import bounds_of,intersects,polygon_distance
from building_creator.core.ground_surface import mesh_height,uncovered_area,contact_points,barycentric
from building_creator.core.values import digest


class SupportSurface:
    """Read the same resolved soil triangles used by the environment, locally."""
    def __init__(self,data,ground_id,bounds):
        from building_creator.generators.water_network import GroundSurface,resolve,conform
        from building_creator.core.water_surface import layout
        ground=data['grounds'][ground_id];sites=[s for s in data['sites'].values() if s['ground_id']==ground_id];roads=[r for r in data['roads'].values() if r['ground_id']==ground_id];strokes=[s for s in data['strokes'] if s['ground_id']==ground_id]
        original=GroundSurface(ground,sites,roads,strokes);triangles=list(original.triangles(bounds));vertices=[p for tri in triangles for p in tri];mesh={'vertices':vertices,'faces':[[3*i,3*i+1,3*i+2] for i in range(len(triangles))]}
        profiles=[resolve(s,original) for s in layout(data).values() if s['ground_id']==ground_id and intersects(bounds,bounds_of(s['outline']))]
        self.mesh=conform(mesh,profiles,ground['cell_size']) if profiles else mesh
        self.triangles=[[self.mesh['vertices'][i] for i in face] for face in self.mesh['faces']]

    def height(self,x,y):return mesh_height({'vertices':self.mesh['vertices'],'triangles':self.mesh['faces']},x,y)

    def support(self,polygon):
        triangles=[t for t in self.triangles if intersects(bounds_of(polygon),bounds_of(t))]
        if uncovered_area(polygon,triangles)>1e-7:raise ValueError('교량 기초 아래의 실제 지면에 빈 공간이 있습니다.')
        points=contact_points(polygon,triangles);heights=[self.height(*p) for p in points]
        return min(heights),max(heights)


def reset_foundations(data,bridge):
    """Explicit command only. Never invoked as a hidden response to bed edits."""
    b=deepcopy(bridge);geometry=validate_record(b,require_foundations=False);support=SupportSurface(data,b['ground_id'],bounds_of(geometry['footprint'],1.))
    old=b.get('foundations',{});foundations={}
    for part in geometry['supports']:
        previous=old.get(part['part_id'],{})
        if any(previous.get(k) for k in ('locked','detached','user_modified','overrides')) or previous.get('attachments'):raise ValueError('보호된 교각·교대 기초를 자동 재설정하지 않습니다: '+part['part_id'])
        low,high=support.support(part['polygon']);value=deepcopy(previous);value.update(position=part['position'][:2],bottom=low-b['foundation_embed']);foundations[part['part_id']]=value
    if set(old)-set(foundations):
        for pid in set(old)-set(foundations):
            if set(old[pid])-{'position','bottom'}:raise ValueError('사라질 기초의 사용자 데이터·잠금을 먼저 보존하세요: '+pid)
    b['foundations']=foundations;validate_record(b);return b


def road_landing_height(data,bridge,point,*,laid=True):
    """Road surface height where a pedestrian landing's toe touches a road, else None.

    The soil beside a road on an embankment can be a metre below the carriageway
    within the width of the toe. A landing that touches the road therefore meets
    the road surface; everywhere else it still rests on the actual ground. Beside a
    road with a sidewalk that surface is the sidewalk top, 15 cm above the carriageway;
    a landing in line with the road's end meets the carriageway itself.

    A road is laid level through each junction it passes, so its surface is not the
    straight line between its recorded points. `laid=False` gives the height by the
    record alone: what a landing was given before junctions were looked at.
    """
    from building_creator.core.environment import road_strips
    # Arriving at an angle, the centre of a square toe stands up to half the whole deck (sidewalks
    # included) from the edge its corner touches.
    reach=bridge['width']/2+bridge.get('sidewalk',0)+.3;best=None
    for rid,r in data.get('roads',{}).items():
        if r['ground_id']!=bridge['ground_id'] or r.get('frame_id')!=bridge['frame_id']:continue
        strips=road_strips(r)
        if not strips or min(polygon_distance(*point[:2],sp) for sp in strips)>reach:continue
        line=r['points']
        if laid and data.get('road_junctions'):
            from building_creator.core.road_junctions import laid as laid_road
            try:line=laid_road(data,rid)['points']
            except (KeyError,ValueError):pass
        for a,b in zip(line,line[1:]):
            dx,dy=b[0]-a[0],b[1]-a[1];length2=dx*dx+dy*dy
            if length2<=1e-12:continue
            t=max(0.,min(1.,((point[0]-a[0])*dx+(point[1]-a[1])*dy)/length2));distance=math.hypot(point[0]-a[0]-t*dx,point[1]-a[1]-t*dy)
            lateral=abs(dx*(point[1]-a[1])-dy*(point[0]-a[0]))/math.sqrt(length2)
            on_sidewalk=r.get('sidewalk',0)>0 and lateral>r['width']/2
            if best is None or distance<best[0]:best=(distance,a[2]+t*(b[2]-a[2])+(.15 if on_sidewalk else 0.))
    return None if best is None else best[1]


def verify_support(data,bridge,surface=None):
    geometry=validate_record(bridge);surface=surface or SupportSurface(data,bridge['ground_id'],bounds_of(geometry['footprint'],1.))
    near_road_ends=(False,False)
    if free(bridge):
        from building_creator.core.environment import road_strips
        g_cell=data['grounds'][bridge['ground_id']].get('cell_size',2.)
        g_roads=[r for r in data.get('roads',{}).values() if r['ground_id']==bridge['ground_id']]
        flags=[];joints=deck_joints(data,bridge)
        for end,point in enumerate((bridge['points'][0],bridge['points'][-1])):
            near_road=any(
                polygon_distance(*point[:2],sp)<=r.get('blend',3.)+g_cell*1.5
                for r in g_roads for sp in road_strips(r)
            )
            flags.append(near_road)
            tol=.35 if near_road else .001
            road_z=road_landing_height(data,bridge,point)
            if road_z is not None and (abs(road_z-point[2])<=.02 or abs(road_landing_height(data,bridge,point,laid=False)-point[2])<=.02):continue
            # A landing closed against another bridge's level deck stands on that deck.
            if joints[end] is not None:continue
            if abs(surface.height(*point[:2])-point[2])>tol:raise ValueError('교량의 명시적 진입점이 실제 지면 높이와 맞지 않습니다. 지면·진입점을 자동 이동하지 않습니다: '+bridge['bridge_id'])
        near_road_ends=(flags[0],flags[1])
    # A ROAD landing meets its explicitly bound asphalt/sidewalk profile,
    # not the intentionally buried soil6cm below the existing road. The full
    # authority validator checks that binding; native contacts check the mesh.
    for part in geometry['supports']:
        low,high=surface.support(part['polygon']);bottom=bridge['foundations'][part['part_id']]['bottom']
        if bottom+.2>low+1e-7:raise ValueError('교량 기초가 노출됐거나 최소20cm 매입이 부족합니다. 기초 재설정 또는 지면 변경 취소가 필요합니다: '+part['part_id'])
        if part['top']<high+.1:raise ValueError('교각·교대 상부가 실제 지면에 묻히거나 상판 아래 지지 높이가 부족합니다: '+part['part_id'])
    # The top of each approach is piecewise affine. Check actual triangle and
    # footprint intersections, not a sparse sequence that can miss a ridge.
    for index,(a,b) in enumerate(zip(geometry['path'],geometry['path'][1:])):
        from building_creator.core.water_network import strip
        area=strip(a,b,geometry['total_width']/2);length=math.dist(a[:2],b[:2]);direction=[(b[k]-a[k])/length for k in (0,1)];normal=[-direction[1],direction[0]]
        for p in contact_points(area,surface.triangles):
            t=max(0.,min(1.,sum((p[k]-a[k])*direction[k] for k in (0,1))/length));top=a[2]+t*(b[2]-a[2]);minimum=.1+bridge['deck_thickness'] if index==1 else 0.
            allow=.001
            if free(bridge) and index in (0,2):
                lateral=abs((p[0]-a[0])*normal[0]+(p[1]-a[1])*normal[1])
                taper=(1.-t) if index==0 else t
                end_road_near=near_road_ends[0] if index==0 else near_road_ends[1]
                toe_pad=.35 if end_road_near else .08
                allow=.001+taper*(toe_pad+2.6*lateral)
            if surface.height(*p)>top-minimum+allow:raise ValueError('교량 상판·진입이 실제 지면과 교차합니다. 지면을 평탄화하지 않습니다: '+bridge['bridge_id'])
    return geometry


def _slab(outline,thickness,top_role,rim_role,under_role):
    """Flat-topped slab under a star-shaped outline whose first point sees all the others."""
    points=[list(v) for v in outline];area=sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(points,points[1:]+points[:1]))
    if abs(area)<=1e-9 or len(points)<3:return [],[],[]
    if area<0:points=[points[0]]+points[:0:-1]
    k=len(points);vertices=points+[[v[0],v[1],v[2]-thickness] for v in points];faces=[];roles=[]
    for i in range(1,k-1):faces.append([0,i,i+1]);roles.append(top_role);faces.append([k,k+i+1,k+i]);roles.append(under_role)
    for i in range(k):
        j=(i+1)%k;faces.append([i,k+i,k+j,j]);roles.append(rim_role if 1<=i<k-1 else under_role)
    return vertices,faces,roles


def geometry(data,bridge):
    from building_creator.assets.bridge_kits import resolve
    from building_creator.core.bridge_road_joints import road_joints,fillet_point,sample
    from building_creator.generators.geometry import box,tube
    spec=verify_support(data,bridge);u,n=spec['direction'],spec['normal'];thickness=bridge['deck_thickness'];width=spec['total_width'];bid=bridge['bridge_id'];items=[]
    def transform(vertex):
        a=spec['path'][0];return [a[0]+u[0]*vertex[0]+n[0]*vertex[1],a[1]+u[1]*vertex[0]+n[1]*vertex[1],vertex[2]]
    half=bridge['width']/2;walk=bridge['sidewalk'];length=spec['length'];ramp=bridge['approach_length'];deck=bridge['deck_height']
    vehicle=bridge['kind']=='VEHICLE'
    section_roles=['retaining','curb','sidewalk','curb','asphalt','curb','sidewalk','curb'] if walk else ['retaining','curb','sidewalk' if bridge['kind']=='PEDESTRIAN' else 'asphalt','curb']
    vertices=[];faces=[];roles=[]
    # A landing joined to another bridge's deck, or standing beside a road, runs on to close against
    # that edge. A bridge with neither is built exactly as it always was.
    joints=deck_joints(data,bridge);openings=deck_openings(data,bridge);curbs=road_joints(data,bridge)
    plain=joints==[None,None] and curbs==[None,None]
    def landing(end):
        """Deck cross-sections at a landing, from the bridge outward: (along(offset), z(offset), sidewalk raise)."""
        base=length if end else 0.;z=spec['path'][3 if end else 0][2]
        if curbs[end]:
            offsets=curbs[end]['offsets']
            return [(lambda o,c=c:base+sample(offsets,c['extend'],o),lambda o,c=c:sample(offsets,c['z'],o),curbs[end]['raise']) for c in curbs[end]['sections']]
        if joints[end]:return [(lambda o:base+joints[end]['extend']+joints[end]['skew']*o,lambda o:z,.15)]
        return [(lambda o:base,lambda o:z,.15)]
    crosses=list(reversed(landing(0)))+[(lambda o:ramp,lambda o:deck,.15),(lambda o:length-ramp,lambda o:deck,.15)]+landing(1)
    if plain:
        profile=[(-width/2,-thickness),(width/2,-thickness),(width/2,.15),(half,.15),(half,0),(-half,0),(-half,.15),(-width/2,.15)] if walk else [(-width/2,-thickness),(width/2,-thickness),(width/2,0),(-width/2,0)]
        count=len(profile)
        for p in spec['path']:
            along=sum((p[k]-spec['path'][0][k])*u[k] for k in (0,1))
            vertices.extend(transform([along,offset,p[2]+height]) for offset,height in profile)
    else:
        # The cross-section turns at the deck's edges, at its curbs and wherever a road bends inside
        # the mouth (the deck's end bends with it). The underside has a line of vertices under each
        # such offset too, so the deck is a row of strips that each end in a flat face of their own.
        bends={o for c in curbs if c for o in c['offsets'] if min(abs(abs(o)-width/2),abs(abs(o)-half))>1e-6}
        edges=sorted({-width/2,width/2,*bends}|({-half,half} if walk else set()));under=len(edges);paving=section_roles[2]
        def raised(lo,hi):return bool(walk) and abs(lo+hi)/2>half
        # Round the section: the underside from the left edge to the right, then back over the top.
        marks=[(o,-thickness,False) for o in edges]+[(edges[-1],0.,raised(edges[-2],edges[-1]))];section_roles=['retaining']*(under-1)+['curb'];strips=[]
        for hi,lo in zip(edges[:0:-1],edges[-2::-1]):
            lift=raised(lo,hi)
            if marks[-1][2]!=lift:marks.append((hi,0.,lift));section_roles.append('curb')
            # A strip of the top: (left offset, right offset, raised as sidewalk, its right vertex in the section).
            strips.append((lo,hi,lift,len(marks)-1));marks.append((lo,0.,lift));section_roles.append(('sidewalk' if lift else 'asphalt') if walk else paving)
        section_roles.append('curb')
        count=len(marks)
        # In the bridge's own axes: [distance along, offset, height].
        local=[[along(offset),offset,z(offset)+height+(lift if up else 0.)] for along,z,lift in crosses for offset,height,up in marks]
        vertices.extend(transform(v) for v in local)
    rings=len(vertices)//count;per_ring=count   # (`count` is reused further down)
    if plain:
        for i in range(rings-1):
            a=count*i;b=a+count
            for j,role in enumerate(section_roles):faces.append([a+j,a+(j+1)%count,b+(j+1)%count,b+j]);roles.append(role)
        if free(bridge):faces.extend([list(reversed(range(count))),list(range((rings-1)*count,rings*count))]);roles.extend(['retaining','retaining'])
    else:
        def forward(i,j):
            """A strip between two sections is cut along its shorter diagonal: is that the one from
            vertex j of section i to vertex j+1 of the next?"""
            a=per_ring*i;b=a+per_ring;return math.dist(local[a+j],local[b+j+1])<=math.dist(local[a+j+1],local[b+j])
        def area(ids):
            p,q,r=(vertices[i] for i in ids);e=[q[k]-p[k] for k in range(3)];f=[r[k]-p[k] for k in range(3)]
            return math.hypot(e[1]*f[2]-e[2]*f[1],e[2]*f[0]-e[0]*f[2],e[0]*f[1]-e[1]*f[0])
        flat={j for j,role in enumerate(section_roles) if role=='curb'}   # the deck's sides and its curb faces
        for i in range(rings-1):
            a=count*i;b=a+count
            for j,role in enumerate(section_roles):
                if j in flat:faces.append([a+j,a+(j+1)%count,b+(j+1)%count,b+j]);roles.append(role);continue
                # A strip running on to a skewed or tilted end is twisted: two triangles, on a known cut.
                for piece in ([a+j,a+j+1,b+j+1],[a+j,b+j+1,b+j]) if forward(i,j) else ([a+j,a+j+1,b+j],[a+j+1,b+j+1,b+j]):
                    if area(piece)>1e-10:faces.append(piece);roles.append(role)
        if free(bridge):
            last=(rings-1)*count
            for lo,_hi,_lift,j in strips:
                k=edges.index(lo)
                for piece in ([j+1,j,k+1,k],[last+k,last+k+1,last+j,last+j+1]):
                    if area(piece[:3])+area([piece[0],piece[2],piece[3]])>1e-10:faces.append(piece);roles.append('retaining')
    def lifted(lateral,value):return value if walk and abs(lateral)>half+1e-9 else 0.
    def line(lateral):
        """(distance along the axis, surface height) wherever the deck's slope changes on the line at a lateral offset."""
        if plain:return [(along(lateral),z(lateral)+lifted(lateral,lift)) for along,z,lift in crosses]
        inside=[s for s in strips if s[0]-1e-9<=lateral<=s[1]+1e-9] or [min(strips,key=lambda s:min(abs(lateral-s[0]),abs(lateral-s[1])))]
        lo,hi,_lift,j=next((s for s in inside if s[2]==(bool(walk) and abs(lateral)>half+1e-9)),inside[0])
        t=max(0.,min(1.,(hi-lateral)/(hi-lo)));nodes=[]
        for i in range(rings):
            right,left=local[per_ring*i+j],local[per_ring*i+j+1]
            nodes.append((right[0]+(left[0]-right[0])*t,right[2]+(left[2]-right[2])*t))
            if i<rings-1:
                # Where the line crosses the cut of this strip between the two sections.
                p,q,s=(right,local[per_ring*(i+1)+j+1],t) if forward(i,j) else (left,local[per_ring*(i+1)+j],1.-t)
                nodes.append((p[0]+(q[0]-p[0])*s,p[2]+(q[2]-p[2])*s))
        return nodes
    def top_at(station,lateral):
        nodes=line(lateral)
        if station<=nodes[0][0]:return nodes[0][1]
        for (d0,z0),(d1,z1) in zip(nodes,nodes[1:]):
            if station<=d1:return z0 if d1-d0<=1e-9 else z0+(station-d0)/(d1-d0)*(z1-z0)
        return nodes[-1][1]
    def place(station,lateral,lift):return transform([station,lateral,top_at(station,lateral)+lift])
    def stations(lateral,k0,k1):
        """Distances from k0 to k1 along the line at a lateral offset: both ends and every change of slope between."""
        result=[k0]
        for d,_z in line(lateral):
            if result[-1]+1e-6<d<k1-1e-6:result.append(d)
        return result+[k1]
    def extend(part):
        first=len(vertices);vertices.extend(part[0]);faces.extend([[first+i for i in f] for f in part[1]]);roles.extend(part[2])
    for end in (0,1):
        for side in (1,-1):
            fillet=curbs[end]['fillets'][side] if curbs[end] else None
            # A rounded corner of paving where the deck's edge turns into the road's edge.
            # Between a roadway without sidewalks and a road without one it is a turning corner of asphalt.
            if fillet:extend(_slab([fillet['corner']]+[fillet_point(fillet,d,0.) for d in fillet['directions']],thickness,'asphalt' if vehicle and not walk and not curbs[end]['sidewalk'] else 'sidewalk','curb','retaining'))
    if vehicle:
        from building_creator.generators.environment import strip_mesh
        # The centre line lies on the deck as built: beside a road the approach is not the plain ramp.
        # Where the deck runs on to a road or another deck the line runs on with it, to a metre short of the end.
        centre=spec['path']
        if not plain:
            nodes=line(0.);k0=nodes[0][0]+1. if curbs[0] or joints[0] else 0.;k1=nodes[-1][0]-1. if curbs[1] or joints[1] else length
            centre=[place(d,0.,0.) for d in stations(0.,k0,k1)] if k1-k0>.5 else []
        if centre:mesh=strip_mesh(centre,-.045,.045,.008,'marking');extend((mesh['vertices'],mesh['faces'],['marking']*len(mesh['faces'])))
    if bridge['kind']=='ROAD':
        from building_creator.core.road_lanes import markings
        from building_creator.generators.environment import strip_mesh
        ref=bridge['road_endpoints'][0];bound=bridge['road_binding'][0]
        for offset,role in markings(data['roads'][ref['road_id']]):
            offset*=bound['sign'];mesh=strip_mesh(spec['path'],offset-.045,offset+.045,.008,role);first=len(vertices);vertices.extend(mesh['vertices']);faces.extend([[first+i for i in f] for f in mesh['faces']]);roles.extend([role]*len(mesh['faces']))
    contracts=[resolve(bridge['kind'],'DECK',[spec['span'],width,thickness])]+[resolve(bridge['kind'],'RAMP',[bridge['approach_length'],width,thickness]) for _ in range(2)]
    items.append({'part_id':spec['part_ids'][0],'role':'DECK','vertices':vertices,'faces':faces,'roles':roles,'contracts':contracts})
    for part in spec['supports']:
        bottom=bridge['foundations'][part['part_id']]['bottom'];height=part['top']-bottom;mesh=box((part['along'],part['across'],height),(0,0,(bottom+part['top'])/2))
        if vehicle and part['role']=='PIER':
            # Hammerhead cap: the single column carries the full width of the roadway.
            cap=box((part['along']+.4,min(width-.4,max(part['across']+1.,width*.8)),.45),(0,0,part['top']-.225));first=len(mesh['vertices']);mesh['vertices'].extend(cap['vertices']);mesh['faces'].extend([[first+i for i in f] for f in cap['faces']])
        mesh['vertices']=[[part['position'][0]+u[0]*v[0]+n[0]*v[1],part['position'][1]+u[1]*v[0]+n[1]*v[1],v[2]] for v in mesh['vertices']]
        items.append({'part_id':part['part_id'],'role':part['role'],**mesh,'roles':['retaining']*len(mesh['faces']),'contracts':[resolve(bridge['kind'],part['role'],[part['along'],part['across'],height])]})
    for side in (-1,1):
        verts=[];faces=[];rail_roles=[]
        def add(mesh,role='fence_metal_dark'):
            offset=len(verts);verts.extend(mesh['vertices']);faces.extend([[offset+i for i in face] for face in mesh['faces']]);rail_roles.extend([role]*len(mesh['faces']))
        raise_walk=.15 if walk else 0.
        gaps=[(g0,g1) for opening_side,g0,g1 in openings if opening_side==side]
        if plain and not vehicle and not gaps:
            path=[[p[0]+side*n[0]*(width/2-.08),p[1]+side*n[1]*(width/2-.08),p[2]+raise_walk+bridge['rail_height']] for p in spec['path']]
            add(tube(path,.045,sides=8))
            for a,b in zip(spec['path'],spec['path'][1:]):
                run=math.dist(a[:2],b[:2]);count=math.ceil(run/2.)
                for i in range(count):
                    t=i/count;p=[a[k]+t*(b[k]-a[k]) for k in range(3)];x=p[0]+side*n[0]*(width/2-.08);y=p[1]+side*n[1]*(width/2-.08)
                    add(box((.08,.08,bridge['rail_height']),(x,y,p[2]+raise_walk+bridge['rail_height']/2)))
            p=spec['path'][-1];add(box((.08,.08,bridge['rail_height']),(p[0]+side*n[0]*(width/2-.08),p[1]+side*n[1]*(width/2-.08),p[2]+raise_walk+bridge['rail_height']/2)))
        else:
            # Runs of rail between the landings and the openings other bridges need. At a road the
            # rail follows the rounded corner round to the road's edge and ends in a post.
            lateral=side*(width/2-.08);inner,outer=side*(width/2-.25),side*width/2
            corners=[curbs[end]['fillets'][side] if curbs[end] else None for end in (0,1)]
            def stop(end,offset):
                """Where this side stops at a landing: the start of its rounded corner, or the cut itself."""
                base=length if end else 0.
                if corners[end]:return corners[end]['station']
                if curbs[end]:return base+sample(curbs[end]['offsets'],curbs[end]['edge']['extend'],offset)
                if joints[end]:return base+joints[end]['extend']+joints[end]['skew']*offset
                return base
            runs=[];cursor=stop(0,lateral);finish=stop(1,lateral)
            for g0,g1 in gaps:
                if g0-.05-cursor>.3:runs.append((cursor,g0-.05))
                cursor=max(cursor,g1+.05)
            if finish-cursor>.3:runs.append((cursor,finish))
            wall=.7 if vehicle else 0.;post=bridge['rail_height']-wall;rail=bridge['rail_height']
            def pillar(point,size,height):
                """End post standing on the deck or corner surface at `point`."""
                mesh=box((size,size,height),(0,0,height/2));mesh['vertices']=[[point[0]+u[0]*v[0]+n[0]*v[1],point[1]+u[1]*v[0]+n[1]*v[1],point[2]+v[2]] for v in mesh['vertices']]
                add(mesh,'retaining' if vehicle else 'fence_metal_dark')
            for k0,k1 in runs:
                marks=stations(lateral,k0,k1)
                # Each station is (rail foot, parapet inner foot, parapet outer foot); a corner adds its arc.
                feet=[(place(d,lateral,0.),transform([stop(0,inner) if i==0 and k0==stop(0,lateral) else stop(1,inner) if i==len(marks)-1 and k1==stop(1,lateral) else d,inner,top_at(d,inner)]),transform([stop(0,outer) if i==0 and k0==stop(0,lateral) else stop(1,outer) if i==len(marks)-1 and k1==stop(1,lateral) else d,outer,top_at(d,outer)])) for i,d in enumerate(marks)]
                tails=[[],[]]
                for end,at_end in ((0,k0==stop(0,lateral)),(1,k1==stop(1,lateral))):
                    if corners[end] and at_end:tails[end]=[(fillet_point(corners[end],d,.08),fillet_point(corners[end],d,.25),fillet_point(corners[end],d,0.)) for d in corners[end]['directions'][1:]]
                feet=list(reversed(tails[0]))+feet+tails[1]
                add(tube([[f[0][0],f[0][1],f[0][2]+rail] for f in feet],.045,sides=8))
                # Posts about every 2 m along the straight and every 1.2 m round a corner.
                spaced=[];travelled=0.;last=None
                for index,foot in enumerate(feet):
                    arc=index<len(tails[0]) or index>=len(feet)-len(tails[1])
                    if last is not None:travelled+=math.dist(foot[0][:2],last[:2])
                    if last is None or index==len(feet)-1 or travelled>=(1.2 if arc else 2.)-1e-9:spaced.append(foot);travelled=0.
                    last=foot[0]
                for (a,_i,_o),(b,_j,_p) in zip(feet,feet[1:]):
                    count=max(1,math.ceil(math.dist(a[:2],b[:2])/2.))
                    for i in range(1,count):spaced.append(([a[k]+(b[k]-a[k])*i/count for k in range(3)],None,None))
                for foot in spaced:add(box((.08,.08,post),(foot[0][0],foot[0][1],foot[0][2]+wall+post/2)))
                if vehicle:
                    # Concrete parapet under the rail, closed by a pilaster at each end.
                    first=len(verts)
                    for _rail,low_in,low_out in feet:verts.extend([low_in,low_out,[low_out[0],low_out[1],low_out[2]+wall],[low_in[0],low_in[1],low_in[2]+wall]])
                    for i in range(len(feet)-1):
                        a=first+4*i;b=a+4
                        for j in range(4):faces.append([a+j,a+(j+1)%4,b+(j+1)%4,b+j] if side>0 else [a+(j+1)%4,a+j,b+j,b+(j+1)%4]);rail_roles.append('retaining')
                    last=first+4*(len(feet)-1);caps=[[first+3,first+2,first+1,first],[last,last+1,last+2,last+3]]
                    faces.extend(caps if side>0 else [list(reversed(f)) for f in caps]);rail_roles.extend(['retaining']*2)
                    for foot in (feet[0],feet[-1]):pillar([(foot[1][k]+foot[2][k])/2 for k in range(3)],.42,wall+.22)
                else:
                    for end in (0,1):
                        if tails[end]:pillar((feet[0] if end==0 else feet[-1])[0],.14,rail+.12)
        items.append({'part_id':spec['part_ids'][1 if side<0 else 2],'role':'RAIL','vertices':verts,'faces':faces,'roles':rail_roles,'contracts':[resolve(bridge['kind'],'RAIL',[spec['length'],.09,bridge['rail_height']])]})
    result=[]
    for item in items:
        materials=list(dict.fromkeys(item['roles']));result.append({'part_id':item['part_id'],'role':item['role'],'geometry':{'kind':'ENV_MESH','vertices':item['vertices'],'faces':item['faces'],'materials':materials,'face_materials':[materials.index(role) for role in item['roles']],'smooth':False,'bridge_id':bid,'bridge_part_id':item['part_id'],'bridge_role':item['role'],'bridge_asset_contracts':item['contracts']}})
    return result


def verify_plan_seams(bridge,parts,roads):
    """Check the realized road projection, not merely its authored centerline."""
    if bridge['kind']!='ROAD':return
    from building_creator.core.bridges import port_profile
    spec=shape(bridge);deck=next(p['geometry'] for p in parts if p['role']=='DECK')
    for p,ref in zip(bridge['points'],bridge['road_endpoints']):
        road=roads.get(ref['road_id'])
        if road is None:raise ValueError('교량 진입 도로의 계획이 없습니다: '+ref['road_id'])
        for offset,height in port_profile(bridge):
            target=[p[0]+spec['normal'][0]*offset,p[1]+spec['normal'][1]*offset,p[2]+height]
            if any(not any(math.dist(target,v)<=1e-7 for v in mesh['vertices']) for mesh in (road,deck)):raise ValueError('실현할 도로교·보도 접합이 기존 도로 투영과 다릅니다. 연결을 추측하지 않습니다: '+ref['road_id'])
        for mesh,label in ((road,ref['road_id']),(deck,bridge['bridge_id'])):
            end={i for i,v in enumerate(mesh['vertices']) if abs(sum((v[k]-p[k])*spec['direction'][k] for k in (0,1)))<=1e-7}
            if any(len(face)>=3 and set(face)<=end for face in mesh['faces']):raise ValueError('교량 연결 끝에 막힌 중복 마감 면이 있습니다: '+label)
