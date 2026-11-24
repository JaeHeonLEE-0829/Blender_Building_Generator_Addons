"""Pure preview of explicitly selected scene-owned road disconnections.

Uses the existing road-connection authority. No Blender state or authoritative
document is changed by this function.
"""
from copy import deepcopy
from building_creator.core.road_connections import typed
from building_creator.application.commands.road_connections import propose


def prepare(environment,city,village_id,connection_ids):
    if environment.read_only or city is None or city.read_only:
        raise ValueError('편집 가능한 환경·도시가 필요합니다.')
    if village_id not in environment.data.get('villages',{}):
        raise ValueError('기존 마을을 명시적으로 선택하세요: '+str(village_id))
    if not isinstance(connection_ids,(tuple,list)) or not connection_ids or len(set(connection_ids))!=len(connection_ids):
        raise ValueError('해제할 마을 간 도로 연결 ID를 중복 없이 명시하세요.')
    known=typed(environment.data)
    for cid in connection_ids:
        value=known.get(cid)
        if value is None or village_id not in value.get('village_ids',[]):
            raise ValueError('선택 마을과 연결된 장면 소유 도로가 아닙니다: '+str(cid))
    working=environment;reports=[]
    for cid in sorted(connection_ids):
        connection=typed(working.data).get(cid)
        if connection is None:raise ValueError('도로 연결이 준비 중 변경됐습니다: '+cid)
        q=propose(working,city,'',connection['road_id'],'',remove=True)
        if q['blocked']:raise ValueError(' / '.join(q['report']['reasons']))
        reports.append(deepcopy(q['report']));working=q['environment']
    return {'environment':working,'city':city,'reports':reports,'village_id':village_id,
            'connection_ids':sorted(connection_ids),'road_ids':[v['road_id'] for v in reports],
            'affected_ground_evidence':[deepcopy(row) for report in reports for row in report.get('link_evidence_changes',[])]}
