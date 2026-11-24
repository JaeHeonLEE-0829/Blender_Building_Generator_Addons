"""Adopt one existing landscape frame without rebasing any authored geometry."""
from copy import deepcopy
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.city import CityDocument
from building_creator.core.values import new_id


def group(environment,city,name,pivot,categories):
    from building_creator.application.commands.village import upgrade
    from building_creator.application.commands.parcel_movement import protected
    from building_creator.application.commands.village_coasts import selected as coasts
    coasts(environment.data,changing=True)
    env,town=upgrade(environment,city);d=env.to_dict();c=town.to_dict()
    if len(d['frames'])!=1 or d.get('connections'):raise ValueError('개발 환경 묶기는 명시된 기존 프레임 하나만 지원합니다. 복수 프레임·장면 연결을 추측해서 합치지 않습니다.')
    fid,frame=next(iter(d['frames'].items()));owner=environment.building_id
    if frame['owner_id']!=owner:raise ValueError('기존 좌표계의 장면 소유자가 다릅니다: '+fid)
    protected([(fid,frame)])
    if pivot is not None and list(pivot)!=frame['origin']:raise ValueError('개발 환경은 기존 프레임을 그대로 묶습니다. 다른 피벗으로 좌표·보호 높이를 자동 변환하지 않습니다: '+fid)
    for category in (*categories,'fences','road_junctions','bridges','coasts'):
        for key,item in d.get(category,{}).items():
            if item.get('owner_id')!=owner or item.get('frame_id')!=fid:raise ValueError('함께 묶을 소유자·프레임이 다릅니다: '+category+' / '+key)
            from building_creator.core.access_surface import profile
            vehicle=category=='sites' and profile(item) is not None
            if vehicle:
                from building_creator.core.access import protect_points,validate
                validate(item);protect_points(item,range(len(item['access'])))
            protected([(key,item)],allow_authored_access=vehicle)
    for stroke in d['strokes']:
        if stroke.get('owner_id')!=owner or stroke.get('frame_id')!=fid:raise ValueError('높이 획의 소유자·프레임이 다릅니다: '+stroke['stroke_id'])
        protected([(stroke['stroke_id'],stroke)])
    for gid,settings in d.get('vegetation',{}).items():
        if 'frozen_points' not in settings:raise ValueError('개발 환경 식생의 기존 위치·변형을 먼저 고정해야 합니다: '+gid)
    for pid,p in c['placements'].items():
        if p.get('owner_id')!=owner or p.get('frame_id')!=fid or p.get('environment_id')!=environment.building_id:raise ValueError('함께 묶을 건물 배치의 권위 참조가 다릅니다: '+pid)
        protected([(pid,p)])
    for bid,item in c['designs'].items():
        if item.get('owner_id')!=owner:raise ValueError('다른 소유자의 설계를 함께 묶지 않습니다: '+bid)
        protected([(bid,item)])
    vid=new_id('vlg');d['villages'][vid]={'name':str(name).strip() or '마을','frame_id':fid,'seed':d['seed'],'expression':d['expression'],'resource_version':d.get('resource_version',1),'extensions':{}}
    frame['owner_id']=vid
    for category in (*categories,'fences','road_junctions','bridges','coasts'):
        for item in d.get(category,{}).values():item['owner_id']=vid
    for stroke in d['strokes']:stroke['owner_id']=vid
    for item in c['placements'].values():item['owner_id']=vid
    for item in c['designs'].values():item['owner_id']=vid
    # Known snapshots refer to the same unchanged geometry/IDs. Refresh only
    # their declared ownership or support tokens, never opaque metadata.
    from building_creator.core.industrial_service import refresh_sources
    refresh_sources(d,d['parcels'])
    from building_creator.core.fences import support_token
    from building_creator.core.yards import patches,token
    for fence in d.get('fences',{}).values():fence['support_token']=support_token(d,fence)
    for pid,parcel in d.get('parcels',{}).items():
        for patch in patches(parcel.get('yard')):patch['support_token']=token(d,pid)
    from building_creator.application.commands.village_bridges import refresh
    refresh(d,vid)
    from building_creator.core.utility_connections import endpoint,known_endpoint,layout
    for sid,span in d.get('utility_spans',{}).items():
        for saved,key in zip(span['endpoint_binding'],('source_facility_id','target_facility_id')):
            after=endpoint(d,span[key]);expected=deepcopy(known_endpoint(saved));expected['owner_id']=vid
            if expected!=after:raise ValueError('전신주 포트·프레임을 유지한 소유권 전환이 불가합니다: '+sid+' / '+span[key])
            saved['owner_id']=vid
        layout(d,span)
    d['revision']+=1;c['revision']+=1
    return EnvironmentDocument(d),CityDocument(c),vid
