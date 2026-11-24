"""Non-authoritative, owner-scoped snapshots of retired copied facilities.

These values are never realized as scene objects. They preserve exact source
data until an explicit resource recovery workflow is available.
"""
from copy import deepcopy

from building_creator.core.values import canonical_json, validate_id

KEY = 'org.buildingcreator.retired_facility_assets'
VERSION = '1.0.0'
ENVIRONMENT_VERSION = '1.34.0'
MAPPING_KEY = 'org.buildingcreator.retired_facility_mapping'


def mapping_known(value):
    return (isinstance(value, dict) and set(value)=={'version','facilities'} and
            value['version']=='1.0.0' and isinstance(value['facilities'],dict) and
            all(isinstance(k,str) and isinstance(v,dict) and all(isinstance(a,str) and isinstance(b,str) for a,b in v.items())
                for k,v in value['facilities'].items()))


def references(facility):
    result={facility[k] for k in ('facility_id','owner_id','frame_id','ground_id','region_id')}
    binding=facility.get('surface_binding',{})
    result.update(binding.get(k,'') for k in ('road_id','segment_id'))
    result.update(binding.get('point_ids',[]))
    sign=facility.get('road_sign',{})
    result.update(sign.get(k,'') for k in ('junction_id','crossing_id','exit_road_id'))
    return {value for value in result if isinstance(value,str) and value}


def project(facility, mapping):
    """Map only documented instance references, retaining opaque data exactly."""
    from building_creator.core.facilities import fields
    from building_creator.assets.living import BINDING_FIELDS
    from building_creator.core.facility_surface import FIELDS as SURFACE_FIELDS
    from building_creator.assets.road_signs import FIELDS as SIGN_FIELDS
    from building_creator.application.commands.facility_asset_candidates import HISTORY_KEY
    if (set(facility)-fields(facility) or set(facility.get('extensions',{}))-{HISTORY_KEY} or
        set(facility.get('asset_binding',{}))-BINDING_FIELDS or
        set(facility.get('surface_binding',{}))-SURFACE_FIELDS or
        set(facility.get('road_sign',{}))-SIGN_FIELDS or facility.get('road_sign',{}).get('extensions')):
        raise ValueError('보존 시설의 미지 데이터에 포함된 참조는 자동 변경하지 않습니다: '+facility['facility_id'])
    v=deepcopy(facility)
    for key in ('facility_id','owner_id','frame_id','ground_id','region_id'):
        v[key]=mapping.get(v[key],v[key])
    if 'surface_binding' in v:
        binding=v['surface_binding']
        for key in ('road_id','segment_id'):
            binding[key]=mapping.get(binding[key],binding[key])
        binding['point_ids']=[mapping.get(key,key) for key in binding['point_ids']]
    if 'road_sign' in v:
        for key in ('junction_id','crossing_id','exit_road_id'):
            value=v['road_sign'][key];v['road_sign'][key]=mapping.get(value,value)
    return v


def known(value):
    if not isinstance(value, dict) or set(value) != {'version', 'facilities'}:
        return False
    if value['version'] != VERSION or not isinstance(value['facilities'], dict):
        return False
    try:
        for fid, facility in value['facilities'].items():
            validate_id(fid, 'fac')
            if not isinstance(facility, dict) or facility.get('facility_id') != fid or not facility.get('asset_copy'):
                return False
            # Archived records are still user resources: reject corrupt copies
            # and conflicting immutable identities before any restoration.
            from building_creator.application.commands.village_assets import validate, merge_records
            from building_creator.application.commands.facility_asset_candidates import HISTORY_KEY
            validate(facility['asset_copy'])
            history = facility.get('extensions', {}).get(HISTORY_KEY)
            if history is not None:
                if (not isinstance(history, dict) or set(history) != {'version', 'records'} or
                    history.get('version') != '1.0.0' or not isinstance(history.get('records'), list)):
                    return False
                merge_records(history['records'], [facility['asset_copy']])
            canonical_json(facility)
    except (ValueError, TypeError, KeyError, AttributeError):
        return False
    return True


def retain(village, facility):
    """Record an exact snapshot, rejecting opaque formats and ID collisions."""
    extensions = village.setdefault('extensions', {})
    archive = extensions.get(KEY)
    if archive is None:
        archive = {'version': VERSION, 'facilities': {}}
    if not known(archive):
        raise ValueError('지원하지 않는 시설 보존 기록을 덮어쓰지 않습니다: '+facility['facility_id'])
    fid = facility['facility_id']
    if fid in archive['facilities']:
        raise ValueError('같은 시설 ID의 보존 기록이 이미 있습니다: '+fid)
    candidate = deepcopy(archive)
    candidate['facilities'][fid] = deepcopy(facility)
    if not known(candidate):
        raise ValueError('시설의 복사 자산 보존 기록이 유효하지 않습니다: '+fid)
    extensions[KEY] = candidate
    return fid
