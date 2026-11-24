"""Scene-owned endpoint references to ordinary Environment roads, never a second road."""
from copy import deepcopy
import math
from building_creator.core.frames import point
from building_creator.core.values import validate_id
from building_creator.core.parcels import root

VERSION='1.0.0'
ENVIRONMENT_VERSION='1.29.0'
FIELDS={'kind','road_connection_version','connection_id','road_id','village_ids','owner_id','frame_id','ground_id','region_id','endpoints','endpoint_binding','extensions','locked','detached','user_modified','overrides','attachments'}


def known(value):return isinstance(value,dict) and value.get('kind')=='ROAD' and value.get('road_connection_version')==VERSION


def endpoint(d,rid,pid):
    r=d['roads'].get(rid)
    if not r or pid not in r.get('point_ids',[]):raise ValueError('명시한 도로·끝점 참조가 끊어졌습니다: '+str(rid)+' / '+str(pid))
    i=r['point_ids'].index(pid)
    if i not in (0,len(r['points'])-1):raise ValueError('마을 간 연결은 명시한 도로 끝점만 지원합니다: '+rid+' / '+pid)
    si=0 if i==0 else len(r['segment_ids'])-1
    from building_creator.core.road_curves import curved
    if curved(r,r['segment_ids'][si]):raise ValueError('연결 끝의 곡선 구간을 자동으로 펴지 않습니다: '+rid+' / '+r['segment_ids'][si])
    frame=d['frames'][r['frame_id']];j=1 if i==0 else i-1;p=point(frame,r['points'][i]);q=point(frame,r['points'][j]);length=math.dist(p[:2],q[:2])
    if length<.01:raise ValueError('퇴화한 연결 끝 구간입니다: '+rid)
    return {'road_id':rid,'point_id':pid,'segment_id':r['segment_ids'][si],'adjacent_point_id':r['point_ids'][j],
        **{k:deepcopy(r[k]) for k in ('owner_id','frame_id','ground_id','region_id','width')},'sidewalk':r.get('sidewalk',0),
        'frame':deepcopy(frame),'position':deepcopy(r['points'][i]),'adjacent_position':deepcopy(r['points'][j]),
        'lanes':deepcopy(r.get('extensions',{}).get('org.buildingcreator.road_lanes')),'traffic':r.get('traffic','RIGHT'),
        'world':p,'outward':[(p[k]-q[k])/length for k in (0,1)],'sign':-1 if i==0 else 1}


def typed(d):return {k:v for k,v in d.get('connections',{}).items() if known(v)}


def binding(value):
    """Known physical binding only; keep unknown nested captured data intact."""
    keys=('road_id','point_id','segment_id','adjacent_point_id','owner_id','frame_id','ground_id','region_id','width','sidewalk','position','adjacent_position','traffic','world','outward','sign')
    result={k:value.get(k) for k in keys};frame=value.get('frame',{})
    result['frame']={k:frame.get(k,1 if k=='scale' else None) for k in ('owner_id','origin','yaw','scale')}
    lanes=value.get('lanes');result['lanes']=None if lanes is None else {k:lanes.get(k) for k in ('version','count','forward','forward_side')}
    return result


def validate(d):
    used=set()
    for cid,c in sorted(typed(d).items()):
        validate_id(cid,'rcon')
        if cid!=c.get('connection_id') or len(c.get('endpoints',[]))!=2:raise ValueError('장면 도로 연결 ID·끝점 기록이 잘못됐습니다: '+cid)
        r=d['roads'].get(c.get('road_id'));region=d['regions'].get(c.get('region_id'))
        if not r or not region or any(c.get(k)!=r.get(k) or c.get(k)!=region.get(k) for k in ('owner_id','frame_id','ground_id')) or c['owner_id']!=d['environment_id'] or r.get('region_id')!=c['region_id']:raise ValueError('장면 연결 도로의 소유자·프레임·구역·지면 참조가 다릅니다: '+cid)
        a,b=[endpoint(d,e.get('road_id'),e.get('point_id')) for e in c['endpoints']]
        if a['owner_id']==b['owner_id'] or any(e['owner_id'] not in d['villages'] for e in (a,b)) or sorted(c.get('village_ids',[]))!=sorted([a['owner_id'],b['owner_id']]):raise ValueError('서로 다른 두 마을의 명시적 도로 끝점이 필요합니다: '+cid)
        if any(root(d,e['ground_id'])!=c['ground_id'] for e in (a,b)) or root(d,c['ground_id'])!=c['ground_id']:raise ValueError('같은 실제 지면에 연결된 두 마을과 장면 구역을 명시하세요: '+cid)
        captured=c.get('endpoint_binding')
        if not isinstance(captured,list) or len(captured)!=2 or any(not isinstance(old,dict) or binding(old)!=binding(live) for old,live in zip(captured,(a,b))):raise ValueError('마을 도로·끝점·폭·도색·프레임 참조가 바뀌었습니다. 연결을 추측해 재생성하지 않습니다: '+cid)
        for e in (a,b):
            key=e['road_id'],e['point_id']
            if key in used:raise ValueError('이미 다른 장면 도로가 사용하는 끝점입니다: '+cid+' / '+str(key))
            used.add(key)
        frame=d['frames'][r['frame_id']];ends=[point(frame,p) for p in (r['points'][0],r['points'][-1])]
        if any(math.dist(p,e['world'])>1e-7 for p,e in zip(ends,(a,b))):raise ValueError('연결 도로와 명시한 기존 끝점이 일치하지 않습니다: '+cid)
        length=math.dist(*[p[:2] for p in ends])
        if length<1 or abs(ends[1][2]-ends[0][2])/length>.10:raise ValueError('연결 도로 길이1m 이상·종단10% 이하를 명시하세요: '+cid)
        direction=[(ends[1][k]-ends[0][k])/length for k in (0,1)]
        for e,sign in ((a,1),(b,-1)):
            if math.dist(e['outward'],[sign*x for x in direction])>1e-7:raise ValueError('현재 연결은 정렬된 직선 끝점만 지원합니다. 꺾임·끝점을 자동 이동하지 않습니다: '+cid+' / '+e['road_id'])
            if e['width']!=r['width'] or e['sidewalk']!=r.get('sidewalk',0) or not .5<=r['width']<=30 or not 0<=e['sidewalk']<=5:raise ValueError('연결 양 끝의 도로·보도 폭이 일치해야 합니다: '+cid+' / '+e['road_id'])
        if a['traffic']!=b['traffic'] or a['traffic']!=r.get('traffic','RIGHT'):raise ValueError('도로 통행 규칙이 다릅니다: '+cid)
        from building_creator.core.road_lanes import markings
        wanted=sorted(markings(r))
        for e,sign in ((a,a['sign']),(b,-b['sign'])):
            if sorted((sign*x,role) for x,role in markings(d['roads'][e['road_id']]))!=wanted:raise ValueError('끝점의 차로 구분 도색을 안전하게 이어갈 수 없습니다: '+cid+' / '+e['road_id'])
        from building_creator.core.road_junctions import shape
        from building_creator.core.environment import polygon_distance
        for jid,j in d.get('road_junctions',{}).items():
            for e in (a,b):
                if not any(m['road_id']==e['road_id'] for m in j['members']):continue
                local=point(d['frames'][j['frame_id']],e['world'],inverse=True)
                if polygon_distance(*local[:2],shape(d,j)[4])<1:raise ValueError('기존 교차부와 연결 끝의 접근 여유1m를 보존하세요: '+cid+' / '+jid)


def project(d):
    """Derived open end caps only. Serialized road geometry/IDs stay authoritative."""
    links=typed(d)
    if not links:return d['roads']
    roads=deepcopy(d['roads'])
    for c in links.values():
        roads[c['road_id']].setdefault('_open_ends',[]).extend(['START','END'])
        for e in c['endpoints']:
            r=roads[e['road_id']];r.setdefault('_open_ends',[]).append('START' if r['point_ids'][0]==e['point_id'] else 'END')
    for r in roads.values():
        if '_open_ends' in r:r['_open_ends']=sorted(set(r['_open_ends']))
    return roads


def seams(d,rid,oid):
    result=[]
    for c in typed(d).values():
        for ref in c['endpoints']:
            if {rid,oid}!={c['road_id'],ref['road_id']}:continue
            e=endpoint(d,ref['road_id'],ref['point_id']);n=[-e['outward'][1],e['outward'][0]];half=e['width']/2+e['sidewalk']
            result.append([[e['world'][k]+sign*n[k]*half for k in (0,1)] for sign in (-1,1)])
    return result


def boundary_contact_allowed(d,rid,oid,a,b,c,e):
    """Only actual edge intersections on an explicit zero-area seam may touch."""
    from building_creator.core.regions import on,cross
    points=[p for p in (a,b,c,e) if on(a,b,p) and on(c,e,p)]
    den=(b[0]-a[0])*(e[1]-c[1])-(b[1]-a[1])*(e[0]-c[0])
    if abs(den)>1e-12:
        t=((c[0]-a[0])*(e[1]-c[1])-(c[1]-a[1])*(e[0]-c[0]))/den;p=[a[k]+t*(b[k]-a[k]) for k in (0,1)]
        if on(a,b,p) and on(c,e,p):points.append(p)
    allowed=seams(d,rid,oid)
    return bool(points) and all(any(on(x,y,p) for x,y in allowed) for p in points)
