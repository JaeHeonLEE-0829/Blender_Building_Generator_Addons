"""Exact, observational export of the existing fence asset bindings and history."""
from copy import deepcopy
from building_creator.core.fence_assets import KEY,known
from building_creator.core.values import digest,canonical_json
from building_creator.application.commands.village_assets import merge_records

FORMAT='org.buildingcreator.fence_asset_archive'
VERSION='1.0.0'


def _capture_fence(environment,fence):
    fence_id=fence['fence_id'];binding=fence.get('extensions',{}).get(KEY)
    if not known(binding):raise ValueError('지원되는 사용자 담장 자산 기록이 없습니다: '+fence_id)
    records=list(binding['panels'].values())
    for history in binding.get('history',{}).values():records.extend(history)
    if not records:raise ValueError('내보낼 현재 또는 이전 사용자 자산이 없습니다: '+fence_id)
    merge_records(records)
    payload={'environment_id':environment.building_id,'fence_id':fence_id,
             'parcel_id':fence['parcel_id'],'owner_id':fence['owner_id'],
             'frame_id':fence['frame_id'],'ground_id':fence['ground_id'],
             'binding':deepcopy(binding)}
    return {'format':FORMAT,'version':VERSION,'payload':payload,'sha256':digest(payload)}


def capture(environment,fence_id):
    fence=environment.data.get('fences',{}).get(fence_id)
    if not fence:raise ValueError('내보낼 기존 담장을 명시적으로 선택하세요: '+fence_id)
    return _capture_fence(environment,fence)


def capture_retired(environment,owner_id,fence_id):
    """Export exact non-realized asset records from a specified owner's archive."""
    from building_creator.core.fence_archive import KEY as ARCHIVE,known as known_archive
    village=environment.data.get('villages',{}).get(owner_id)
    archive=(village or {}).get('extensions',{}).get(ARCHIVE)
    if not known_archive(archive) or fence_id not in archive['fences']:raise ValueError('내보낼 보존 담장을 명시적으로 선택하세요: '+fence_id)
    fence=archive['fences'][fence_id]
    if fence['owner_id']!=owner_id:raise ValueError('보존 담장 소유자가 일치하지 않습니다: '+fence_id)
    return _capture_fence(environment,fence)


def validate(bundle):
    if not isinstance(bundle,dict) or set(bundle)!={'format','version','payload','sha256'} or bundle['format']!=FORMAT or bundle['version']!=VERSION:
        raise ValueError('지원하지 않는 담장 자산 보관 형식입니다. 원본을 유지합니다.')
    p=bundle['payload']
    if not isinstance(p,dict) or set(p)!={'environment_id','fence_id','parcel_id','owner_id','frame_id','ground_id','binding'} or any(not isinstance(p[k],str) or not p[k] for k in ('environment_id','fence_id','parcel_id','owner_id','frame_id','ground_id')):
        raise ValueError('담장 자산 보관 참조가 올바르지 않습니다.')
    if digest(p)!=bundle['sha256'] or not known(p['binding']):raise ValueError('담장 자산 보관 내용 또는 해시가 다릅니다.')
    records=list(p['binding']['panels'].values())
    for history in p['binding'].get('history',{}).values():records.extend(history)
    if not records:raise ValueError('담장 자산 보관 기록이 비어 있습니다.')
    merge_records(records)
    canonical_json(bundle)
    return deepcopy(bundle)


def candidates(environment,fence_id,part_id,bundle,*,allow_other=False,source_part_id=''):
    """Select source records explicitly; the existing target remains authoritative."""
    if type(allow_other) is not bool:raise ValueError('다른 담장의 자산 적용은 명시적으로 선택하세요.')
    value=validate(bundle);p=value['payload'];f=environment.data.get('fences',{}).get(fence_id)
    if not f:raise ValueError('복원할 기존 담장이 없습니다: '+fence_id)
    expected={'environment_id':environment.building_id,'fence_id':fence_id,'parcel_id':f['parcel_id'],
              'owner_id':f['owner_id'],'frame_id':f['frame_id'],'ground_id':f['ground_id']}
    if not allow_other and any(p[k]!=v for k,v in expected.items()):raise ValueError('보관 기록의 환경·담장·필지·소유자·좌표계·지면 참조가 선택 대상과 다릅니다: '+fence_id)
    from building_creator.core.fences import layout
    if part_id not in {v['part_id'] for v in layout(environment.data,f)}:raise ValueError('기존 담장 부품을 명시적으로 선택하세요: '+part_id)
    selected=source_part_id if allow_other else part_id
    if not selected:raise ValueError('보관 파일에서 원본 부품 ID를 명시적으로 선택하세요.')
    binding=p['binding'];records=list(binding.get('history',{}).get(selected,[]))
    if selected in binding['panels']:records.append(binding['panels'][selected])
    if not records:raise ValueError('선택한 원본 부품에 보관된 사용자 자산이 없습니다: '+selected)
    return merge_records(records)


def select(environment,fence_id,part_id,bundle,choice):
    records=candidates(environment,fence_id,part_id,bundle)
    matches=[v for v in records if v['asset']['asset_id']+'@'+v['asset']['version']==choice]
    if len(matches)!=1:raise ValueError('보관 파일에서 복원할 자산 ID·버전을 명시적으로 선택하세요: '+str(choice))
    return deepcopy(matches[0])
