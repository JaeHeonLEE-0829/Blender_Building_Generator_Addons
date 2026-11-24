"""Explicit segment frontage candidates. Pure values; no scene mutation or IDs."""
import math
from building_creator.core.regions import polygon,meet
from building_creator.core.environment import segment_distance

KEY='org.buildingcreator.road_frontage'
VERSION='1.0.0'
BOUND_VERSION='1.1.0'
CURVED_VERSION='1.2.0'
SUPPORTED=(VERSION,BOUND_VERSION,CURVED_VERSION)

def resolve(road,front):
    if not isinstance(front,dict) or front.get('version') not in SUPPORTED:raise ValueError('지원하지 않는 도로 전면 기록입니다. 자동 추측하지 않습니다.')
    if road is None:raise ValueError('도로 전면 참조가 끊어졌습니다.')
    if front['version']==VERSION:
        if any(road.get(k,0)!=v for k,v in front['road_snapshot'].items()):raise ValueError('도로가 필지 전면 기록 이후 변경됐습니다. 연결을 추측하지 않습니다.')
        index=front['segment']-1
    else:
        binding=front['binding'];ids=road.get('segment_ids',[])
        if binding['segment_id'] not in ids:raise ValueError('필지 전면의 안정적 도로 구간 참조가 끊어졌습니다.')
        index=ids.index(binding['segment_id'])
        if road.get('point_ids',[])[index:index+2]!=binding['point_ids'] or road['points'][index:index+2]!=binding['points'] or abs(road['width']/2+road.get('sidewalk',0)-binding['edge'])>1e-7:raise ValueError('참조 도로 구간의 경계·종단 높이·접속 폭이 변경됐습니다.')
    if not 0<=index<len(road['points'])-1:raise ValueError('도로 전면 구간이 범위 밖입니다.')
    from building_creator.core.road_curves import curved
    ids=road.get('segment_ids',[])
    has_curve=bool(ids and curved(road,ids[index]))
    if front['version']==CURVED_VERSION:
        from building_creator.core.road_curves import controls
        if not has_curve or front['binding'].get('handles')!=list(controls(road,ids[index])):
            raise ValueError('필지가 참조하는 곡선 핸들이 변경됐습니다. 필지를 자동 재생성하지 않습니다: '+ids[index])
        from building_creator.core.curve_frontage import segment_profile
        _,miters,_=segment_profile(road,index)
        if front['binding'].get('boundary_miters')!=[list(miters[0]),list(miters[-1])]:
            raise ValueError('곡선 전면의 인접 도로 접선이 변경됐습니다. 기존 필지와 진입점을 추측해 바꾸지 않습니다: '+ids[index])
    elif has_curve:raise ValueError('필지 전면은 명시한 직선 구간을 유지해야 합니다. 곡선을 추측해 재연결하지 않습니다: '+ids[index])
    return index

def bind(front,road,index):
    from copy import deepcopy
    from building_creator.core.road_curves import curved,controls
    result=deepcopy(front);result['version']=CURVED_VERSION if curved(road,road['segment_ids'][index]) else BOUND_VERSION
    previous=result.get('binding',{})
    binding={'segment_id':road['segment_ids'][index],'point_ids':road['point_ids'][index:index+2],'points':deepcopy(road['points'][index:index+2]),'edge':road['width']/2+road.get('sidewalk',0)}
    if result['version']==CURVED_VERSION:
        from building_creator.core.curve_frontage import segment_profile
        _,miters,_=segment_profile(road,index)
        binding['handles']=list(controls(road,road['segment_ids'][index]))
        binding['boundary_miters']=[list(miters[0]),list(miters[-1])]
    known={'segment_id','point_ids','points','edge','handles','boundary_miters'}
    unknown={k:deepcopy(v) for k,v in previous.items() if k not in known}
    if unknown and any(previous.get(k)!=binding.get(k) for k in known):
        raise ValueError('알 수 없는 도로 전면 연결 데이터가 있어 변경된 연결로 안전하게 옮길 수 없습니다.')
    result['binding']={**unknown,**binding}
    return result

def candidates(road,first,last,side,offset,count,width,depth,setback,gap,entry_angle):
    if type(first) is not int or type(last) is not int or not 1<=first<=last<len(road['points']):raise ValueError('기존 도로의 시작·끝 선분 번호를 명시하세요 (1부터).')
    if side not in ('LEFT','RIGHT'):raise ValueError('도로 진행 방향의 좌·우 전면을 명시하세요.')
    if type(count) is not int or not 1<=count<=32 or (last-first+1)*count>128:raise ValueError('선분당 1–32개, 전체 128개 이하의 신규 후보를 지정하세요.')
    values=(offset,width,depth,setback,gap,entry_angle)
    if any(type(v) not in (int,float) or not math.isfinite(v) for v in values) or min(offset,setback,gap)<0 or min(width,depth)<.01 or abs(entry_angle)>80:raise ValueError('유한한 치수·이격과 도로 쪽 진입 각도(-80–80도)를 지정하세요.')
    result=[]
    for segment in range(first-1,last):
        from building_creator.core.road_curves import curved
        ids=road.get('segment_ids',[])
        if ids and curved(road,ids[segment]):
            from building_creator.core.curve_frontage import candidates as curve_candidates
            result.extend(curve_candidates(road,segment,side,offset,count,width,depth,setback,gap,entry_angle));continue
        a,b=road['points'][segment:segment+2];length=math.dist(a[:2],b[:2])
        if length<.01:raise ValueError('퇴화한 도로 선분입니다.')
        u=[(b[i]-a[i])/length for i in (0,1)];sign=1 if side=='LEFT' else -1;n=[-u[1]*sign,u[0]*sign]
        edge=road['width']/2+road.get('sidewalk',0);near=edge+setback
        for slot in range(count):
            start=offset+slot*(width+gap);end=start+width
            poly=[[a[i]+u[i]*t+n[i]*d for i in (0,1)] for t,d in ((start,near),(end,near),(end,near+depth),(start,near+depth))]
            front=[a[i]+u[i]*(start+width/2)+n[i]*near for i in (0,1)]
            angle=math.radians(entry_angle);direction=[-n[0]*math.cos(angle)+n[1]*math.sin(angle),-n[1]*math.cos(angle)-n[0]*math.sin(angle)]
            target=[front[i]+direction[i]*setback/math.cos(angle) for i in (0,1)]
            along=sum((target[i]-a[i])*u[i] for i in (0,1));reasons=[]
            if end>length+1e-7:reasons.append('전면 범위가 선택 선분 끝을 넘습니다. 폭·개수·시작 이격을 조정하세요.')
            if not -1e-7<=along<=length+1e-7:reasons.append('진입 방향의 도로 접속점이 선택 선분 밖입니다.')
            result.append({'segment':segment+1,'slot':slot+1,'polygon':poly,'span':[start,end],'entry':{'front':front,'road_edge':target,'direction':direction},'reasons':reasons})
    return result

def boundary_distance(a,b):
    distance=float('inf')
    for x,y in zip(a,a[1:]+a[:1]):
        for v,w in zip(b,b[1:]+b[:1]):
            if meet(x,y,v,w):return 0.
            distance=min(distance,segment_distance(*x,v,w)[0],segment_distance(*y,v,w)[0],segment_distance(*v,x,y)[0],segment_distance(*w,x,y)[0])
    return distance

def validate_reference(d,parcel):
    """Historical provenance never drives regeneration after a road edit."""
    value=parcel.get('extensions',{}).get(KEY)
    if not isinstance(value,dict) or value.get('version') not in SUPPORTED:return
    road=d['roads'].get(value.get('road_id'))
    if road is None:raise ValueError('필지의 도로 전면 참조가 끊어졌습니다. 필지를 자동 재생성하지 않습니다.')
    if any(road.get(k)!=parcel.get(k) for k in ('ground_id','owner_id','frame_id')):raise ValueError('필지와 도로 전면의 지면·소유자·프레임 참조가 다릅니다.')
    target=value.get('entry_target')
    if target and target.get('version')=='1.0.0':
        site=d['sites'].get(target.get('site_id'))
        if not site or site.get('parcel_id') not in (key for key,p in d['parcels'].items() if p is parcel):raise ValueError('명시적 진입 재연결 대상 site·필지 참조가 끊어졌습니다.')
        if target.get('gate_id') and not any(f.get('parcel_id')==site['parcel_id'] and f.get('gate',{}).get('gate_id')==target['gate_id'] and f['gate']['site_id']==target['site_id'] for f in d.get('fences',{}).values()):raise ValueError('명시적 진입 대상 대문 참조가 끊어졌습니다.')
