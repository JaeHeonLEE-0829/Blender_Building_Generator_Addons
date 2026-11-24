"""Portable, observational copies of one facility's explicitly retained assets."""
from copy import deepcopy
from building_creator.application.commands.facility_asset_candidates import HISTORY_KEY
from building_creator.application.commands.village_assets import merge_records
from building_creator.core.values import canonical_json, digest

FORMAT='org.buildingcreator.facility_asset_archive'
VERSION='1.0.0'


def _capture(environment, facility):
    fid=facility['facility_id']; current=facility.get('asset_copy')
    history=facility.get('extensions',{}).get(HISTORY_KEY)
    if history is not None and (not isinstance(history,dict) or set(history)!={'version','records'} or history.get('version')!='1.0.0' or not isinstance(history.get('records'),list)):
        raise ValueError('지원하지 않는 시설 자산 이력을 유지합니다: '+fid)
    records=merge_records(([current] if current else []),history['records'] if history else [])
    if not records:raise ValueError('내보낼 시설 사용자 자산이 없습니다: '+fid)
    payload={'environment_id':environment.building_id,'facility_id':fid,
             **{k:facility[k] for k in ('owner_id','frame_id','ground_id','region_id')},
             'current':deepcopy(current),'history':deepcopy(history)}
    return {'format':FORMAT,'version':VERSION,'payload':payload,'sha256':digest(payload)}


def capture(environment, facility_id):
    item=environment.data.get('facilities',{}).get(facility_id)
    if not item:raise ValueError('내보낼 기존 시설을 선택하세요: '+facility_id)
    return _capture(environment,item)


def capture_retired(environment, owner_id, facility_id):
    from building_creator.core.facility_archive import KEY,MAPPING_KEY,known,mapping_known,project
    village=environment.data.get('villages',{}).get(owner_id,{})
    archive=village.get('extensions',{}).get(KEY)
    if not known(archive) or facility_id not in archive['facilities']:
        raise ValueError('내보낼 보존 시설을 선택하세요: '+facility_id)
    item=archive['facilities'][facility_id]
    mapping=village.get('extensions',{}).get(MAPPING_KEY)
    if mapping is not None:
        if not mapping_known(mapping) or facility_id not in mapping['facilities']:
            raise ValueError('보존 시설의 명시적 가져오기 참조 매핑이 없습니다: '+facility_id)
        # Project the stored original through the already-authoritative import
        # mapping; never guess missing references or mutate the archive.
        item=project(item,mapping['facilities'][facility_id])
    if item.get('owner_id')!=owner_id:raise ValueError('보존 시설 소유자가 다릅니다: '+facility_id)
    return _capture(environment,item)


def validate(bundle):
    if not isinstance(bundle,dict) or set(bundle)!={'format','version','payload','sha256'} or bundle['format']!=FORMAT or bundle['version']!=VERSION:raise ValueError('지원하지 않는 시설 자산 보관 형식입니다.')
    p=bundle['payload']; ids=('environment_id','facility_id','owner_id','frame_id','ground_id','region_id')
    if not isinstance(p,dict) or set(p)!=set(ids)|{'current','history'} or any(not isinstance(p[k],str) or not p[k] for k in ids) or digest(p)!=bundle['sha256']:raise ValueError('시설 자산 보관 참조 또는 내용 해시가 다릅니다.')
    h=p['history']
    if h is not None and (not isinstance(h,dict) or set(h)!={'version','records'} or h.get('version')!='1.0.0' or not isinstance(h.get('records'),list)):raise ValueError('시설 자산 이력 형식이 다릅니다.')
    records=merge_records(([p['current']] if p['current'] else []),h['records'] if h else [])
    if not records:raise ValueError('시설 자산 보관 기록이 비어 있습니다.')
    canonical_json(bundle);return deepcopy(bundle)


def candidates(environment, facility_id, bundle, *, allow_other=False):
    """Return assets only; an explicit opt-in permits a different facility."""
    if type(allow_other) is not bool:raise ValueError('다른 시설에 자산 적용은 명시적으로 선택하세요.')
    p=validate(bundle)['payload'];facility=environment.data.get('facilities',{}).get(facility_id)
    if not facility:raise ValueError('복원할 기존 시설을 명시적으로 선택하세요: '+facility_id)
    expected={'environment_id':environment.building_id,'facility_id':facility_id,
              **{k:facility[k] for k in ('owner_id','frame_id','ground_id','region_id')}}
    if not allow_other and any(p[k]!=value for k,value in expected.items()):raise ValueError('보관 기록의 환경·시설·소유자·좌표계·지면·구역이 다릅니다: '+facility_id)
    return merge_records(([p['current']] if p['current'] else []),p['history']['records'] if p['history'] else [])
