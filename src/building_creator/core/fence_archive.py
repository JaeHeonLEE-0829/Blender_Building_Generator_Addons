"""Exact owner-scoped fence snapshots, pending transactional retirement.

An archive is non-realized historical data, not an alternative fence authority.
"""
from copy import deepcopy
from building_creator.core.values import canonical_json,validate_id
from building_creator.core.fence_assets import KEY as ASSET_KEY,known as known_assets

KEY='org.buildingcreator.retired_fence_assets'
VERSION='1.0.0'
ENVIRONMENT_VERSION='1.36.0'


def known(value):
    if not isinstance(value,dict) or set(value)!={'version','fences'} or value.get('version')!=VERSION or not isinstance(value.get('fences'),dict):return False
    try:
        for fid,fence in value['fences'].items():
            validate_id(fid,'fenc')
            if not isinstance(fence,dict) or fence.get('fence_id')!=fid or not known_assets(fence.get('extensions',{}).get(ASSET_KEY)):return False
            if not all(isinstance(fence.get(k),str) and fence[k] for k in ('parcel_id','owner_id','frame_id','ground_id','region_id')):return False
            binding=fence['extensions'][ASSET_KEY]
            from building_creator.application.commands.village_assets import validate,merge_records
            for record in binding['panels'].values():validate(record)
            for part_id,history in binding.get('history',{}).items():
                merge_records(history,[binding['panels'][part_id]] if part_id in binding['panels'] else [])
            canonical_json(fence)
    except (ValueError,TypeError,KeyError,AttributeError):return False
    return True


def retain(village,owner,fence):
    """Copy exact snapshot atomically, rejecting unrecognized archives and IDs."""
    if not owner or fence.get('owner_id')!=owner:raise ValueError('담장과 보존 마을 소유자가 다릅니다: '+str(fence.get('fence_id','')))
    extensions=village.get('extensions',{});archive=extensions.get(KEY,{'version':VERSION,'fences':{}})
    if not known(archive):raise ValueError('지원하지 않는 담장 보존 기록을 덮어쓰지 않습니다.')
    fid=fence.get('fence_id','')
    if fid in archive['fences']:raise ValueError('같은 담장 ID의 보존 기록이 이미 있습니다: '+fid)
    result=deepcopy(archive);result['fences'][fid]=deepcopy(fence)
    if not known(result):raise ValueError('담장 또는 복사 자산의 보존 기록이 올바르지 않습니다: '+fid)
    village.setdefault('extensions',{})[KEY]=result
    return fid
