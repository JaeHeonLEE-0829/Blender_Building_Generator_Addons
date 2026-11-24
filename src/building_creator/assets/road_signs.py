"""Four bounded sign families; independent KR/JP infrastructure parameters."""
VERSION='1.0.0'
PROFILES={
 'SIGN_STOP':{'name':'진행 방향 정지 표지','dimensions':[.85,.32,3.4],'service':.75},
 'SIGN_DIRECTION':{'name':'진행 방향 안내 표지','dimensions':[.9,.32,3.4],'service':.75},
 'SIGN_CROSSING':{'name':'지정 횡단보도 표지','dimensions':[.85,.32,3.4],'service':.75},
 'SIGN_SPEED':{'name':'진행 방향 속도 표지','dimensions':[.85,.32,3.4],'service':.75},
}
FIELDS={'version','rule','travel','speed','arrow','junction_id','crossing_id','exit_road_id','extensions'}

def defaults():
    return {'version':VERSION,'rule':'KR','travel':'FORWARD','speed':30,'arrow':'STRAIGHT','junction_id':'','crossing_id':'','exit_road_id':'','extensions':{}}

def parameters(value):
    """Validate authored parameters; never choose a target or coerce numbers."""
    if not isinstance(value,dict) or value.get('version')!=VERSION:raise ValueError('지원하지 않는 도로 표지 기록입니다.')
    if value.get('rule') not in ('KR','JP') or value.get('travel') not in ('FORWARD','REVERSE'):raise ValueError('표지의 한국/일본 기반 시설과 적용 진행 방향을 명시하세요.')
    if type(value.get('speed')) is not int or value['speed'] not in range(10,81,10):raise ValueError('속도 표지 숫자는 지원하는 10–80의 10단위 정수입니다.')
    if value.get('arrow') not in ('STRAIGHT','LEFT','RIGHT'):raise ValueError('표지의 직진·좌회전·우회전 방향을 명시하세요.')
    if any(not isinstance(value.get(k),str) for k in ('junction_id','crossing_id','exit_road_id')):raise ValueError('표지의 교차로·횡단보도·출구 도로 ID가 잘못됐습니다.')
    return value
