"""Coastal section mathematics for Environment's pending sea integration.

No document or Blender object is owned here. A coast record describes one
straight local shoreline; curved/multiple shorelines need separate topology.
"""
import math

VERSION='1.0.0'
ENVIRONMENT_VERSION='1.39.0'


def known(record):
    return isinstance(record,dict) and record.get('coast_version')==VERSION


def ground_profile(record):
    return {k:record[k] for k in ('shoreline','land_side','level','beach_width','beach_height','inland_slope','shallow_width','shallow_depth','offshore_width','offshore_depth')}


def validate_document(document):
    data=document.data;coasts=data.get('coasts',{})
    if not coasts:return
    if not document._local and data['version'] not in (ENVIRONMENT_VERSION,'1.41.0','1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0'):raise ValueError('해안 영역에는 명시적인 Environment 1.39 또는 혼합 1.41 전환이 필요합니다.')
    from building_creator.core.values import validate_id
    occupied=set();seen_points=set()
    for cid,record in coasts.items():
        validate_id(cid,'coast');gid=record.get('ground_id');ground=data['grounds'].get(gid);region=data['regions'].get(record.get('region_id'))
        if not known(record) or not ground or not region:raise ValueError('해안의 명시적 지면·구역 참조가 끊어졌습니다: '+cid)
        if ground['kind']!='TERRAIN' or ground.get('applications') or ground.get('application_target'):raise ValueError('해안은 적용·외부·복사 지면을 자동 변경하지 않습니다: '+cid)
        if gid in occupied:raise ValueError('같은 지면에 여러 해안 프로필을 겹치지 않습니다: '+gid)
        occupied.add(gid)
        if region['kind']!='SEA' or region['ground_id']!=gid or region['bounds']!=ground['bounds']:raise ValueError('개발 해안의 명시적 바다 구역과 지면 범위가 다릅니다: '+cid)
        for field in ('owner_id','frame_id'):
            if record.get(field)!=ground.get(field) or record.get(field)!=region.get(field):raise ValueError('해안의 소유자·프레임이 다릅니다: '+cid+' / '+field)
        validate(record,ground['bounds'])
        a,b=record['shoreline'];axis=0 if a[0]==b[0] else 1 if a[1]==b[1] else None
        if axis is None or not (a[axis]/ground['cell_size']).is_integer():raise ValueError('개발 해안은 로컬 지형 격자와 일치하는 직선만 지원합니다. 임의 절단은 후속입니다: '+cid)
        point_ids=record.get('point_ids',[])
        if len(point_ids)!=2 or len(set(point_ids))!=2:raise ValueError('해안 점 ID가 누락·중복됐습니다: '+cid)
        for pid in point_ids:
            validate_id(pid,'cpt')
            if pid in seen_points:raise ValueError('다른 해안의 점 ID를 중복 사용하지 않습니다: '+pid)
            seen_points.add(pid)
        for category in ('sites','roads','parcels','fences','facilities','water_nodes','bridges'):
            affected=[key for key,value in data.get(category,{}).items() if value.get('ground_id')==gid]
            if affected:raise ValueError('보호 대상이 있는 지면의 해안 프로필 공동 편집은 후속입니다: '+cid+' / '+', '.join(sorted(affected)))
        if any(g.get('target_ground_id')==gid for g in data['grounds'].values()):raise ValueError('연결된 다른 마을의 지면을 해안으로 바꾸지 않습니다: '+cid)
        for stroke in data.get('strokes',[]):
            if stroke['ground_id']==gid and coordinates(record,*stroke['center'][:2])[0]-stroke['radius']<record['beach_width']:raise ValueError('해안·해저 보호 범위의 높이 브러시는 명시적 해안 편집을 사용하세요: '+cid)


def assert_change(previous,desired):
    if previous is None:return
    before=previous.data.get('coasts',{});after=desired.data.get('coasts',{})
    for cid,record in before.items():
        frame=previous.data['frames'][record['frame_id']];new_frame=desired.data['frames'].get(record['frame_id'])
        if after.get(cid)==record and new_frame==frame:continue
        scope=[record,frame,previous.data['grounds'][record['ground_id']],previous.data['regions'][record['region_id']]]
        if any(any(value.get(k) for k in ('locked','detached','user_modified','overrides')) for value in scope):raise ValueError('잠금·분리·직접 수정 해안·지면·구역을 보존합니다: '+cid)
        if any(record.get(k) for k in ('locked','detached','user_modified','overrides')):raise ValueError('잠금·분리·직접 수정 해안을 보존합니다: '+cid)
        from building_creator.core.coast_retirement import authorized
        if authorized(previous.data,desired.data,record['owner_id'],'RETAIN_SURFACE' if cid in after else 'REMOVE_TERRAIN'):continue
        if cid not in after:raise ValueError('해안과 해저의 명시적 제거 경로는 후속입니다: '+cid)
        # Explicit frame-preserving GROUP changes ownership only. Geometry,
        # IDs, local levels, shore points and all opaque fields remain exact.
        owner=after[cid].get('owner_id')
        adoption=(record['owner_id']==previous.building_id and owner in desired.data.get('villages',{})
                  and desired.data['villages'][owner]['frame_id']==record['frame_id']
                  and {**record,'owner_id':owner}==after[cid]
                  and new_frame=={**frame,'owner_id':owner})
        if adoption:
            for category,key in (('grounds',record['ground_id']),('regions',record['region_id'])):
                if desired.data[category].get(key)!={**previous.data[category][key],'owner_id':owner}:
                    raise ValueError('해안 묶기는 기존 지면·구역의 소유권만 전환합니다: '+cid+' / '+key)
            continue
        if any(after[cid].get(k)!=record.get(k) for k in ('ground_id','region_id','owner_id','frame_id','point_ids')):raise ValueError('해안의 참조·소유자·점 ID를 추측으로 교체하지 않습니다: '+cid)
        allowed={'level','beach_width','beach_height','inland_slope','shallow_width','shallow_depth','offshore_width','offshore_depth','wave_amplitude','wave_length','wave_speed'}
        if {k:v for k,v in record.items() if k not in allowed}!={k:v for k,v in after[cid].items() if k not in allowed}:raise ValueError('해안 경계·미지 데이터는 명시적 지원 전까지 보존합니다: '+cid)


def smooth(value):
    t=min(1.,max(0.,value));return t*t*(3.-2.*t)


def validate(record,bounds):
    if record.get('coast_version')!=VERSION:raise ValueError('미지원 해안 단면 기록을 보존합니다.')
    if len(bounds)!=4 or any(type(v) not in (int,float) or not math.isfinite(v) for v in bounds) or bounds[2]<=bounds[0] or bounds[3]<=bounds[1]:raise ValueError('유한한 해안 지면 범위가 필요합니다.')
    points=record.get('shoreline')
    if not isinstance(points,list) or len(points)!=2 or any(not isinstance(p,list) or len(p)!=2 or any(type(v) not in (int,float) or not math.isfinite(v) for v in p) for p in points):raise ValueError('현재 개발 해안은 명시적인 직선의 두 점을 지원합니다.')
    a,b=points;length=math.dist(a,b)
    if length<1.:raise ValueError('해안 기준선은 1m 이상이어야 합니다.')
    if record.get('land_side') not in ('LEFT','RIGHT'):raise ValueError('해안의 육지 방향을 명시하세요.')
    limits={'level':(-1000,1000),'beach_width':(1,100),'beach_height':(.05,10),
            'inland_slope':(0,1),'shallow_width':(1,200),'shallow_depth':(.1,30),
            'offshore_width':(1,1000),'offshore_depth':(.1,200),
            'wave_amplitude':(0,5),'wave_length':(1,200),'wave_speed':(0,30)}
    for field,(lo,hi) in limits.items():
        v=record.get(field)
        if type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi:raise ValueError('해안 치수·수위·파도 범위 밖입니다: '+field)
    if record['offshore_depth']<record['shallow_depth']:raise ValueError('외해 깊이는 얕은 물보다 작을 수 없습니다.')
    if record['wave_amplitude']>record['shallow_depth']/4:raise ValueError('파도의 최대 진폭이 얕은 물의 해저 여유를 초과합니다.')
    # A single straight section must cover the complete local domain along
    # its station axis. Never guess a curved continuation at an endpoint.
    ux,uy=((b[i]-a[i])/length for i in (0,1))
    corners=[(x,y) for x in (bounds[0],bounds[2]) for y in (bounds[1],bounds[3])]
    stations=[(x-a[0])*ux+(y-a[1])*uy for x,y in corners]
    if min(stations)<-1e-9 or max(stations)>length+1e-9:raise ValueError('해안 기준선의 종점 밖 영역은 추측으로 연장하지 않습니다.')
    distances=[coordinates(record,x,y)[0] for x,y in corners]
    if min(distances)>=0 or max(distances)<=0:raise ValueError('지면 범위에 육지와 바다가 모두 필요합니다.')


def coordinates(record,x,y):
    a,b=record['shoreline'];length=math.dist(a,b);ux=(b[0]-a[0])/length;uy=(b[1]-a[1])/length
    station=(x-a[0])*ux+(y-a[1])*uy
    land=(-uy*(x-a[0])+ux*(y-a[1]))*(1 if record['land_side']=='LEFT' else -1)
    return land,station


def height(record,x,y):
    """One continuous owned ground profile: inland/beach/shallow/offshore."""
    land,_=coordinates(record,x,y);level=record['level']
    if land>=0:
        return level+record['beach_height']*smooth(land/record['beach_width'])+max(0.,land-record['beach_width'])*record['inland_slope']
    sea=-land
    return level-record['shallow_depth']*smooth(sea/record['shallow_width'])-(record['offshore_depth']-record['shallow_depth'])*smooth((sea-record['shallow_width'])/record['offshore_width'])


def wave(record,x,y,seconds,expression):
    """Bounded actual displacement; zero at shoreline, never below sea bed."""
    if expression not in ('ANIME','REALISTIC') or type(seconds) not in (int,float) or not math.isfinite(seconds):raise ValueError('지원 해안 표현과 유한한 시간이 필요합니다.')
    land,station=coordinates(record,x,y);sea=max(0.,-land)
    fade=smooth(sea/record['shallow_width']);phase=math.tau*(sea-record['wave_speed']*seconds)/record['wave_length']
    value=math.sin(phase+station*.025)
    if expression=='REALISTIC':value=.6*value+.25*math.sin(phase*1.7-station*.11)+.15*math.sin(phase*2.9+station*.17)
    return record['wave_amplitude']*fade*value
