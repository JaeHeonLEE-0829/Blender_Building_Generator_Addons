"""Original-scene road links retained separately from portable village authority."""
from copy import deepcopy
from building_creator.core.road_connections import typed

KEY='cross_road_backup'
VERSION='1.8.0'


def capture(environment,owner):
    records={}
    for cid,connection in typed(environment.data).items():
        if owner in connection.get('village_ids',[]):
            records[cid]={'connection':deepcopy(connection),'road':deepcopy(environment.data['roads'][connection['road_id']])}
    return {'version':'1.1.0','environment_id':environment.building_id,'owner_id':owner,'connections':records,'scene_extensions':deepcopy(environment.data.get('extensions',{}))}


def validate(value,environment_id,owner):
    from building_creator.core.road_connections import known
    version=value.get('version') if isinstance(value,dict) else None
    fields={'version','environment_id','owner_id','connections'}|({'scene_extensions'} if version=='1.1.0' else set())
    if not isinstance(value,dict) or set(value)!=fields or version not in ('1.0.0','1.1.0') or (version=='1.1.0' and not isinstance(value.get('scene_extensions'),dict)) or value.get('environment_id')!=environment_id or value.get('owner_id')!=owner or not isinstance(value.get('connections'),dict) or not value['connections']:
        raise ValueError('원래 장면의 마을 간 도로 보관 기록이 잘못됐습니다.')
    for cid,record in value['connections'].items():
        if not isinstance(record,dict) or set(record)!={'connection','road'} or not isinstance(record.get('road'),dict):raise ValueError('도로 보관 형식이 다릅니다: '+str(cid))
        connection=record['connection']
        if not known(connection) or connection.get('connection_id')!=cid or owner not in connection.get('village_ids',[]) or not connection.get('road_id'):raise ValueError('도로 연결 ID·마을 참조가 다릅니다: '+str(cid))
