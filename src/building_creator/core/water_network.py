"""Authoritative connected water topology in Environment's existing maps.

Node positions own junction water levels; edge endpoints always read those
positions. No sampled ground heights, Blender IDs or parallel graph are stored.
"""
import math

from building_creator.core.values import validate_id
from building_creator.core.regions import polygon,meet
from building_creator.core.parcels import contains_polygon,root

VERSION='1.1.0'
SUPPORTED=('1.0.0',VERSION)
ENVIRONMENT_VERSION='1.37.0'
FIELDS=('ground_id','region_id','owner_id','frame_id')
FLAGS=('locked','detached','user_modified','overrides')


def known(record):
    return isinstance(record,dict) and record.get('water_version') in SUPPORTED and not (record.get('water_version')=='1.0.0' and 'point_locks' in record)


def position(value):
    if not isinstance(value,(list,tuple)) or len(value)!=3 or any(type(v) not in (int,float) or not math.isfinite(v) for v in value):
        raise ValueError('수계 위치·수위는 유한한 XYZ여야 합니다.')


def route(data,edge):
    return [data['water_nodes'][edge['source_id']]['position'],*edge['control_points'],data['water_nodes'][edge['target_id']]['position']]


def strip(a,b,half_width):
    length=math.dist(a[:2],b[:2])
    if length<.05:raise ValueError('수계 구간의 평면 길이는 5cm 이상이어야 합니다.')
    n=[-(b[1]-a[1])/length*half_width,(b[0]-a[0])/length*half_width]
    return [[a[0]+n[0],a[1]+n[1]],[a[0]-n[0],a[1]-n[1]],[b[0]-n[0],b[1]-n[1]],[b[0]+n[0],b[1]+n[1]]]


def dependencies(data,node):
    region=data.get('regions',{}).get(node.get('region_id'));ground=data.get('grounds',{}).get(node.get('ground_id'))
    if not region or not ground:raise ValueError('수계의 명시적 구역·지면 참조가 끊어졌습니다.')
    if any(node.get(k)!=region.get(k) for k in ('ground_id','owner_id','frame_id')):raise ValueError('수계의 구역·소유자·좌표계 참조가 다릅니다.')
    return region,ground


def validate(data,*,local=False):
    nodes=data.get('water_nodes',{});edges=data.get('water_edges',{})
    if not nodes and not edges:return
    if not local and data['version'] not in (ENVIRONMENT_VERSION,'1.38.0','1.40.0','1.41.0','1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0'):raise ValueError('연결 수계에는 명시적인 Environment 1.37 이상 전환이 필요합니다.')
    incoming={nid:[] for nid in nodes};outgoing={nid:[] for nid in nodes};pairs=set();point_ids=set();segments=[]
    from building_creator.core.environment import contains,polygon_distance,road_strips
    from building_creator.core.regions import overlap
    from building_creator.core.frames import point
    for nid,n in sorted(nodes.items()):
        validate_id(nid,'wnod')
        if not known(n):raise ValueError('미지원 수계 연결점 기록을 보존합니다: '+nid)
        position(n['position'])
        if n['role'] not in ('SOURCE','JUNCTION','OUTLET'):raise ValueError('수계 연결점의 역할을 명시하세요: '+nid)
        region,ground=dependencies(data,n)
        if not contains(ground['bounds'],*n['position'][:2]) or polygon_distance(*n['position'][:2],polygon(region))>1e-8:raise ValueError('수계 연결점이 지정 지면·구역 범위 밖입니다: '+nid)
    node_items=sorted(nodes.items())
    for i,(nid,n) in enumerate(node_items):
        for oid,other in node_items[i+1:]:
            if all(n[k]==other[k] for k in FIELDS) and math.dist(n['position'],other['position'])<.01:raise ValueError('같은 위치에 수계 연결점을 중복 생성하지 않습니다. 기존 연결점을 선택하세요: '+nid+' / '+oid)
    for eid,e in sorted(edges.items()):
        validate_id(eid,'wedge')
        if not known(e):raise ValueError('미지원 수계 구간 기록을 보존합니다: '+eid)
        source=nodes.get(e.get('source_id'));target=nodes.get(e.get('target_id'))
        if not source or not target or e['source_id']==e['target_id']:raise ValueError('수계 구간의 양끝 연결점을 명시하세요: '+eid)
        if any(e.get(k)!=source.get(k) or e.get(k)!=target.get(k) for k in FIELDS):raise ValueError('다른 지면·구역·소유자·프레임의 수계를 추측해 연결하지 않습니다: '+eid)
        pair=(e['source_id'],e['target_id'])
        if pair in pairs:raise ValueError('같은 연결점의 중복 수계 구간입니다: '+eid)
        pairs.add(pair);incoming[e['target_id']].append(eid);outgoing[e['source_id']].append(eid)
        if e['kind'] not in ('CHANNEL','DROP'):raise ValueError('일반 구간 또는 명시적 낙차를 선택하세요: '+eid)
        if not isinstance(e.get('control_points'),list) or len(e['control_points'])>126:raise ValueError('수계 제어점은 최대 126개입니다: '+eid)
        ids=e.get('point_ids',[])
        if len(ids)!=len(e['control_points']) or len(set(ids))!=len(ids):raise ValueError('수계 제어점 ID가 누락·중복됐습니다: '+eid)
        for pid,p in zip(ids,e['control_points']):
            validate_id(pid,'wpt');position(p)
            if pid in point_ids:raise ValueError('수계 제어점 ID를 다른 구간에 중복 사용하지 않습니다: '+pid)
            point_ids.add(pid)
        locks=e.get('point_locks',{})
        if not isinstance(locks,dict) or any(pid not in ids or type(value) is not bool for pid,value in locks.items()):raise ValueError('수계 제어점 잠금의 ID·상태가 잘못됐습니다: '+eid)
        for field,lo,hi in (('width',.25,50),('depth',.1,20),('bank_width',.1,30),('wet_width',.02,5),('flow_speed',0,20)):
            value=e.get(field)
            if type(value) not in (int,float) or not math.isfinite(value) or not lo<=value<=hi:raise ValueError('수계 치수·흐름 범위 밖입니다: '+eid+' / '+field)
        path=route(data,e)
        if e['kind']=='DROP' and (len(path)!=2 or path[0][2]-path[-1][2]<.01):raise ValueError('명시적 낙차는 두 연결점과 1cm 이상의 순방향 높이 차가 필요합니다: '+eid)
        region,ground=dependencies(data,e);scope=polygon(region);half=e['width']/2+e['bank_width']+e['wet_width']
        local_segments=[]
        for index,(a,b) in enumerate(zip(path,path[1:])):
            if b[2]>a[2]+1e-9:raise ValueError('일반 수계와 낙차의 역경사를 차단합니다: '+eid+' / '+str(index))
            area=strip(a,b,half)
            if not contains_polygon(scope,area) or not all(contains(ground['bounds'],*p) for p in area):raise ValueError('수면·하상·강변 영향 범위가 지정 구역·지면 밖입니다: '+eid)
            for j,(x,y) in enumerate(local_segments):
                if j<index-1 and meet(a[:2],b[:2],x[:2],y[:2]):raise ValueError('자기 교차하는 수계 경로입니다: '+eid)
            local_segments.append((a,b));segments.append((eid,index,a,b,area))
    for nid,n in nodes.items():
        if n['role']=='SOURCE' and incoming[nid] or n['role']=='OUTLET' and outgoing[nid]:raise ValueError('상류·지정 출구의 흐름 방향이 맞지 않습니다: '+nid)
        if len(outgoing[nid])>1 or len(incoming[nid])>2:raise ValueError('현재 수계는 두 상류 합류와 단일 하류를 지원합니다: '+nid)
    # Sorted topological traversal makes validation independent of map order.
    degree={nid:len(incoming[nid]) for nid in nodes};ready=sorted(nid for nid,count in degree.items() if not count);visited=0
    while ready:
        nid=ready.pop();visited+=1
        for eid in outgoing[nid]:
            target=edges[eid]['target_id'];degree[target]-=1
            if not degree[target]:ready.append(target);ready.sort()
    if visited!=len(nodes):raise ValueError('순환하는 수계 연결망은 허용하지 않습니다.')
    from building_creator.core.water_surface import layout
    surfaces=layout(data)
    protected=[]
    if not local:
        def keep(identity,record,areas):
            f=data['frames'][record['frame_id']]
            protected.extend((identity,root(data,record['ground_id']),[point(f,p)[:2] for p in poly]) for poly in areas)
        for sid,s in data.get('sites',{}).items():
            areas=[s['polygon']]
            for a,b in zip(s.get('access',[]),s.get('access',[])[1:]):
                if math.dist(a[:2],b[:2])>=.05:areas.append(strip(a,b,.95))
            keep(sid,s,areas)
        for rid,r in data.get('roads',{}).items():keep(rid,r,road_strips(r))
        from building_creator.core.facilities import known as known_facility,areas as facility_areas
        for fid,f in data.get('facilities',{}).items():
            if not known_facility(f):raise ValueError('미지원 시설의 수계 충돌 범위를 추측하지 않습니다: '+fid)
            keep(fid,f,facility_areas(f))
        from building_creator.core.fences import layout as fence_layout
        for fid,f in data.get('fences',{}).items():keep(fid,f,[part['footprint'] for part in fence_layout(data,f)])
        from building_creator.core.yards import patches
        for pid,p in data.get('parcels',{}).items():
            for yard in patches(p.get('yard')):keep(yard['yard_id'],p,[yard['polygon']])
    posed=[]
    for key,s in surfaces.items():
        region,ground=dependencies(data,s)
        if ground['kind']!='TERRAIN' or ground.get('surface_version',1)<2:raise ValueError('현재 연결 수계는 환경 소유 삼각형 지형에서 지원합니다. 외부·복사·연결 지면을 자동 변경하지 않습니다: '+s['ground_id'])
        if not contains_polygon(polygon(region),s['outline']) or not all(contains(ground['bounds'],*p) for p in s['outline']):raise ValueError('합류부·강변의 실제 형상이 지정 지면·구역 범위 밖입니다: '+s['identity'])
        area=s['outline'] if local else [point(data['frames'][s['frame_id']],p)[:2] for p in s['outline']]
        gid=s['ground_id'] if local else root(data,s['ground_id']);posed.append((s['identity'],gid,area))
        if not local:
            linked=sorted(key for key,g in data['grounds'].items() if g['kind']=='LINK' and root(data,key)==gid)
            if linked:raise ValueError('다른 기존 지면 연결이 참조하는 수계 지형은 명시적 공동 지원 전까지 변경하지 않습니다: '+s['identity']+' / '+', '.join(linked))
        for identity,other_gid,other in protected:
            if gid==other_gid and overlap(area,other)>1e-7:raise ValueError('수계의 실제 하상·강변이 보호 대상과 충돌합니다: '+s['identity']+' / '+identity)
        if not local:
            from building_creator.core.vegetation import plant_radius
            for plant_gid,settings in data.get('vegetation',{}).items():
                if root(data,plant_gid)!=gid:continue
                frame=data['frames'][settings['frame_id']]
                for kind,rows in settings.get('frozen_points',{}).items():
                    for row in rows:
                        p=point(frame,row[:3])
                        if polygon_distance(*p[:2],area)<plant_radius(kind,row[3]):raise ValueError('수계가 기존 식생과 충돌합니다. 식생은 자동 이동·삭제하지 않습니다: '+s['identity']+' / '+(str(row[6]) if len(row)>6 else kind+' '+str(row[:2])))
    for i,(identity,gid,area) in enumerate(posed):
        for other,other_gid,other_area in posed[i+1:]:
            if gid==other_gid and overlap(area,other_area)>1e-7:raise ValueError('수계 합류·접근 영역이 겹칩니다: '+identity+' / '+other)


def report(data):
    """Observational completeness details; partial authoring is not a pass."""
    incoming={nid:[] for nid in data.get('water_nodes',{})};outgoing={nid:[] for nid in incoming}
    for eid,e in sorted(data.get('water_edges',{}).items()):incoming[e['target_id']].append(eid);outgoing[e['source_id']].append(eid)
    outlets=sorted(nid for nid,n in data.get('water_nodes',{}).items() if n['role']=='OUTLET')
    incomplete=sorted(nid for nid,n in data.get('water_nodes',{}).items() if (n['role']!='SOURCE' and not incoming[nid]) or (n['role']!='OUTLET' and not outgoing[nid]))
    return {'outlet_ids':outlets,'incomplete_node_ids':incomplete,'junction_ids':sorted(nid for nid,v in incoming.items() if len(v)==2),'drop_edge_ids':sorted(eid for eid,e in data.get('water_edges',{}).items() if e['kind']=='DROP'),'connections':{nid:{'incoming':incoming[nid],'outgoing':outgoing[nid]} for nid in sorted(incoming)}}
