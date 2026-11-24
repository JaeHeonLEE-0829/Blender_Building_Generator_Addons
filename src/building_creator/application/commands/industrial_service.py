"""Configure one explicit service connection in the existing yard record."""
from copy import deepcopy
from building_creator.core.industrial_service import KEY,VERSIONS,settings_fields,fields,record,source_token,bound,records
from building_creator.core.industrial_clearance import KEY as USE,references
from building_creator.application.commands.parcel_movement import protected
from building_creator.core.values import digest


def configure(data,parcel,yard,settings,surface=(),*,remove=False):
    use=yard.get('extensions',{}).get(USE)
    if use is None:raise ValueError('기존 하역·회차 예약과 서비스 대지/대문을 먼저 명시적으로 확정하세요: '+yard['yard_id'])
    protected([(yard['yard_id']+' / 운용 기록',use)])
    sid,site,fid,fence,part=references(data,parcel,use);pid=site['parcel_id']
    protected([(sid,site),(fid,fence),(use['gate_id'],fence['gate']),*fence['edges'].items()],allow_authored_access=True)
    from building_creator.core.access_surface import profile
    profile_value=profile(site)
    if profile_value is None:raise ValueError('기존 차량 진입 포장을 먼저 확정하세요: '+sid)
    if site.get('attachments') or profile_value.get('attachments') or use.get('attachments'):raise ValueError('기존 진입·운용 부착물의 명시적 대응이 필요합니다: '+sid+' / '+yard['yard_id'])
    protected([(site['frame_id'],data['frames'][site['frame_id']]),(profile_value['road_id'],data['roads'][profile_value['road_id']]),(sid+' / 차량 포장',profile_value),(sid+' / 진입 회전',profile_value.get('entry_turn',{}))])
    old=record(use)
    if old is not None:
        if not isinstance(old,dict) or old.get('version') not in VERSIONS:raise ValueError('미지원 서비스 연결 기록을 보존합니다: '+yard['yard_id'])
        protected([(yard['yard_id']+' / 서비스 연결',old)])
        if old.get('attachments'):raise ValueError('서비스 연결 부착물의 명시적인 대응을 먼저 보존하세요: '+yard['yard_id'])
    if remove:
        if old is None:raise ValueError('명시적으로 해제할 서비스 연결이 없습니다: '+yard['yard_id'])
        if set(old)-fields(old):raise ValueError('해제할 서비스 연결의 미지 데이터·부착물을 버리지 않습니다: '+yard['yard_id'])
        use['extensions'].pop(KEY);refresh(data,pid);return
    if not isinstance(settings,dict) or settings.get('version') not in VERSIONS or set(settings)!=set(settings_fields(settings)):raise ValueError('진입·하역 연결의 회전 방향·반경·전진/후진·포장 여유를 각각 명시하세요.')
    if old and old['version']=='1.1.0' and settings['version']=='1.0.0':raise ValueError('기존 하역 전진/후진 기록을 구형 입력으로 덮어쓰지 않습니다: '+yard['yard_id'])
    if old and old['version']=='1.0.0' and settings['version']=='1.1.0' and 'loading_motion' in old:raise ValueError('기존 미지 loading_motion 값을 알려진 필드로 채택하거나 덮어쓰지 않습니다: '+yard['yard_id'])
    others=[y['yard_id'] for other_pid,y,u,v in records(data,sid) if y['yard_id']!=yard['yard_id']]
    if others:raise ValueError('같은 대지의 다른 마당 연결을 덮어쓰지 않습니다: '+sid+' / '+str(others))
    value={**deepcopy(old or {}),**deepcopy(settings),'surface':deepcopy(list(surface))}
    value['surface_hash']=digest(value['surface']);value['source_token']=source_token(data,pid,yard,use)
    if old==value:raise ValueError('서비스 연결 변경이 없습니다. 중복 재실행하지 않습니다: '+yard['yard_id'])
    bound(data,pid,yard,use,value);use.setdefault('extensions',{})[KEY]=value
    # The new site paving is now a known physical dependency of these existing
    # attachments. Refresh only the explicitly selected parcel, not neighbours.
    refresh(data,pid)


def refresh(data,pid):
    from building_creator.core.fences import support_token
    from building_creator.core.yards import token,patches
    for other_id,other in data.get('fences',{}).items():
        current=support_token(data,other)
        if current!=other['support_token']:
            if other.get('parcel_id')!=pid or other.get('shared'):raise ValueError('선택하지 않은/공유 담장의 지지 의존성이 달라집니다: '+other_id)
            protected([(other_id,other)]);other['support_token']=current
    for other_pid,p in data['parcels'].items():
        for other_yard in patches(p.get('yard')):
            current=token(data,other_pid)
            if current!=other_yard['support_token']:
                if other_pid!=pid:raise ValueError('선택하지 않은 마당의 의존성이 달라집니다: '+other_yard['yard_id'])
                protected([(other_yard['yard_id'],other_yard)]);other_yard['support_token']=current
