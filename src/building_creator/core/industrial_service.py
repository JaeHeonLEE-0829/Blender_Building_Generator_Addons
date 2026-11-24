"""Derived service manoeuvres between existing entry, turn and loading areas.

The caller resolves the explicit site/gate/yard/Asset bindings. These primitives
are derived geometry, never another authoritative road, site or editable path.
No shortest-path search, obstacle avoidance, position repair or scaling occurs.
"""
import math
from building_creator.assets.industrial_vehicle import resolve,KIND
from building_creator.core.vehicle_entry import finite,offset,ANGULAR_INTERVALS
from building_creator.core.industrial_clearance import xy,validate_yard
from building_creator.core.parcel_layout import hull
from building_creator.core.parcels import contains_polygon

KEY='org.buildingcreator.industrial_service_connection'
VERSION='1.0.0'
ENVIRONMENT_VERSION='1.46.0'
VERSIONS=(VERSION,'1.1.0')
REVERSE_ENVIRONMENT_VERSION='1.47.0'
SETTINGS=('version','entry_side','loading_side','entry_radius','loading_radius','margin')
FIELDS={*SETTINGS,'surface','surface_hash','source_token'}


def settings_fields(value):return (*SETTINGS,'loading_motion') if value.get('version')=='1.1.0' else SETTINGS


def fields(value):return FIELDS|({'loading_motion'} if value.get('version')=='1.1.0' else set())


def environment_version(value):return REVERSE_ENVIRONMENT_VERSION if value.get('version')=='1.1.0' else ENVIRONMENT_VERSION


def record(use):return use.get('extensions',{}).get(KEY)


def overlap_area(convex,other):
    """Exact area against the known convex sweep, including concave targets.

    Triangulate only the target. Repeatedly triangulating the hundreds of
    tangent-bound sweep vertices per fence part is unnecessary work. This uses
    the same clipping and positive-area rule as the generic region check.
    """
    from building_creator.core.ground_surface import clip_halfplane,polygon_area
    from building_creator.core.regions import triangles,area
    if any(max(p[k] for p in convex)<min(p[k] for p in other) or max(p[k] for p in other)<min(p[k] for p in convex) for k in (0,1)):return 0.
    if area(convex)<0:convex=list(reversed(convex))
    total=0.
    for triangle in triangles(other):
        piece=triangle
        for a,b in zip(convex,convex[1:]+convex[:1]):
            piece=clip_halfplane(piece,a,b)
            if polygon_area(piece)<=1e-12:break
        total+=polygon_area(piece)
    return total


def records(data,site_id=None):
    from building_creator.core.yards import patches
    from building_creator.core.industrial_clearance import KEY as USE
    for pid,p in data.get('parcels',{}).items():
        for yard in patches(p.get('yard')):
            use=yard.get('extensions',{}).get(USE)
            if use is not None and record(use) is not None and (site_id is None or use.get('site_id')==site_id):yield pid,yard,use,record(use)


def physical(data,site_id):
    """Small known physical projection for existing fence/yard dependencies."""
    return [[pid,y['yard_id'],{k:v[k] for k in (*settings_fields(v),'surface_hash','source_token')}] for pid,y,u,v in records(data,site_id)]


def source_token(data,pid,yard,use):
    from building_creator.core.values import digest
    from building_creator.core.access_surface import physical as access_physical,profile
    from building_creator.core.parcels import root
    from building_creator.core.industrial_clearance import references
    from building_creator.core.fences import FLAGS
    p=data['parcels'][pid];sid,site,fid,fence,_=references(data,p,use);g=data['grounds'][root(data,p['ground_id'])];v=profile(site)
    if v is None:raise ValueError('서비스 연결에는 명시적인 기존 차량 진입 회전이 필요합니다: '+sid)
    physical_ground={k:x for k,x in g.items() if k not in ('extensions','name','owner_id','frame_id',*FLAGS)}
    fixed_use={k:use[k] for k in ('version','vehicle_kind','asset_binding','site_id','gate_id','turn_center','turn_radius','loading_center','loading_length','loading_width','loading_yaw')}
    road={k:x for k,x in data['roads'][v['road_id']].items() if k not in FLAGS};attachment={k:x for k,x in fence.items() if k not in ('support_token','extensions',*FLAGS)}
    attachment['edges']={eid:{k:x for k,x in edge.items() if k not in FLAGS} for eid,edge in fence['edges'].items()}
    if fence.get('gate'):attachment['gate']={k:x for k,x in fence['gate'].items() if k not in FLAGS}
    return digest([pid,p['ground_id'],p['region_id'],p['polygon'],yard['yard_id'],yard['polygon'],yard['surface_hash'],yard['material'],fixed_use,site['access'],access_physical(site),{k:v[k] for k in ('road_id','segment_id','gate_id','end_point_id','ramp_point_id')},physical_ground,road,fid,attachment])


def bound(data,pid,yard,use,value):
    from building_creator.core.industrial_clearance import references
    from building_creator.core.vehicle_entry import derived
    from building_creator.core.parcels import root
    from building_creator.core.values import digest
    p=data['parcels'][pid];sid,site,fid,fence,part=references(data,p,use)
    if fence.get('gate',{}).get('opened') is not True:raise ValueError('서비스 차량 연결은 명시적으로 열린 대문에서만 지원합니다. 대문을 자동으로 열지 않습니다: '+sid+' / '+use['gate_id']+' / '+yard['yard_id'])
    if any(p.get(k)!=site.get(k) for k in ('owner_id','frame_id','ground_id')):raise ValueError('서비스 연결의 소유자·프레임·지면이 다릅니다: '+sid)
    g=data['grounds'][root(data,p['ground_id'])]
    if p['ground_id']!=root(data,p['ground_id']) or g['kind']!='TERRAIN' or g.get('surface_version',1)<3:raise ValueError('이번 서비스 연결은 환경 소유 두꺼운 지형에서 지원합니다. 외부·연결·적용 지형을 바꾸지 않습니다.')
    if not isinstance(value,dict) or value.get('version') not in VERSIONS:raise ValueError('미지원 서비스 연결 기록은 읽기 전용으로 보존합니다.')
    if value.get('source_token')!=source_token(data,pid,yard,use):raise ValueError('서비스 연결의 기존 진입·도로·대문·회차/하역 참조가 변경됐습니다. 연결을 명시적으로 해제/재작성하세요: '+yard['yard_id']+' / '+sid)
    surface=value.get('surface')
    if not isinstance(surface,list) or not surface or len(surface)>20000 or any(len(t)!=3 or any(len(p)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) for x in p) for p in t) for t in surface) or digest(surface)!=value.get('surface_hash'):raise ValueError('서비스 연결의 실측 지면 삼각형·해시를 보존하세요: '+yard['yard_id'])
    entry=derived(data,site)
    if entry is None:raise ValueError('명시적인 기존 도로 회전 앞치마를 먼저 확정하세요: '+sid)
    try:q=derive(entry,yard,use,value)
    except ValueError as exc:raise ValueError(str(exc)+' / '+sid+' / '+yard['yard_id']) from exc
    q.update(parcel_id=pid,yard_id=yard['yard_id'],site_id=sid,gate_id=use['gate_id'],surface=surface,yard_polygon=yard['polygon'],yard_surface=yard['surface'],entry=entry)
    # The existing gate must be completely behind the rear clearance at the
    # branch; the manoeuvre cannot begin inside its opening or side supports.
    gate_mid=[(part['a'][k]+part['b'][k])/2 for k in (0,1)];n=entry['entry_normal'];box=q['asset']['clearance'][0];back=box['transform']['position'][0]-box['dimensions'][0]/2
    if sum((q['branch'][k]-gate_mid[k])*n[k] for k in (0,1))+back<.5:raise ValueError('차량 전체가 기존 대문을 지난 뒤의50cm 여유에서만 분기합니다: '+sid+' / '+use['gate_id'])
    return q


def derived(data,site_id,*,local=False):
    values=list(records(data,site_id))
    if not values:return None
    if len(values)!=1:raise ValueError('같은 대지에 여러 서비스 연결을 추측해 결합하지 않습니다: '+site_id)
    if local:
        # The generator's internal projection deliberately removes frames and
        # scene-wide links. The complete public document is validated before
        # this projection; derive geometry from its unchanged local values.
        from building_creator.core.vehicle_entry import derived as entry_derived
        pid,yard,use,value=values[0]
        if not isinstance(value,dict) or value.get('version') not in VERSIONS:raise ValueError('미지원 내부 서비스 연결을 실현하지 않습니다.')
        entry=entry_derived(data,data['sites'][site_id]);q=derive(entry,yard,use,value);q.update(parcel_id=pid,yard_id=yard['yard_id'],site_id=site_id,gate_id=use['gate_id'],surface=value['surface'],yard_polygon=yard['polygon'],yard_surface=yard['surface'],entry=entry);return q
    return bound(data,*values[0])


def refresh_sources(data,parcel_ids):
    """Only after a validated explicit GROUP/import maps the known identities.

    All coordinates, capture bytes, unknown values and exact Asset bindings
    remain unchanged. Ordinary edits must pass the existing token, not refresh.
    """
    targets=set(parcel_ids)
    for pid,yard,use,value in records(data):
        if pid in targets:
            if not isinstance(value,dict) or value.get('version') not in VERSIONS:raise ValueError('미지원 서비스 연결의 참조를 추측해 재배정하지 않습니다: '+yard['yard_id'])
            value['source_token']=source_token(data,pid,yard,use)


def validate_document(document):
    if document._local:return
    from building_creator.core.frames import point
    from building_creator.core.parcels import root
    from building_creator.core.regions import polygon
    overlap=overlap_area
    from building_creator.core.access import clearance
    from building_creator.core.environment import road_strips,polygon_distance
    from building_creator.core.facilities import areas
    from building_creator.core.yards import patches
    from building_creator.core.vegetation import rows,plant_radius
    from building_creator.core.fences import layout
    d=document.data;seen=set()
    for pid,yard,use,value in records(d):
        sid=use['site_id']
        if sid in seen:raise ValueError('대지 하나의 서비스 연결은 명시 마당 하나만 지원합니다: '+sid)
        seen.add(sid);q=bound(d,pid,yard,use,value);p=d['parcels'][pid];frame=d['frames'][p['frame_id']];gid=root(d,p['ground_id']);g=d['grounds'][gid];x0,y0,x1,y1=g['bounds'];ground=[[x0,y0],[x1,y0],[x1,y1],[x0,y1]]
        def local(item,poly):return [point(frame,point(d['frames'][item['frame_id']],v),inverse=True)[:2] for v in poly]
        # ENTRY_APPROACH is already the accepted unchanged gate/site corridor.
        # Every newly added turn/connect region must remain in this parcel.
        for segment in q['segments'][1:]:
            poly=segment['paving_polygon'];role=segment['role']
            if not contains_polygon(p['polygon'],poly) or not contains_polygon(ground,poly) or not contains_polygon(polygon(d['regions'][p['region_id']]),poly):raise ValueError('서비스 연결 포장이 명시한 필지·지면·구역 범위 밖입니다: '+yard['yard_id']+' / '+role)
            for oid,other in d['sites'].items():
                if root(d,other['ground_id'])!=gid:continue
                bodies=[other['polygon']]+([] if oid==sid else clearance(other))
                if any(overlap(poly,local(other,body))>1e-7 for body in bodies):raise ValueError('서비스 연결이 보호 대지·다른 진입로와 충돌합니다: '+sid+' / '+oid+' / '+role)
            for oid,other in d['parcels'].items():
                if root(d,other['ground_id'])!=gid:continue
                if oid!=pid and overlap(poly,local(other,other['polygon']))>1e-7:raise ValueError('서비스 연결이 선택하지 않은 필지를 침범합니다: '+oid+' / '+role)
                for other_yard in patches(other.get('yard')):
                    if other_yard['yard_id']!=yard['yard_id'] and overlap(poly,local(other,other_yard['polygon']))>1e-7:raise ValueError('서비스 연결이 선택하지 않은 마당을 사용합니다: '+other_yard['yard_id'])
            for fid,fence in d.get('fences',{}).items():
                if root(d,fence['ground_id'])!=gid:continue
                for part in layout(d,fence):
                    if fence.get('gate',{}).get('gate_id')==use['gate_id'] and part['role'] in ('SWING','SLIDE'):continue
                    if overlap(poly,local(fence,part['footprint']))>1e-7:raise ValueError('서비스 연결이 기존 담장 부품과 충돌합니다: '+fid+' / '+part['part_id'])
            for rid,road in d['roads'].items():
                if root(d,road['ground_id'])==gid and any(overlap(poly,local(road,strip))>1e-7 for strip in road_strips(road)):raise ValueError('서비스 연결이 기존 도로·보도를 침범합니다: '+rid)
            for fid,item in d.get('facilities',{}).items():
                if root(d,item['ground_id'])==gid and any(overlap(poly,local(item,body))>1e-7 for body in areas(item)):raise ValueError('서비스 연결이 시설·정비 여유와 충돌합니다: '+fid)
            for plant_gid,settings in d.get('vegetation',{}).items():
                if root(d,plant_gid)!=gid:continue
                if 'frozen_points' not in settings:raise ValueError('서비스 연결 전에 같은 지면의 기존 식생을 안정적으로 고정하세요. 자동 제거·재배치하지 않습니다.')
                for kind,row in rows(settings):
                    at=local(settings,[row[:3]])[0]
                    if polygon_distance(*at,poly)<plant_radius(kind,row[3])-1e-6:raise ValueError('서비스 연결이 기존 식생과 충돌합니다: '+str(row[6] if len(row)>6 else row[:3]))


def angle_difference(a,b):return (a-b+math.pi)%math.tau-math.pi


def corners(binding):
    if not isinstance(binding,dict) or not binding:raise ValueError('연결할 차량의 정확한 Asset 바인딩이 필요합니다.')
    asset=resolve(KIND,binding);box=asset['clearance'][0]
    if box['shape']!='BOX' or box['transform']['position'][1]!=0:raise ValueError('차량 연결의 미지원 여유 형상을 추측해 대체하지 않습니다.')
    cx=box['transform']['position'][0];length,width,_=box['dimensions']
    return asset,[(x,y) for x in (cx-length/2,cx+length/2) for y in (-width/2,width/2)]


def pose(segment,fraction):
    finite(fraction,'주행 구간 위치',0.,1.)
    if segment['kind']=='LINE':
        a,b=segment['rear_start'],segment['rear_end']
        return [a[k]+fraction*(b[k]-a[k]) for k in (0,1)],segment['heading_start']
    theta=segment['start_angle']+fraction*segment['sweep'];c=segment['center'];r=segment['radius'];sign=1 if segment['sweep']>0 else -1
    heading=theta+sign*math.pi/2
    if segment.get('motion','FORWARD')=='REVERSE':heading+=math.pi
    return [c[0]+r*math.cos(theta),c[1]+r*math.sin(theta)],heading


def travel_sign(motion):
    if motion not in ('FORWARD','REVERSE'):raise ValueError('구간의 전진/후진을 명시적으로 선택하세요.')
    return -1 if motion=='REVERSE' else 1


def line(start,end,*,heading,binding,margin=.1,role='LINE',motion='FORWARD'):
    a,b=xy(start,'직선 시작'),xy(end,'직선 끝');finite(heading,'직선 진입 방향');finite(margin,'연결 포장 가장자리',0.,.5)
    distance=math.dist(a,b);u=[math.cos(heading),math.sin(heading)];n=[-u[1],u[0]];motion_sign=travel_sign(motion)
    if distance<.1 or motion_sign*sum((b[k]-a[k])*u[k] for k in (0,1))<0 or abs(sum((b[k]-a[k])*n[k] for k in (0,1)))>1e-7:raise ValueError('명시 직선은10cm 이상이며 앞 구간의 진행 방향과 정확히 이어져야 합니다: '+role)
    _,box=corners(binding);poly=hull([[p[k]+u[k]*x+n[k]*y for k in (0,1)] for p in (a,b) for x,y in box])
    result={'role':role,'kind':'LINE','rear_start':a,'rear_end':b,'heading_start':heading,'heading_end':heading,'length':distance,'clearance_polygon':poly,'paving_polygon':offset(poly,margin),'continuous_tangent_bound':True,'max_radial_overestimate':0.}
    if motion=='REVERSE':result['motion']=motion
    return result


def arc(center,radius,start_angle,sweep,*,binding,margin=.1,role='ARC',motion='FORWARD'):
    c=xy(center,'회전 중심');asset,box=corners(binding);finite(radius,'후륜 축 연결 반경',asset['vehicle']['min_rear_axle_turn_radius'],24.)
    finite(start_angle,'회전 시작 각도');finite(sweep,'명시 회전 각도',-math.tau,math.tau);finite(margin,'연결 포장 가장자리',0.,.5)
    if abs(sweep)<1e-8:raise ValueError('연결 회전 구간이 퇴화했습니다: '+role)
    sign=1 if sweep>0 else -1;motion_sign=travel_sign(motion);count=max(1,math.ceil(abs(sweep)/(math.pi/(2*ANGULAR_INTERVALS))));delta=sweep/count;den=2*math.cos(delta/2)**2;points=[];outer=0.
    for x,y in box:
        # At angle theta: rear is R*radial, forward is sign*tangent.
        # Each clearance corner therefore traces one exact circle about c.
        radial=radius-motion_sign*sign*y;tangent=motion_sign*sign*x;outer=max(outer,math.hypot(radial,tangent));previous=None
        for index in range(count+1):
            theta=start_angle+index*delta;co,si=math.cos(theta),math.sin(theta);v=[radial*co-tangent*si,radial*si+tangent*co]
            points.append([c[k]+v[k] for k in (0,1)])
            if previous is not None:points.append([c[k]+(previous[k]+v[k])/den for k in (0,1)])
            previous=v
    poly=hull(points)
    result={'role':role,'kind':'ARC','center':c,'radius':radius,'start_angle':start_angle,'sweep':sweep,'length':radius*abs(sweep),'clearance_polygon':poly,'paving_polygon':offset(poly,margin),'continuous_tangent_bound':True,'max_radial_overestimate':outer*(1/math.cos(delta/2)-1)}
    if motion=='REVERSE':result['motion']=motion
    result['rear_start'],result['heading_start']=pose(result,0.);result['rear_end'],result['heading_end']=pose(result,1.)
    return result


def directed_sweep(start,end,sign):
    value=(sign*(end-start))%math.tau
    return sign*(0. if min(value,math.tau-value)<1e-10 else value)


def tangent(first,r1,sign1,second,r2,sign2):
    """The explicit handedness selects one forward common circle tangent.

    For direction u, radius contact is -hand*R*left(u). Thus the signed
    projection of centre difference on left(u) is hand2*R2-hand1*R1.
    The positive longitudinal root gives forward travel, with no path search.
    """
    a,b=xy(first,'기존 회차 중심'),xy(second,'하역 접근 회전 중심')
    if sign1 not in (-1,1) or sign2 not in (-1,1):raise ValueError('연결 회전 방향을 명시하세요.')
    for r in (r1,r2):finite(r,'접선 반경',8.,24.)
    d=[b[k]-a[k] for k in (0,1)];distance=math.hypot(*d);difference=sign2*r2-sign1*r1
    if distance<=abs(difference)+.1:raise ValueError('명시한 회전 방향 사이에10cm 이상의 유효한 전진 접선이 없습니다. 반경·하역 위치를 자동 변경하지 않습니다.')
    heading=math.atan2(d[1],d[0])-math.asin(difference/distance);n=[-math.sin(heading),math.cos(heading)]
    return ([a[k]-sign1*r1*n[k] for k in (0,1)],[b[k]-sign2*r2*n[k] for k in (0,1)],heading)


def derive(entry,yard,use,settings):
    """Explicit entry tangent -> reserved turn circle -> explicit loading pose.

    Existing entry and captured yard coordinates are read unchanged. The user
    chooses LEFT/RIGHT entry and loading handedness, and both connecting radii.
    A blocked recipe is never replaced by another side, family or location.
    Native support, actual paving joints and protected-resource checks are
    mandatory caller responsibilities before accepting this derived route.
    """
    if not isinstance(settings,dict) or settings.get('version') not in VERSIONS:raise ValueError('미지원 서비스 연결 기록은 보존합니다.')
    motion=settings['loading_motion'] if settings['version']=='1.1.0' and 'loading_motion' in settings else 'FORWARD'
    if settings['version']=='1.1.0' and 'loading_motion' not in settings:raise ValueError('하역 전진/후진과 회차 접점의 정지·변속을 명시적으로 선택하세요.')
    motion_sign=travel_sign(motion);reverse=motion_sign<0
    if settings.get('entry_side') not in ('LEFT','RIGHT') or settings.get('loading_side') not in ('LEFT','RIGHT'):raise ValueError('진입·하역 연결의 좌/우 회전을 각각 명시적으로 선택하세요.')
    result=validate_yard(yard,use);asset=entry['asset'];binding=asset['binding']
    if result['asset']['binding']!=binding:raise ValueError('진입과 회차/하역이 서로 다른 차량 Asset을 참조합니다.')
    r=finite(settings.get('entry_radius'),'진입 연결 반경',asset['vehicle']['min_rear_axle_turn_radius'],24.);lr=finite(settings.get('loading_radius'),'하역 연결 반경',asset['vehicle']['min_rear_axle_turn_radius'],24.)
    margin=finite(settings.get('margin'),'명시 서비스 포장 가장자리',.05,.3);h=1 if settings['entry_side']=='LEFT' else -1;lh=1 if settings['loading_side']=='LEFT' else -1
    n=xy(entry['entry_normal'],'기존 진입 방향')
    if abs(math.hypot(*n)-1)>1e-10:raise ValueError('기존 진입 방향의 정규화된 참조가 다릅니다.')
    m=[-h*n[1],h*n[0]];heading=math.atan2(n[1],n[0]);origin=xy(entry['origin'],'기존 도로 원점');c=result['turn_center'];tr=result['rear_axle_radius'];q=[c[k]+tr*n[k] for k in (0,1)]
    station=sum((q[k]-origin[k])*n[k] for k in (0,1))-r;start=[origin[k]+station*n[k] for k in (0,1)]
    first=entry['rear_end'];stop=entry['rear_stop']
    if sum((start[k]-first[k])*n[k] for k in (0,1))<.1 or sum((stop[k]-start[k])*n[k] for k in (0,1))<0:raise ValueError('기존 대문 이후 차량 포장 안에서 회차 진입 분기점을 보존할 수 없습니다. 기존 정지점·건물 출입을 이동하지 않습니다.')
    center=[start[k]+r*m[k] for k in (0,1)];segments=[line(first,start,heading=heading,binding=binding,margin=margin,role='ENTRY_APPROACH')]
    turn=arc(center,r,math.atan2(start[1]-center[1],start[0]-center[0]),h*math.pi/2,binding=binding,margin=margin,role='ENTRY_TURN');segments.append(turn)
    segments.append(line(turn['rear_end'],q,heading=heading+h*math.pi/2,binding=binding,margin=margin,role='TURN_CONNECT'))
    yaw=use['loading_yaw'];u=[math.cos(yaw),math.sin(yaw)];left=[-u[1],u[0]];box=asset['clearance'][0]
    target=[use['loading_center'][k]-box['transform']['position'][0]*u[k] for k in (0,1)];load_center=[target[k]+motion_sign*lh*lr*left[k] for k in (0,1)]
    at,bt,tangent_heading=tangent(c,tr,motion_sign*h,load_center,lr,lh)
    sweep=directed_sweep(math.atan2(n[1],n[0]),math.atan2(at[1]-c[1],at[0]-c[0]),h)
    if sweep:segments.append(arc(c,tr,math.atan2(n[1],n[0]),sweep,binding=binding,margin=margin,role='RESERVED_TURN'))
    gear_stop=({'after_role':segments[-1]['role'],'rear':at,'heading':tangent_heading+math.pi,'before':'FORWARD','after':'REVERSE'} if reverse else None)
    segments.append(line(at,bt,heading=tangent_heading+math.pi if reverse else tangent_heading,binding=binding,margin=margin,role='LOAD_CONNECT',motion=motion))
    start_angle=math.atan2(bt[1]-load_center[1],bt[0]-load_center[0]);sweep=directed_sweep(start_angle,math.atan2(target[1]-load_center[1],target[0]-load_center[0]),lh)
    if sweep:segments.append(arc(load_center,lr,start_angle,sweep,binding=binding,margin=margin,role='LOAD_TURN',motion=motion))
    for a,b in zip(segments,segments[1:]):
        if math.dist(a['rear_end'],b['rear_start'])>1e-7 or abs(angle_difference(a['heading_end'],b['heading_start']))>1e-10:raise ValueError('서비스 연결의 후륜 위치·진행 접선이 끊어졌습니다: '+a['role']+' / '+b['role'])
    end,last_heading=pose(segments[-1],1.)
    if math.dist(end,target)>1e-7 or abs(angle_difference(last_heading,yaw))>1e-10:raise ValueError('선택한 하역 위치·방향에 정확히 연결되지 않습니다.')
    _,body=corners(binding);last_box=[[target[k]+u[k]*x+left[k]*y for k in (0,1)] for x,y in body]
    if not contains_polygon(result['loading_polygon'],hull(last_box)):raise ValueError('기존 하역 공간이 최종 차량 전체 여유를 포함하지 못합니다.')
    result={'segments':segments,'branch':start,'turn_join':q,'loading_rear':target,'loading_heading':yaw,'asset':asset,'margin':margin,'yard_surface':yard['surface'],'length':sum(s['length'] for s in segments),'scope':'Derived continuous rigid BOX geometry only; caller must validate every actual support/joint, ownership and protected resource. No dynamics proof.'}
    if reverse:result['gear_stops']=[gear_stop]
    return result
