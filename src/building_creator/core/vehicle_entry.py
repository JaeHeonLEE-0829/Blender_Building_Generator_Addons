"""Derived continuous rigid-vehicle quarter turn, never another road/path authority.

Each clearance corner traces a circle. End points and intersections of adjacent
circle tangents enclose the complete arc, including between rendering stations.
Their convex hull therefore encloses every rigid BOX pose, not only sampled
poses. Road/site/yard references and actual support are validated by callers.
"""
import math
from building_creator.assets.industrial_vehicle import resolve as vehicle_asset,KIND
from building_creator.core.parcel_layout import hull
from building_creator.core.ground_surface import clip_halfplane,polygon_area

ANGULAR_INTERVALS=90
VERSION='1.0.0'


def finite(value,label,minimum=None,maximum=None):
    if type(value) not in (int,float) or not math.isfinite(value) or minimum is not None and value<minimum or maximum is not None and value>maximum:raise ValueError(label+'의 유한한 지원 범위를 확인하세요.')
    return value


def offset(polygon,distance):
    """Outward parallel offset of an already convex CCW derived envelope."""
    finite(distance,'포장 가장자리 여유',0.,.5)
    if not distance:return [list(p) for p in polygon]
    normals=[]
    for a,b in zip(polygon,polygon[1:]+polygon[:1]):
        length=math.dist(a,b)
        if length<1e-9:raise ValueError('차량 포장의 파생 경계가 퇴화했습니다.')
        normals.append([(b[1]-a[1])/length,(a[0]-b[0])/length])
    result=[]
    for i,p in enumerate(polygon):
        a,b=normals[i-1],normals[i];den=1+sum(x*y for x,y in zip(a,b))
        if den<1e-8:raise ValueError('차량 포장 가장자리의 안전한 코너 치수를 지원하지 않습니다.')
        result.append([p[k]+distance*(a[k]+b[k])/den for k in (0,1)])
    return result


def quarter_turn(*,binding,radius=8.,road_width=7.,margin=.1):
    """Local +X arrival / +Y entry; caller maps the explicit road directions.

    Origin is the road centreline projection of the existing site entry.
    The rear axle turns from (-R,0) to (0,R). The result is a conservative
    support/clearance envelope, not a traffic or articulated-vehicle simulation.
    """
    if not isinstance(binding,dict) or not binding:raise ValueError('회전할 기존 설계 차량의 정확한 Asset 바인딩을 선택하세요.')
    asset=vehicle_asset(KIND,binding);radius=finite(radius,'후륜 축 반경',asset['vehicle']['min_rear_axle_turn_radius'],24.)
    finite(road_width,'기존 도로 실제 폭',3.1,30.);finite(margin,'명시 포장 여유',0.,.5)
    box=asset['clearance'][0]
    if box['shape']!='BOX' or box['transform']['position'][1]!=0:raise ValueError('미지원 차량 여유의 형상을 추측해 변환하지 않습니다.')
    cx=box['transform']['position'][0];length,width,height=box['dimensions'];corners=[(x,y) for x in (cx-length/2,cx+length/2) for y in (-width/2,width/2)]
    center=(-radius,radius);points=[];delta=math.pi/(2*ANGULAR_INTERVALS);den=2*math.cos(delta/2)**2;outer=0.
    for x,y in corners:
        vector=(x,y-radius);outer=max(outer,math.hypot(*vector));previous=None
        for i in range(ANGULAR_INTERVALS+1):
            angle=i*delta;c,s=math.cos(angle),math.sin(angle);v=(c*vector[0]-s*vector[1],s*vector[0]+c*vector[1]);points.append([center[k]+v[k] for k in (0,1)])
            if previous is not None:points.append([center[k]+(previous[k]+v[k])/den for k in (0,1)])
            previous=v
    envelope=hull(points);paving=offset(envelope,margin)
    # Only the explicit near-side road boundary is removed. A far-side or road
    # end intrusion is a blocked case, not another automatic paving patch.
    if min(v[1] for v in envelope)<-road_width/2:raise ValueError('차량의 연속 회전이 기존 도로 반대편 범위까지 벗어납니다. 도로를 자동 확장하지 않습니다.')
    apron=clip_halfplane(paving,[-1.,road_width/2],[1.,road_width/2])
    if polygon_area(apron)<.01:raise ValueError('도로 밖 차량 진입 앞치마 영역이 퇴화했습니다.')
    return {'asset':asset,'rear_axle_radius':radius,'rear_start':[-radius,0.],'rear_end':[0.,radius],'center':list(center),
            'clearance_polygon':envelope,'paving_polygon':apron,'clearance_height':height,'margin':margin,
            'continuous_tangent_bound':True,'max_radial_overestimate':outer*(1/math.cos(delta/2)-1),'angular_intervals':ANGULAR_INTERVALS}


def project(road,segment,site,*,end_index,value,surface_width):
    """Project only the caller's resolved segment and existing authored path.

    No proximity lookup, reference repair, terrain modification, or stored
    coordinates are introduced here. Document ownership/gate checks belong to
    the existing access proposal and public document validation.
    """
    if not isinstance(value,dict) or value.get('version')!=VERSION:raise ValueError('미지원 차량 진입 회전 기록을 보존합니다.')
    if not isinstance(value.get('asset_binding'),dict) or not value['asset_binding']:raise ValueError('차량 회전의 정확한 Asset 바인딩이 없습니다.')
    direction=value.get('arrival')
    if direction not in ('FORWARD','REVERSE'):raise ValueError('명시한 도로 구간의 정방향/역방향 진입을 선택하세요.')
    if type(segment) is not int or not 0<=segment<len(road.get('points',[]))-1:raise ValueError('명시한 기존 도로 구간 참조가 범위 밖입니다.')
    if road.get('sidewalk',0)!=0 or road.get('surface_version',1)<3:raise ValueError('차량 앞치마는 기존 보도 없는 두꺼운 도로에서 지원합니다.')
    from building_creator.core.road_curves import segments
    if segments(road):raise ValueError('곡선 도로의 회전 진입을 직선으로 추측하지 않습니다.')
    a,b=road['points'][segment:segment+2];length=math.dist(a[:2],b[:2]);width=road['width'];finite(width,'도로 폭',3.1,30.)
    if length<1. or abs(b[2]-a[2])>1e-8:raise ValueError('이번 차량 앞치마는 기존 수평 직선 구간만 지원합니다. 도로 높이는 변경하지 않습니다.')
    path=site.get('access',[])
    if type(end_index) is not int or not 2<=end_index<len(path)-2:raise ValueError('차량 포장 끝점과 건물 출입 두 점을 유지하세요.')
    first,last=path[0],path[end_index];distance=math.dist(first[:2],last[:2])
    if distance<6.:raise ValueError('기존 차량 진입 직선 길이가 부족합니다.')
    n=[(last[i]-first[i])/distance for i in (0,1)];u=[(b[i]-a[i])/length for i in (0,1)];side=sum((first[i]-a[i])*[-u[1],u[0]][i] for i in (0,1))
    if abs(abs(side)-width/2)>1e-7 or abs(sum(n[i]*u[i] for i in (0,1)))>1e-7 or sum(n[i]*[-u[1],u[0]][i] for i in (0,1))*side<=0:raise ValueError('기존 도로 가장자리에서 필지로 향하는 직교 진입만 지원합니다.')
    if abs(first[2]+.02-a[2])>1e-7:raise ValueError('기존 차량 포장과 실제 도로 상면 높이가 다릅니다.')
    for p in path[:end_index+1]:
        if abs((p[0]-first[0])*n[1]-(p[1]-first[1])*n[0])>1e-7:raise ValueError('기존 차량 접근 구간의 직선 방향을 유지하세요.')
    for x,y in zip(path[:end_index],path[1:end_index+1]):
        step=sum((y[i]-x[i])*n[i] for i in (0,1))
        if step<.1 or abs(y[2]-x[2])/step>.08:raise ValueError('차량 회전 진입의 기존 종단 경사는8% 이하이며 점 간격은10cm 이상입니다.')
    # Retain a physical shoulder outside the unchanged3.1m clearance BOX.
    # This adds pavement; it never shrinks the design vehicle or relaxes tests.
    finite(surface_width,'회전 포장 폭(차량 여유3.1m+양쪽5cm 가장자리)',3.2,3.7)
    required=vehicle_asset(KIND,value.get('asset_binding'))['clearance'][0]['dimensions'][1]
    result=quarter_turn(binding=value.get('asset_binding'),radius=value.get('radius'),road_width=width,margin=(surface_width-required)/2)
    if direction=='REVERSE':u=[-v for v in u]
    origin=[first[i]-n[i]*width/2 for i in (0,1)]
    def at(p):return [origin[i]+u[i]*p[0]+n[i]*p[1] for i in (0,1)]
    for p in [*result['clearance_polygon'],*result['paving_polygon']]:
        world=at(p);along=sum((world[i]-a[i])*(b[i]-a[i])/length for i in (0,1))
        if not 0<=along<=length:raise ValueError('연속 회전 여유가 명시한 도로 구간 끝을 벗어납니다. 이웃 도로로 추측해 연결하지 않습니다.')
    stations=[[width/2+sum((p[i]-first[i])*n[i] for i in (0,1)),p[2]+.02] for p in path[:end_index+1]]
    box=result['asset']['clearance'][0];front=box['transform']['position'][0]+box['dimensions'][0]/2;back=box['transform']['position'][0]-box['dimensions'][0]/2;half=box['dimensions'][1]/2;stop=stations[-1][0]-front-.1
    if stop<result['rear_end'][1] or max(p[1] for p in result['paving_polygon'])>stations[-1][0]:raise ValueError('차량 전체 회전·앞면 여유와10cm 정지 이격이 지정 포장 끝점을 벗어납니다.')
    straight=[[-half,result['rear_end'][1]+back],[half,result['rear_end'][1]+back],[half,stations[-1][0]-.1],[-half,stations[-1][0]-.1]]
    return {**result,'clearance_polygon':hull([at(p) for p in result['clearance_polygon']]),'paving_polygon':hull([at(p) for p in result['paving_polygon']]),
            'rear_start':at(result['rear_start']),'rear_end':at(result['rear_end']),'rear_stop':at([0.,stop]),'stop_margin':.1,'straight_clearance_polygon':hull([at(p) for p in straight]),'center':at(result['center']),'origin':origin,'entry_normal':n,'stations':stations}


def derived(data,site):
    from building_creator.core.access_surface import profile,end_index
    from building_creator.core.road_frontage import KEY as FRONTAGE,resolve
    value=profile(site)
    if value is None or value.get('version')!='1.1.0':return None
    road=data['roads'][value['road_id']];parcel=data['parcels'][site['parcel_id']];front=parcel['extensions'][FRONTAGE]
    return project(road,resolve(road,front),site,end_index=end_index(site),value=value['entry_turn'],surface_width=value['width'])


def validate_document(document):
    if document._local:return
    from building_creator.core.access_surface import profile
    from building_creator.core.parcels import contains_polygon,root
    from building_creator.core.frames import point
    from building_creator.core.regions import polygon,overlap
    from building_creator.core.access import clearance
    from building_creator.core.facilities import areas
    from building_creator.core.vegetation import rows,plant_radius
    from building_creator.core.environment import polygon_distance,road_strips
    d=document.data
    for sid,site in d['sites'].items():
        value=derived(d,site)
        if value is None:continue
        p=d['parcels'][site['parcel_id']];frame=d['frames'][site['frame_id']];gid=root(d,site['ground_id']);bodies=[value['clearance_polygon'],value['straight_clearance_polygon']];paving=value['paving_polygon']
        for jid,junction in d.get('road_junctions',{}).items():
            if not any(m['road_id']==profile(site)['road_id'] for m in junction['members']):continue
            width=max(d['roads'][m['road_id']]['width']+2*d['roads'][m['road_id']].get('sidewalk',0) for m in junction['members']);reach=value['rear_axle_radius']+6.8+2*width+profile(site)['width']
            if math.dist(site['access'][0][:2],junction['center'][:2])<reach:raise ValueError('교차로 접근 영역과 연속 차량 회전의 명시적 공동 접합은 아직 지원하지 않습니다: '+sid+' / '+jid)
        def local(item,poly):return [point(frame,point(d['frames'][item['frame_id']],v),inverse=True)[:2] for v in poly]
        g=d['grounds'][site['ground_id']];x0,y0,x1,y1=g['bounds']
        if any(not contains_polygon([[x0,y0],[x1,y0],[x1,y1],[x0,y1]],body) for body in bodies) or not contains_polygon(polygon(d['regions'][p['region_id']]),paving):raise ValueError('명시적 차량 회전 여유가 지정 지면·구역 범위 밖입니다: '+sid)
        for other_id,other in d['parcels'].items():
            if other_id!=site['parcel_id'] and root(d,other['ground_id'])==gid and overlap(paving,local(other,other['polygon']))>1e-7:raise ValueError('차량 앞치마가 선택하지 않은 필지 영역과 겹칩니다: '+sid+' / '+other_id)
        for other_id,other in d['sites'].items():
            if other_id==sid or root(d,other['ground_id'])!=gid:continue
            polygons=[other['polygon'],*clearance(other)];entry=derived(d,other)
            if entry:polygons.append(entry['paving_polygon'])
            if any(overlap(paving,local(other,poly))>1e-7 for poly in polygons):raise ValueError('차량 앞치마가 다른 보호 대지·진입과 겹칩니다: '+sid+' / '+other_id)
        for road_id,road in d['roads'].items():
            if road_id==profile(site)['road_id'] or root(d,road['ground_id'])!=gid:continue
            if any(overlap(body,local(road,poly))>1e-7 for body in bodies for poly in road_strips(road)):raise ValueError('차량 회전 여유가 다른 도로 연결을 침범합니다: '+sid+' / '+road_id)
        for fid,item in d.get('facilities',{}).items():
            if root(d,item['ground_id'])==gid and any(overlap(body,local(item,poly))>1e-7 for body in bodies for poly in areas(item)):raise ValueError('차량 회전 여유가 실제 시설·정비 공간과 겹칩니다: '+sid+' / '+fid)
        for plant_gid,settings in d.get('vegetation',{}).items():
            if root(d,plant_gid)!=gid:continue
            if 'frozen_points' not in settings:raise ValueError('차량 회전 연결 전 같은 지면의 식생 위치를 명시적으로 고정하세요. 재배치하지 않습니다: '+plant_gid)
            for kind,row in rows(settings):
                pos=local(settings,[row[:3]])[0]
                if any(polygon_distance(*pos,body)<plant_radius(kind,row[3])-1e-6 for body in bodies):raise ValueError('차량 회전 여유가 기존 식생과 충돌합니다. 자동 제거하지 않습니다: '+sid+' / '+str(row[6] if len(row)>6 else row[:3]))


