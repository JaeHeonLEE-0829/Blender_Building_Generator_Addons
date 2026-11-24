"""Lane layout belongs to the existing road. Width stays the road's authority."""
from copy import deepcopy

KEY='org.buildingcreator.road_lanes'
VERSION='1.0.0'
ENVIRONMENT_VERSION='1.22.0'


def layout(road):return road.get('extensions',{}).get(KEY)


def known(value):return isinstance(value,dict) and value.get('version')==VERSION


def validate(road):
    value=layout(road)
    if KEY not in road.get('extensions',{}):return
    if not known(value):raise ValueError('지원하지 않는 차로 형식입니다. 원본을 유지합니다.')
    count,forward,side=value.get('count'),value.get('forward'),value.get('forward_side')
    if type(count) is not int or not 1<=count<=8:raise ValueError('차로 수는 1–8개를 명시하세요.')
    if type(forward) is not int or not 0<=forward<=count or side not in ('RIGHT','LEFT'):raise ValueError('정방향 차로 수(0–전체)와 진행 방향 기준 좌/우를 명시하세요.')
    if not 1.8<=road['width']/count<=5:raise ValueError('차로당 폭은 1.8–5m입니다. 전체 도로 폭과 차로 수를 명시적으로 조절하세요. 자동 확장하지 않습니다.')


def edit(road,count,forward,side):
    old=layout(road)
    if KEY in road.get('extensions',{}) and not known(old):raise ValueError('새 버전 차로 데이터를 덮어쓰지 않습니다.')
    if old and any(old.get(k) for k in ('locked','detached','user_modified','overrides')):raise ValueError('잠금·분리·직접 수정 차로를 먼저 보존하세요.')
    result=deepcopy(old or {});result.update(version=VERSION,count=count,forward=forward,forward_side=side)
    road.setdefault('extensions',{})[KEY]=result;validate(road)
    return result


def markings(road):
    """Offset/role pairs; same-direction dividers white, opposing divider yellow."""
    value=layout(road)
    if KEY not in road.get('extensions',{}):return [(0.,'marking')]  # Exact previous road appearance.
    validate(road);count=value['count'];forward=value['forward'];step=road['width']/count
    opposing=(forward if value['forward_side']=='RIGHT' else count-forward) if 0<forward<count else None
    return [(-road['width']/2+step*i,'marking' if i==opposing else 'crosswalk_white') for i in range(1,count)]


def validate_document(document):
    for rid,road in document.data['roads'].items():
        if KEY not in road.get('extensions',{}):continue
        if document.data['version'] not in (ENVIRONMENT_VERSION,'1.23.0','1.24.0','1.25.0','1.26.0','1.27.0','1.28.0','1.29.0','1.30.0','1.31.0','1.32.0','1.33.0','1.34.0','1.35.0','1.36.0','1.37.0','1.38.0','1.40.0','1.41.0','1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0') and not document._local:raise ValueError('차로에는 명시적인 Environment1.22가 필요합니다: '+rid)
        validate(road)
