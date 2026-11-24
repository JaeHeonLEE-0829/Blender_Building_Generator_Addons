"""Scene-owned non-realized retention of a deleted village's exact metadata."""
from copy import deepcopy
from building_creator.core.values import digest

KEY='org.buildingcreator.retired_village_metadata'
VERSION='1.0.0'


def known(value):
    if not isinstance(value,dict) or set(value)!={'version','villages'} or value.get('version')!=VERSION or not isinstance(value.get('villages'),dict):return False
    try:
        for vid,versions in value['villages'].items():
            if not isinstance(vid,str) or not vid or not isinstance(versions,dict) or not versions:return False
            if any(not isinstance(v,dict) or digest(v)!=key for key,v in versions.items()):return False
    except (TypeError,ValueError):return False
    return True


def retain(document,vid):
    village=document['villages'][vid];container=document.setdefault('extensions',{});history=container.get(KEY,{'version':VERSION,'villages':{}})
    if not known(history):raise ValueError('기존 마을 보존 기록을 변경하지 않습니다: '+vid)
    history=deepcopy(history);history['villages'].setdefault(vid,{})[digest(village)]=deepcopy(village);container[KEY]=history


def archive_fields(village):
    from building_creator.core.facility_archive import KEY as FACILITY,MAPPING_KEY
    from building_creator.core.fence_archive import KEY as FENCE
    ext=village.get('extensions',{})
    return {k:deepcopy(ext[k]) for k in (FACILITY,MAPPING_KEY,FENCE) if k in ext}
