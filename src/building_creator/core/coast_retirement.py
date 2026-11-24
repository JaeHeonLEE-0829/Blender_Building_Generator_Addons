"""Checksummed non-realized history; live Environment data remains authority."""
from copy import deepcopy
from building_creator.core.values import digest

KEY='org.buildingcreator.retired_coast_villages'
VERSION='1.0.0'
MODES=('RETAIN_SURFACE','REMOVE_TERRAIN')
FIELDS={'mode','village_id','village','frame_id','frame','grounds','regions','coasts'}


def known(value):
    if not isinstance(value,dict) or set(value)!={'version','records'} or value.get('version')!=VERSION or not isinstance(value['records'],dict):return False
    try:return all(isinstance(v,dict) and set(v)==FIELDS and v.get('mode') in MODES and digest(v)==key for key,v in value['records'].items())
    except (TypeError,ValueError):return False


def snapshot(data,vid,mode):
    if mode not in MODES or vid not in data.get('villages',{}):raise ValueError('해안 마을의 명시적 보존/제거 대상을 선택하세요: '+vid)
    coasts={k:deepcopy(v) for k,v in data.get('coasts',{}).items() if v.get('owner_id')==vid}
    if not coasts:raise ValueError('보관할 기존 해안이 없습니다: '+vid)
    village=data['villages'][vid];fid=village['frame_id']
    return {'mode':mode,'village_id':vid,'village':deepcopy(village),'frame_id':fid,'frame':deepcopy(data['frames'][fid]),'coasts':coasts,
            'grounds':{v['ground_id']:deepcopy(data['grounds'][v['ground_id']]) for v in coasts.values()},
            'regions':{v['region_id']:deepcopy(data['regions'][v['region_id']]) for v in coasts.values()}}


def retain(data,vid,*,remove_terrain):
    village=data['villages'][vid]
    different=[k for k in ('seed','expression','resource_version') if k in village and village[k]!=data.get(k,1)]
    if not remove_terrain and different:raise ValueError('장면과 다른 해안 마을의 생성 설정을 보존할 장면 소유 투영이 필요합니다. 전용 지형 동시 제거 또는 원본 마을 보존을 선택하세요: '+vid+' / '+', '.join(different))
    record=snapshot(data,vid,'REMOVE_TERRAIN' if remove_terrain else 'RETAIN_SURFACE');ext=data.setdefault('extensions',{});history=deepcopy(ext.get(KEY,{'version':VERSION,'records':{}}))
    if not known(history):raise ValueError('기존 해안 보존 기록의 새 버전·변경 데이터를 덮어쓰지 않습니다: '+vid)
    history['records'][digest(record)]=record;ext[KEY]=history
    return record


def authorized(previous,desired,vid,mode):
    if vid not in previous.get('villages',{}) or vid in desired.get('villages',{}):return False
    history=desired.get('extensions',{}).get(KEY)
    if not known(history):return False
    prior=previous.get('extensions',{}).get(KEY,{'version':VERSION,'records':{}})
    if not known(prior) or any(history['records'].get(k)!=v for k,v in prior['records'].items()):return False
    record=snapshot(previous,vid,mode)
    if history['records'].get(digest(record))!=record:return False
    if any(previous.get(k,1)!=desired.get(k,1) for k in ('seed','expression','resource_version')):return False
    if mode=='RETAIN_SURFACE' and any(k in record['village'] and record['village'][k]!=desired.get(k,1) for k in ('seed','expression','resource_version')):return False
    for category in ('coasts','grounds','regions'):
        for key,before in record[category].items():
            after=desired.get(category,{}).get(key)
            if mode=='REMOVE_TERRAIN':
                if after is not None:return False
            elif after!={**before,'owner_id':desired['environment_id']}:return False
    frame=desired.get('frames',{}).get(record['frame_id'])
    return frame is None if mode=='REMOVE_TERRAIN' else frame=={**record['frame'],'owner_id':desired['environment_id']}
