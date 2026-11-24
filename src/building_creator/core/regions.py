"""Simple polygons and explicit shared point topology. Plain values only."""
import math
from building_creator.core.values import validate_id,stable_id
from building_creator.core.frames import point

VERSION='1.4.0'
EPS=1e-7

def polygon(region):
    if 'polygon' in region:return region['polygon']
    a,b,c,d=region['bounds'];return [[a,b],[c,b],[c,d],[a,d]]

def cross(a,b,c):return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
def area(p):return sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(p,p[1:]+p[:1]))/2
def on(a,b,p):return abs(cross(a,b,p))<=EPS and all(min(a[i],b[i])-EPS<=p[i]<=max(a[i],b[i])+EPS for i in (0,1))
def meet(a,b,c,d):
    x,y,z,w=cross(a,b,c),cross(a,b,d),cross(c,d,a),cross(c,d,b)
    opposite=lambda p,q:(p>EPS and q<-EPS) or (p<-EPS and q>EPS)
    return (opposite(x,y) and opposite(z,w)) or any((on(a,b,c),on(a,b,d),on(c,d,a),on(c,d,b)))

def validate_polygon(p,*,max_points=128):
    if not 3<=len(p)<=max_points or any(len(v)!=2 or any(type(x) not in (int,float) or not math.isfinite(x) for x in v) for v in p):raise ValueError('경계는 유한한 XY 점3–'+str(max_points)+'개입니다.')
    if abs(area(p))<.01:raise ValueError('퇴화한 구역 경계입니다.')
    edges=list(zip(p,p[1:]+p[:1]))
    for i,(a,b) in enumerate(edges):
        if math.dist(a,b)<.01:raise ValueError('경계 점 간격은 1cm 이상이어야 합니다.')
        c=p[(i+2)%len(p)]
        if abs(cross(a,b,c))<EPS and (on(a,b,c) or on(b,c,a)):raise ValueError('되접히는 퇴화 경계입니다.')
        for j,(c,d) in enumerate(edges):
            if j>i+1 and (i,j)!=(0,len(p)-1) and meet(a,b,c,d):raise ValueError('자기 교차·접촉하는 구역 경계입니다.')

def world(d,rid,pid):
    r=d['regions'][rid];p=r['polygon'][r['point_ids'].index(pid)]
    return point(d['frames'][r['frame_id']],[*p,0])[:2]

def cluster(d,member):
    result={tuple(member)}
    while True:
        before=len(result)
        for j in d.get('region_junctions',{}).values():
            members={tuple(m) for m in j['members']}
            if members & result:result.update(members)
        if len(result)==before:return result

def promote(d,rid):
    r=d['regions'][rid]
    if 'polygon' not in r:
        r['polygon']=polygon(r);r['point_ids']=[stable_id('rpt',rid,str(i)) for i in range(4)]

def validate(document):
    from building_creator.core.environment import bounds_of,contains
    d=document.data;seen=set()
    for rid,r in d['regions'].items():
        if 'polygon' not in r:continue
        if d['version'] not in (VERSION,'1.5.0','1.6.0','1.7.0','1.8.0','1.9.0','1.10.0','1.11.0','1.12.0','1.13.0','1.14.0','1.15.0','1.16.0','1.17.0','1.18.0','1.19.0','1.20.0','1.21.0','1.22.0','1.23.0','1.24.0','1.25.0','1.26.0','1.27.0','1.28.0','1.29.0','1.30.0','1.31.0','1.32.0','1.33.0','1.34.0','1.35.0','1.36.0','1.37.0','1.38.0','1.40.0','1.41.0','1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0') and not document._local:raise ValueError('다각형 경계에는 명시적인 Environment 1.4 전환이 필요합니다.')
        validate_polygon(r['polygon']);ids=r.get('point_ids',[])
        if len(ids)!=len(r['polygon']) or len(set(ids))!=len(ids):raise ValueError('경계 점 ID가 중복되었거나 누락됐습니다.')
        for pid in ids:
            validate_id(pid,'rpt')
            if pid in seen:raise ValueError('경계 점 ID는 구역별로 독립적이어야 합니다.')
            seen.add(pid)
        if list(bounds_of(r['polygon']))!=r['bounds']:raise ValueError('경계 다각형과 범위가 일치하지 않습니다.')
        ground=d['grounds'].get(r.get('ground_id'))
        if not ground or not all(contains(ground['bounds'],*p) for p in r['polygon']):raise ValueError('구역 경계가 지정 지면 범위 밖입니다. 새 바닥으로 대체하지 않습니다.')
    if document._local:return
    if d.get('region_junctions') and d['version'] not in (VERSION,'1.5.0','1.6.0','1.7.0','1.8.0','1.9.0','1.10.0','1.11.0','1.12.0','1.13.0','1.14.0','1.15.0','1.16.0','1.17.0','1.18.0','1.19.0','1.20.0','1.21.0','1.22.0','1.23.0','1.24.0','1.25.0','1.26.0','1.27.0','1.28.0','1.29.0','1.30.0','1.31.0','1.32.0','1.33.0','1.34.0','1.35.0','1.36.0','1.37.0','1.38.0','1.40.0','1.41.0','1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0'):raise ValueError('공유 경계 형식을 명시적으로 전환하세요.')
    for jid,j in d.get('region_junctions',{}).items():
        validate_id(jid,'rjn');members=j['members']
        if len(members)<2 or len({tuple(m) for m in members})!=len(members):raise ValueError('잘못된 공유 경계 참조입니다.')
        if len({m[0] for m in members})!=len(members):raise ValueError('같은 구역의 서로 다른 점을 공유할 수 없습니다.')
        coords=[]
        for rid,pid in members:
            r=d['regions'].get(rid)
            if not r or pid not in r.get('point_ids',[]):raise ValueError('공유 경계 점 참조가 끊어졌습니다.')
            coords.append(world(d,rid,pid))
        if any(math.dist(coords[0],p)>EPS for p in coords[1:]):raise ValueError('공유 경계의 좌표가 일치하지 않습니다. 연결된 구역을 함께 편집하세요.')

def triangles(p):
    order=list(range(len(p))) if area(p)>0 else list(reversed(range(len(p))))
    result=[]
    while len(order)>3:
        for i,b in enumerate(order):
            a,c=order[i-1],order[(i+1)%len(order)]
            if cross(p[a],p[b],p[c])<=EPS:continue
            if any(all(cross(x,y,p[k])>=-EPS for x,y in ((p[a],p[b]),(p[b],p[c]),(p[c],p[a]))) for k in order if k not in (a,b,c)):continue
            result.append([p[a],p[b],p[c]]);order.pop(i);break
        else:
            # Collinear inserted edge points can be dropped for area queries only.
            i=next((i for i,b in enumerate(order) if abs(cross(p[order[i-1]],p[b],p[order[(i+1)%len(order)]]))<=EPS),None)
            if i is None:raise ValueError('구역 면적을 검증할 수 없습니다.')
            order.pop(i)
    result.append([p[i] for i in order]);return result

def overlap(a,b):
    from building_creator.core.ground_surface import clip_halfplane,polygon_area
    total=0
    for x in triangles(a):
        for y in triangles(b):
            piece=x
            for v,w in zip(y,y[1:]+y[:1]):piece=clip_halfplane(piece,v,w)
            total+=polygon_area(piece)
    return total
