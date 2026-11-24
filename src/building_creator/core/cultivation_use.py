"""Non-realized original cultivation settings, never a second parcel authority."""
from copy import deepcopy
from building_creator.core.values import digest

KEY='org.buildingcreator.cultivation_history'
VERSION='1.0.0'


def history(parcel):return parcel.get('extensions',{}).get(KEY,{'version':VERSION,'records':{}})


def known(value):
    if not isinstance(value,dict) or set(value)!={'version','records'} or value.get('version')!=VERSION or not isinstance(value['records'],dict):return False
    try:return all(isinstance(v,dict) and digest(v)==k for k,v in value['records'].items())
    except (ValueError,TypeError):return False


def archive(parcel):
    from building_creator.core.cultivation import KEY as LIVE,record,known as supported
    value=record(parcel);stored=deepcopy(history(parcel))
    if not supported(value) or not known(stored):raise ValueError('지원하지 않는 기존 경작·보관 설정은 덮어쓰지 않습니다.')
    stored['records'][digest(value)]=deepcopy(value)
    parcel.setdefault('extensions',{})[KEY]=stored;del parcel['extensions'][LIVE]


def selected(parcel,key):
    from building_creator.core.cultivation import known as supported
    stored=history(parcel)
    if not known(stored) or key not in stored['records'] or not supported(stored['records'][key]):raise ValueError('복원할 검증된 기존 경작 설정을 명시적으로 선택하세요: '+str(key))
    return deepcopy(stored['records'][key])


def authorized_retirement(before,after):
    from building_creator.core.cultivation import KEY as LIVE,record
    if after is None or record(after) is not None:return False
    expected=deepcopy(before)
    try:archive(expected)
    except ValueError:return False
    return expected==after


def check_protected(document,pid):
    """Known footprint/port clearances remain their existing owners' authority."""
    from building_creator.core.frames import point
    from building_creator.core.regions import overlap
    from building_creator.core.parcels import root
    d=document.data;p=d['parcels'][pid];poly=[point(d['frames'][p['frame_id']],xy) for xy in p['polygon']];gid=root(d,p['ground_id'])
    from building_creator.core.facilities import known as facility_known,world_areas
    for fid,v in d.get('facilities',{}).items():
        if facility_known(v) and root(d,v['ground_id'])==gid and any(overlap(poly,q)>1e-7 for q in world_areas(d,v)):raise ValueError('새 경작이 시설·통과 여유와 충돌합니다: '+pid+' / '+fid)
    from building_creator.core.fences import layout
    for fid,v in d.get('fences',{}).items():
        if root(d,v['ground_id'])!=gid:continue
        frame=d['frames'][v['frame_id']]
        if any(overlap(poly,[point(frame,q) for q in part['footprint']])>1e-7 for part in layout(d,v)):raise ValueError('새 경작이 기존 담장·대문과 충돌합니다: '+pid+' / '+fid)
    from building_creator.generators.environment import strip_mesh
    for sid,v in d['sites'].items():
        if root(d,v['ground_id'])!=gid or not v.get('access'):continue
        mesh=strip_mesh(v['access'],-.9,.9,.02,'sidewalk');frame=d['frames'][v['frame_id']]
        if any(overlap(poly,[point(frame,mesh['vertices'][i]) for i in face])>1e-7 for face in mesh['faces']):raise ValueError('새 경작이 기존 건물 진입로와 충돌합니다: '+pid+' / '+sid)
