"""Explicit vehicle paving on the existing site.access polyline.

The profile owns width only. Coordinates/grades and stable point identities
remain in site.access/access_edit; it never creates a second path authority.
"""
import math

KEY='org.buildingcreator.access_surface'
VERSION='1.0.0'
ENTRY_VERSION='1.1.0'
VERSIONS=(VERSION,ENTRY_VERSION)
ENVIRONMENT_VERSION='1.45.0'
MIN_WIDTH=3.1
MAX_WIDTH=3.7
TOP_OFFSET=.02
THICKNESS=.36


def profile(site):return site.get('extensions',{}).get(KEY)


def end_index(site):
    from building_creator.core.access import metadata,known
    value=profile(site)
    if not isinstance(value,dict) or value.get('version') not in VERSIONS:raise ValueError('미지원 차량 진입 포장 기록은 보존합니다.')
    if not known(site):raise ValueError('차량 진입 포장의 실제 경로·안정적 점 기록이 변경됐습니다.')
    ids=metadata(site)['point_ids'];target=value.get('end_point_id')
    if target not in ids:raise ValueError('차량 포장의 마지막 점 참조가 끊어졌습니다: '+str(target))
    index=ids.index(target)
    if not 2<=index<len(ids)-2 or ids[1]!=value.get('ramp_point_id'):raise ValueError('차량 포장·도로 경사 전환 점과 건물 출입 두 점의 안정적 순서를 유지하세요.')
    width=value.get('width')
    if type(width) not in (int,float) or not math.isfinite(width) or not MIN_WIDTH<=width<=MAX_WIDTH:raise ValueError('차량 진입 포장 폭은3.1–3.7m입니다. 차량을 축소하지 않습니다.')
    return index


def half_width(site,segment,*,clearance=False):
    value=profile(site)
    if value is None or segment>=end_index(site):return 1.05 if clearance else .9
    return value['width']/2+(.15 if clearance else 0)


def physical(site):
    value=profile(site)
    if value is None:return None
    result={'width':value['width'],'end_index':end_index(site)}
    if value['version']==ENTRY_VERSION:
        turn=value['entry_turn'];result['entry_turn']={k:turn[k] for k in ('version','asset_binding','radius','arrival')}
    return result


def validate_document(document):
    from building_creator.core.road_frontage import KEY as FRONTAGE,resolve
    from building_creator.core.roads import support
    from building_creator.core.road_curves import segments
    d=document.data
    for sid,site in d['sites'].items():
        value=profile(site)
        if value is None:continue
        end=end_index(site);path=site['access'];a,b=path[0],path[end];length=math.dist(a[:2],b[:2])
        transition=value.get('transition_length')
        if type(transition) not in (int,float) or not math.isfinite(transition) or transition<.1 or abs(math.dist(a[:2],path[1][:2])-transition)>1e-7:raise ValueError('차량 포장의 명시적 초기 종단 전환 길이와 실제 점이 다릅니다: '+sid)
        if length<6. or any(abs((b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0]))>1e-7*length for p in path[:end+1]):raise ValueError('차량 진입 포장은6m 이상의 기존 직선 접근 구간에서 지원합니다: '+sid)
        if site.get('access_terrain_start',0)!=0:raise ValueError('외부 연결·분할 진입판의 차량 포장을 추측해 확장하지 않습니다: '+sid)
        if value['version']==ENTRY_VERSION:
            from building_creator.core.vehicle_entry import VERSION as TURN_VERSION
            turn=value.get('entry_turn')
            if not isinstance(turn,dict) or turn.get('version')!=TURN_VERSION:raise ValueError('명시적인 차량 회전 참조를 유지하세요: '+sid)
        elif 'entry_turn' in value:raise ValueError('차량 회전 포장의 명시적 형식 전환이 필요합니다: '+sid)
        if document._local:continue
        parcel=d['parcels'].get(site.get('parcel_id'));road=d['roads'].get(value.get('road_id'))
        if parcel is None or road is None or d['regions'][parcel['region_id']]['kind']!='INDUSTRIAL':raise ValueError('기존 공단 필지·도로·대지 참조를 유지하세요: '+sid)
        front=parcel.get('extensions',{}).get(FRONTAGE)
        if front is None or front.get('road_id')!=value['road_id']:raise ValueError('차량 포장의 실제 도로 전면 참조가 변경됐습니다: '+sid)
        index=resolve(road,front)
        if road.get('segment_ids',[])[index]!=value.get('segment_id') or road.get('sidewalk',0)!=0 or road.get('surface_version',1)<3 or segments(road):raise ValueError('선택한 기존 보도 없는 직선 도로 구간의 차량 접합만 지원합니다: '+sid)
        if any(road.get(k)!=site.get(k) for k in ('ground_id','owner_id','frame_id')):raise ValueError('차량 포장·도로의 지면·소유자·프레임이 다릅니다: '+sid)
        if any(any(m['road_id']==value['road_id'] for m in j['members']) and math.dist(j['center'][:2],a[:2])<road['width']*2+value['width'] for j in d.get('road_junctions',{}).values()):raise ValueError('교차부 인근 차량 진입은 별도 접합 설계가 필요합니다: '+sid)
        ground=d['grounds'][site['ground_id']]
        if ground['kind']!='TERRAIN' or ground.get('surface_version',1)<3 or ground.get('applications'):raise ValueError('차량 진입 포장은 환경 소유 두꺼운 기초 지형에서만 지원합니다. 적용/외부 지면은 유지합니다: '+sid)
        if math.dist(a[:2],front['entry']['road_edge'])>1e-7:raise ValueError('차량 진입의 시작점이 명시한 도로 가장자리와 다릅니다: '+sid)
        distance,level=support(road,*a[:2])
        if distance>1e-7 or abs(a[2]+TOP_OFFSET-level)>1e-7:raise ValueError('차량 포장의 실제 표면 시작 높이가 기존 도로와 다릅니다: '+sid)
        gate_id=value.get('gate_id');matches=[f for f in d.get('fences',{}).values() if f.get('gate',{}).get('gate_id')==gate_id]
        if len(matches)!=1 or matches[0]['gate']['site_id']!=sid or matches[0].get('parcel_id')!=site['parcel_id']:raise ValueError('차량 진입의 명시적 기존 대문·대지 참조가 끊어졌습니다: '+str(gate_id))
        if value['version']==ENTRY_VERSION:
            from building_creator.core.vehicle_entry import derived
            derived(d,site)
    from building_creator.core.vehicle_entry import validate_document as validate_entry
    validate_entry(document)
