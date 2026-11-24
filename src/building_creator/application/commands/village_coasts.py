"""Typed coast ownership and independent bundle remapping; opaque data stays put."""
from copy import deepcopy
from building_creator.core.coasts import known
from building_creator.core.values import new_id

SCOPE=('owner_id','frame_id','ground_id','region_id')


def selected(data,vid=None,*,changing=False):
    records={key:v for key,v in data.get('coasts',{}).items() if vid is None or v.get('owner_id')==vid}
    for cid,v in records.items():
        if not known(v):raise ValueError('미지원 해안의 소유권을 추측하지 않습니다: '+cid)
        ground=data['grounds'].get(v.get('ground_id'));region=data['regions'].get(v.get('region_id'))
        if not ground or not region or any(v[k]!=region[k] for k in SCOPE if k!='region_id') or any(v[k]!=ground[k] for k in ('owner_id','frame_id')):
            raise ValueError('해안의 명시적 지면·구역·소유자·프레임 참조가 다릅니다: '+cid)
        if v.get('attachments'):raise ValueError('해안 부착물의 명시적 자원 매핑이 필요합니다: '+cid)
        if changing:
            from building_creator.application.commands.parcel_movement import protected
            protected([(cid,v),(v['ground_id'],ground),(v['region_id'],region),(v['frame_id'],data['frames'][v['frame_id']])])
    return records


def allocate(data,mapping):
    for cid,v in selected(data).items():
        mapping[cid]=new_id('coast')
        for pid in v['point_ids']:mapping[pid]=new_id('cpt')


def remap(records,mapping):
    from building_creator.application.commands.coasts import FIELDS
    from building_creator.application.commands.road_connections import mentions
    declared={'coast_version',*SCOPE,'point_ids','shoreline','land_side',*FIELDS}
    result={}
    for cid,record in records.items():
        value=deepcopy(record)
        if not known(value):raise ValueError('미지원 해안 기록을 변경하지 않습니다: '+cid)
        for field in set(value)-declared:
            if mentions(value[field],set(mapping)):
                raise ValueError('해안 미지 데이터의 기존 ID 참조는 명시적 매핑 없이 복제하지 않습니다: '+cid+' / '+field)
        for field in SCOPE:value[field]=mapping[value[field]]
        value['point_ids']=[mapping[pid] for pid in value['point_ids']]
        result[mapping[cid]]=value
    return result


def mixed_version(data):
    """Explicit new writer only; never rewrite a legacy document on read."""
    if data.get('coasts') and (data['version']!='1.39.0' or any(r['kind']!='SEA' for r in data['regions'].values())):
        from building_creator.core.environment import MIXED_LANDSCAPE_VERSION, latest_version
        data['version']=latest_version(data['version'], MIXED_LANDSCAPE_VERSION)
