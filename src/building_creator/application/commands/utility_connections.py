"""Explicit scene-owned utility links on the existing facility authority."""
from copy import deepcopy
from building_creator.core.utility_connections import create,layout,known,FIELDS,ENDPOINT_FIELDS,CROSS_VILLAGE_VERSION
from building_creator.assets.living import BINDING_FIELDS
from building_creator.core.environment import EnvironmentDocument,latest_version
from building_creator.core.values import new_id
from building_creator.application.commands.parcel_movement import protected

HISTORY='org.buildingcreator.utility_connection_history'

def opaque(v):
    if v.get('utility_span_version')!=CROSS_VILLAGE_VERSION and 'connection_kind' in v:return True
    if set(v)-FIELDS or v.get('extensions') or v.get('attachments') or set(v.get('clearance',{}))-{'ground','road'}:return True
    for endpoint in v.get('endpoint_binding',[]):
        if set(endpoint)-ENDPOINT_FIELDS or set(endpoint.get('asset_binding',{}))-BINDING_FIELDS or set(endpoint.get('frame',{}))-{'origin','yaw','scale'}:return True
        if any(set(p)-{'channel','port_id','type','position','direction'} for p in endpoint.get('ports',[])):return True
    return any(set(c)-{'wire_id','source_port_id','target_port_id','asset_kind','asset_binding'} or set(c.get('asset_binding',{}))-BINDING_FIELDS for c in v.get('channels',{}).values())

def propose(environment,city,action,*,span_id='',source_id='',target_id='',sag=None,clearance=None,allow_cross_village=False):
    if environment.read_only or city is None or city.read_only:raise ValueError('편집 가능한 기존 환경·도시가 필요합니다.')
    d=environment.to_dict();before=None;after=None;sid=new_id('span') if action=='CREATE' else span_id;reasons=[];refs=[]
    try:
        if action not in ('CREATE','EDIT','RECONNECT','REMOVE','RETIRE','RESTORE'):raise ValueError('지원하지 않는 전선 작업입니다: '+str(action))
        archived=None
        if action=='RESTORE':
            history=d.get('extensions',{}).get(HISTORY);retired=history.get('retired') if isinstance(history,dict) and history.get('version')=='1.0.0' else None
            archived=deepcopy(retired.get(sid)) if isinstance(retired,dict) else None
            if not known(archived) or archived.get('span_id')!=sid:raise ValueError('복구할 보관 전선 묶음을 명시적으로 선택하세요: '+str(sid))
            if sid in d.get('utility_spans',{}):raise ValueError('복구할 전선 ID가 이미 사용 중입니다: '+sid)
            protected([(sid,archived)]);source_id,target_id=archived['source_facility_id'],archived['target_facility_id']
        elif action!='CREATE':
            before=d.get('utility_spans',{}).get(sid)
            if not known(before):raise ValueError('기존 장면 소유 전선 묶음을 명시적으로 선택하세요: '+sid)
            before=deepcopy(before);protected([(sid,before)])
            if before.get('attachments'):raise ValueError('전선 부착물의 안전한 매핑이 필요합니다: '+sid)
            if action in ('EDIT','REMOVE','RETIRE'):source_id,target_id=before['source_facility_id'],before['target_facility_id']
        for fid in sorted({source_id,target_id,*([before['source_facility_id'],before['target_facility_id']] if before else [])}):
            f=d.get('facilities',{}).get(fid)
            if not f:raise ValueError('기존 연결 끝 전신주가 없습니다. 가까운 전신주로 대체하지 않습니다: '+str(fid))
            if f.get('attachments'):raise ValueError('전신주 부착물을 먼저 보존하세요: '+fid)
            protected([(fid,f),(f['region_id'],d['regions'][f['region_id']]),(f['ground_id'],d['grounds'][f['ground_id']]),(f['owner_id'],d.get('villages',{}).get(f['owner_id'],{}))])
            refs.append({k:deepcopy(f[k]) for k in ('facility_id','owner_id','frame_id','ground_id','region_id')})
        if action=='RETIRE':
            from building_creator.application.commands.road_connections import mentions
            identities={sid,*[c['wire_id'] for c in before['channels'].values()]}
            for category in ('grounds','regions','parcels','sites','facilities','fences','roads','road_junctions','connections','utility_spans','water_nodes','water_edges'):
                for key,value in d.get(category,{}).items():
                    if category=='utility_spans' and key==sid:continue
                    if mentions(value,identities):raise ValueError('전선 보관 전에 기존 참조를 명시적으로 처리하세요: '+sid+' / '+category+' / '+key)
            if any(mentions(value,identities) for key,value in d.get('extensions',{}).items() if key!=HISTORY) or mentions(city.data,identities):raise ValueError('환경·도시 사용자 데이터가 전선을 참조합니다: '+sid)
            history=d.get('extensions',{}).get(HISTORY)
            if history is not None and (not isinstance(history,dict) or history.get('version')!='1.0.0' or not isinstance(history.get('retired'),dict)):raise ValueError('미지원 전선 보관 기록을 덮어쓰지 않습니다: '+sid)
            retired=d['extensions'].setdefault(HISTORY,{'version':'1.0.0','retired':{}})['retired']
            if sid in retired and retired[sid]!=before:raise ValueError('기존 전선 보관 기록을 덮어쓰지 않습니다: '+sid)
            layout(d,before);retired[sid]=deepcopy(before);del d['utility_spans'][sid]
        elif action=='REMOVE':
            if opaque(before):raise ValueError('삭제할 전선의 중첩 미지 데이터·사용자 기록을 먼저 보존하세요: '+sid)
            del d['utility_spans'][sid]
        elif action=='RESTORE':
            if archived.get('attachments'):raise ValueError('전선 부착물의 안전한 매핑이 필요합니다: '+sid)
            layout(d,archived);after=archived;d.setdefault('utility_spans',{})[sid]=after
        else:
            if action=='RECONNECT' and opaque(before):raise ValueError('끝 포트를 바꾸기 전에 전선의 중첩 미지 데이터·부착물을 먼저 보존하세요: '+sid)
            fresh=create(d,source_id,target_id,span_id=sid,sag=sag if sag is not None else before['sag'] if before else .6,clearance=clearance if clearance is not None else before['clearance'] if before else None,allow_cross_village=allow_cross_village or bool(action=='EDIT' and before and before.get('utility_span_version')==CROSS_VILLAGE_VERSION))
            if before and action=='EDIT':
                after=deepcopy(before);after['sag']=fresh['sag'];after['clearance'].update(fresh['clearance']);layout(d,after)
            else:
                after={**deepcopy(before or {}),**fresh}
                if before and before.get('utility_span_version')==CROSS_VILLAGE_VERSION and fresh['utility_span_version']!=CROSS_VILLAGE_VERSION:after.pop('connection_kind')
            if after==before:raise ValueError('전선 변경이 없습니다. 중복 확정하지 않습니다: '+sid)
            d.setdefault('utility_spans',{})[sid]=after
        d['version']=latest_version(d['version'],'1.20.0');d['revision']+=1;desired=EnvironmentDocument(d)
    except (ValueError,TypeError,KeyError) as exc:reasons.append(str(exc));desired=environment
    report={'action':action,'span_id':sid,'before':before,'after':deepcopy(after),'references':refs,'reasons':reasons,'fixed':['기존 전신주·건물·대지·필지·도로·담장·마당·식생·지면 높이'],'wire_ids':sorted(c['wire_id'] for c in (after or before or {}).get('channels',{}).values())}
    return {'environment':desired,'city':city,'blocked':bool(reasons),'report':report}
