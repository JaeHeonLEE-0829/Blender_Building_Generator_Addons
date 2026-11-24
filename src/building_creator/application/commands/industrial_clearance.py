"""Explicit operational-use edit on one existing yard, never a second area."""
from copy import deepcopy
from building_creator.core.industrial_clearance import KEY,VERSION,ENVIRONMENT_VERSION,references,validate_yard
from building_creator.assets.industrial_vehicle import resolve,KIND
from building_creator.application.commands.parcel_movement import protected

FIELDS={'version','vehicle_kind','asset_binding','site_id','gate_id','turn_center','turn_radius','loading_center','loading_length','loading_width','loading_yaw','extensions'}


def configure(data,parcel,yard,settings,*,remove=False):
    old=yard.get('extensions',{}).get(KEY)
    if old is not None and (not isinstance(old,dict) or old.get('version')!=VERSION):raise ValueError('미지원 운용 공간 기록을 변경하지 않습니다: '+yard['yard_id'])
    if old is not None:protected([(yard['yard_id']+' / 운용 기록',old)])
    if remove:
        if old is None:raise ValueError('선택 마당에 제거할 운용 공간이 없습니다: '+yard['yard_id'])
        if set(old)-FIELDS or old.get('extensions'):raise ValueError('운용 공간의 미지 데이터·부착물을 먼저 보존하세요: '+yard['yard_id'])
        yard['extensions'].pop(KEY);return
    required=FIELDS-{'version','vehicle_kind','asset_binding','extensions'}
    if not isinstance(settings,dict) or set(settings)!=required:raise ValueError('서비스 대지·대문과 회차/하역 위치·치수를 명시적으로 선택하세요.')
    asset=resolve(KIND,(old or {}).get('asset_binding'));value={**deepcopy(old or {}),**deepcopy(settings),'version':VERSION,'vehicle_kind':KIND}
    value['asset_binding']={**deepcopy(value.get('asset_binding',{})),**asset['binding']};value.setdefault('extensions',{})
    site_id,site,fence_id,fence,part=references(data,parcel,value)
    from building_creator.core.access_surface import profile
    protected([(site_id,site),(fence_id,fence),(value['gate_id'],fence['gate']),*list(fence['edges'].items())],allow_authored_access=profile(site) is not None)
    validate_yard(yard,value);yard.setdefault('extensions',{})[KEY]=value
