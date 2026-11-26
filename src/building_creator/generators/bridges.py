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


def road_landing_height(data,bridge,point):
    """Road surface height where a pedestrian landing's toe touches a road, else None.

    The soil beside a road on an embankment can be a metre below the carriageway
    within the width of the toe. A landing that touches the road therefore meets
    the road surface; everywhere else it still rests on the actual ground. Beside a
    road with a sidewalk that surface is the sidewalk top, 15 cm above the carriageway;
    a landing in line with the road's end meets the carriageway itself.
    """
    from building_creator.core.environment import road_strips
    reach=bridge['width']/2+.3;best=None
    for r in data.get('roads',{}).values():
        if r['ground_id']!=bridge['ground_id'] or r.get('frame_id')!=bridge['frame_id']:continue
        strips=road_strips(r)
        if not strips or min(polygon_distance(*point[:2],sp) for sp in strips)>reach:continue
        for a,b in zip(r['points'],r['points'][1:]):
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
            if road_z is not None and abs(road_z-point[2])<=.02:continue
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


def geometry(data,bridge):
    from building_creator.assets.bridge_kits import resolve
    from building_creator.generators.geometry import box,tube
    spec=verify_support(data,bridge);u,n=spec['direction'],spec['normal'];thickness=bridge['deck_thickness'];width=spec['total_width'];bid=bridge['bridge_id'];items=[]
    def transform(vertex):
        a=spec['path'][0];return [a[0]+u[0]*vertex[0]+n[0]*vertex[1],a[1]+u[1]*vertex[0]+n[1]*vertex[1],vertex[2]]
    half=bridge['width']/2;walk=bridge['sidewalk']
    profile=[(-width/2,-thickness),(width/2,-thickness),(width/2,.15),(half,.15),(half,0),(-half,0),(-half,.15),(-width/2,.15)] if walk else [(-width/2,-thickness),(width/2,-thickness),(width/2,0),(-width/2,0)]
    vehicle=bridge['kind']=='VEHICLE'
    section_roles=['retaining','curb','sidewalk','curb','asphalt','curb','sidewalk','curb'] if walk else ['retaining','curb','sidewalk' if bridge['kind']=='PEDESTRIAN' else 'asphalt','curb']
    vertices=[];faces=[];roles=[];count=len(profile)
    # A landing joined to another bridge's deck runs on, skewed, to close against that deck's edge.
    joints=deck_joints(data,bridge);openings=deck_openings(data,bridge)
    for index,p in enumerate(spec['path']):
        along=sum((p[k]-spec['path'][0][k])*u[k] for k in (0,1));joint=joints[0] if index==0 else joints[1] if index==3 else None
        if joint is None:vertices.extend(transform([along,offset,p[2]+height]) for offset,height in profile)
        else:vertices.extend(transform([along+joint['extend']+joint['skew']*offset,offset,p[2]+height]) for offset,height in profile)
    for i in range(3):
        a=count*i;b=a+count
        for j,role in enumerate(section_roles):faces.append([a+j,a+(j+1)%count,b+(j+1)%count,b+j]);roles.append(role)
    if free(bridge):faces.extend([list(reversed(range(count))),list(range(3*count,4*count))]);roles.extend(['retaining','retaining'])
    if vehicle:
        from building_creator.generators.environment import strip_mesh
        mesh=strip_mesh(spec['path'],-.045,.045,.008,'marking');first=len(vertices);vertices.extend(mesh['vertices']);faces.extend([[first+i for i in f] for f in mesh['faces']]);roles.extend(['marking']*len(mesh['faces']))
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
    stations=[0.,bridge['approach_length'],spec['length']-bridge['approach_length'],spec['length']]
    def level(station):
        """Deck surface height at a distance along the axis; flat beyond either landing."""
        for (d0,p0),(d1,p1) in zip(zip(stations,spec['path']),zip(stations[1:],spec['path'][1:])):
            if station<=d1:return p0[2]+max(0.,min(1.,(station-d0)/(d1-d0)))*(p1[2]-p0[2])
        return spec['path'][-1][2]
    def place(station,lateral,lift):return transform([station,lateral,level(station)+lift])
    for side in (-1,1):
        verts=[];faces=[];rail_roles=[]
        def add(mesh,role='fence_metal_dark'):
            offset=len(verts);verts.extend(mesh['vertices']);faces.extend([[offset+i for i in face] for face in mesh['faces']]);rail_roles.extend([role]*len(mesh['faces']))
        raise_walk=.15 if walk else 0.
        gaps=[(g0,g1) for opening_side,g0,g1 in openings if opening_side==side]
        if not vehicle and not gaps and joints==[None,None]:
            path=[[p[0]+side*n[0]*(width/2-.08),p[1]+side*n[1]*(width/2-.08),p[2]+raise_walk+bridge['rail_height']] for p in spec['path']]
            add(tube(path,.045,sides=8))
            for a,b in zip(spec['path'],spec['path'][1:]):
                length=math.dist(a[:2],b[:2]);count=math.ceil(length/2.)
                for i in range(count):
                    t=i/count;p=[a[k]+t*(b[k]-a[k]) for k in range(3)];x=p[0]+side*n[0]*(width/2-.08);y=p[1]+side*n[1]*(width/2-.08)
                    add(box((.08,.08,bridge['rail_height']),(x,y,p[2]+raise_walk+bridge['rail_height']/2)))
            p=spec['path'][-1];add(box((.08,.08,bridge['rail_height']),(p[0]+side*n[0]*(width/2-.08),p[1]+side*n[1]*(width/2-.08),p[2]+raise_walk+bridge['rail_height']/2)))
        else:
            # Runs of rail left between the skewed joint ends and the openings other bridges need.
            lateral=side*(width/2-.08)
            def end_station(end,offset):
                joint=joints[end];return stations[-1 if end else 0]+(joint['extend']+joint['skew']*offset if joint else 0.)
            runs=[];cursor=end_station(0,lateral);finish=end_station(1,lateral)
            for g0,g1 in gaps:
                if g0-.05-cursor>.3:runs.append((cursor,g0-.05))
                cursor=max(cursor,g1+.05)
            if finish-cursor>.3:runs.append((cursor,finish))
            wall=.7 if vehicle else 0.;post=bridge['rail_height']-wall
            for k0,k1 in runs:
                marks=[k0]+[d for d in stations if k0+1e-6<d<k1-1e-6]+[k1]
                add(tube([place(d,lateral,raise_walk+bridge['rail_height']) for d in marks],.045,sides=8))
                for d0,d1 in zip(marks,marks[1:]):
                    count=math.ceil((d1-d0)/2.)
                    for i in range(count):
                        x,y,z=place(d0+(d1-d0)*i/count,lateral,raise_walk+wall+post/2);add(box((.08,.08,post),(x,y,z)))
                x,y,z=place(k1,lateral,raise_walk+wall+post/2);add(box((.08,.08,post),(x,y,z)))
                if vehicle:
                    # Concrete parapet under the rail; its ends follow the same skew as the deck.
                    inner,outer=side*(width/2-.25),side*width/2;first=len(verts);rings=len(marks)
                    for i,d in enumerate(marks):
                        for offset,lift in ((inner,0.),(outer,0.),(outer,wall),(inner,wall)):
                            station=d
                            if i==0 and k0==end_station(0,lateral):station=end_station(0,offset)
                            if i==rings-1 and k1==end_station(1,lateral):station=end_station(1,offset)
                            verts.append(transform([station,offset,level(d)+raise_walk+lift]))
                    for i in range(rings-1):
                        a=first+4*i;b=a+4
                        for j in range(4):faces.append([a+j,a+(j+1)%4,b+(j+1)%4,b+j] if side>0 else [a+(j+1)%4,a+j,b+j,b+(j+1)%4]);rail_roles.append('retaining')
                    last=first+4*(rings-1);caps=[[first+3,first+2,first+1,first],[last,last+1,last+2,last+3]]
                    faces.extend(caps if side>0 else [list(reversed(f)) for f in caps]);rail_roles.extend(['retaining']*2)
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
