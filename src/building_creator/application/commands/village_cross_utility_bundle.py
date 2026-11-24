"""Explicit original-scene cross-village wire backup; never an import authority."""
from copy import deepcopy
from building_creator.core.utility_connections import known,layout

KEY='cross_utility_backup'
VERSION='1.7.0'


def capture(environment,owner):
    d=environment.data;spans={}
    for sid,span in d.get('utility_spans',{}).items():
        ends=[d['facilities'][span[k]]['owner_id'] for k in ('source_facility_id','target_facility_id')]
        if owner not in ends or ends==[owner,owner]:continue
        if not known(span) or span.get('attachments'):raise ValueError('마을 간 전선의 지원되지 않는 연결·부착물은 묶지 않습니다: '+sid)
        layout(d,span);spans[sid]=deepcopy(span)
    return {'version':'1.0.0','environment_id':environment.building_id,'owner_id':owner,'spans':spans}


def validate(value,environment_id,owner):
    if not isinstance(value,dict) or set(value)!={'version','environment_id','owner_id','spans'} or value.get('version')!='1.0.0' or value.get('environment_id')!=environment_id or value.get('owner_id')!=owner or not isinstance(value.get('spans'),dict) or not value['spans']:
        raise ValueError('원래 장면의 마을 간 전선 보관 기록이 잘못됐습니다.')
    for sid,span in value['spans'].items():
        endpoints=span.get('endpoint_binding') if isinstance(span,dict) else None
        if not known(span) or span.get('span_id')!=sid or span.get('attachments') or not isinstance(endpoints,list) or len(endpoints)!=2 or any(not isinstance(v,dict) for v in endpoints):raise ValueError('마을 간 전선 보관 형식이 다릅니다: '+str(sid))
        ends=[v.get('owner_id') for v in span['endpoint_binding']]
        if ends.count(owner)!=1 or any(not isinstance(v,str) or not v for v in ends):raise ValueError('원래 마을과 다른 마을의 전선 양 끝이 필요합니다: '+sid)
        if [v.get('facility_id') for v in span['endpoint_binding']]!=[span.get('source_facility_id'),span.get('target_facility_id')]:raise ValueError('전선과 저장된 전신주 참조가 다릅니다: '+sid)
