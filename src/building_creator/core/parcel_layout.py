"""Deterministic weighted choice and bounded poses, independent of issued IDs."""
import math
from building_creator.core.values import digest,seed_for
from building_creator.core.regions import area,triangles
from building_creator.core.road_frontage import KEY as FRONTAGE,SUPPORTED as FRONTAGE_VERSIONS,resolve as resolve_frontage
from building_creator.core.environment import segment_distance

KEY='org.buildingcreator.parcel_layout'
VERSION='1.0.0'

def polygon_key(poly):
    rings=[]
    for p in (poly,list(reversed(poly))):
        rings.extend(p[i:]+p[:i] for i in range(len(p)))
    return min(rings)

def random_key(parcel):return digest(polygon_key(parcel['polygon']))

def choose(presets,seed,key):
    values=sorted(presets,key=lambda p:p['key'])
    if not values or any(type(p['weight']) not in (int,float) or not math.isfinite(p['weight']) or p['weight']<0 for p in values):raise ValueError('가중치는 유한한 0 이상이며 합계는 0보다 커야 합니다.')
    total=sum(p['weight'] for p in values)
    if not math.isfinite(total) or total<=0:raise ValueError('가중치 합계는 유한한 0보다 큰 값이어야 합니다.')
    value=seed_for(seed,'parcel-layout',key)/2**64*total
    for p in values:
        value-=p['weight']
        if value<0:return p
    return next(p for p in reversed(values) if p['weight']>0)

def centroid(poly):
    a=area(poly);terms=[(p,q,p[0]*q[1]-q[0]*p[1]) for p,q in zip(poly,poly[1:]+poly[:1])]
    return [sum((p[i]+q[i])*v for p,q,v in terms)/(6*a) for i in (0,1)]

def poses(d,parcel,shape,seed):
    poly=parcel['polygon'];key=random_key(parcel);front=parcel.get('extensions',{}).get(FRONTAGE)
    if front is not None:
        if not isinstance(front,dict) or front.get('version') not in FRONTAGE_VERSIONS:raise ValueError('지원하지 않는 도로 전면 기록입니다. 자동 추측하지 않습니다.')
        road=d['roads'].get(front['road_id'])
        segment=resolve_frontage(road,front)+1
        if any(road.get(k)!=parcel.get(k) for k in ('ground_id','frame_id','owner_id')):raise ValueError('도로 전면의 지면·소유자·좌표계가 다릅니다.')
        if not 1<=segment<len(road['points']):raise ValueError('도로 전면 구간이 범위 밖입니다.')
        entry=front['entry'];direction=entry['direction']
        if abs(math.hypot(*direction)-1)>1e-6:raise ValueError('도로 전면 진입 방향이 잘못됐습니다.')
        if min(segment_distance(*entry['front'],a,b)[0] for a,b in zip(poly,poly[1:]+poly[:1]))>1e-6:raise ValueError('필지 경계가 전면 기록 이후 변경됐습니다. 전면을 명시적으로 다시 확인하세요.')
        yaws=[math.atan2(direction[1],direction[0])-shape.get('angle',0)-shape.get('front',-math.pi/2)]
    elif 'org.buildingcreator.water_frontage' in parcel.get('extensions',{}):
        from building_creator.core.water_frontage import validate_reference,KEY as WATER_FRONTAGE
        validate_reference(d,parcel);direction=parcel['extensions'][WATER_FRONTAGE]['entry']['direction']
        yaws=[math.atan2(direction[1],direction[0])-shape.get('angle',0)-shape.get('front',-math.pi/2)]
    else:
        yaws=sorted([i*math.pi/2-shape.get('angle',0) for i in range(4)],key=lambda x:seed_for(seed,key,'yaw',x))
    center=centroid(poly);points=[center]
    points.extend(centroid(t) for t in sorted(triangles(poly),key=lambda t:-abs(area(t))))
    xs=[p[0] for p in poly];ys=[p[1] for p in poly]
    points.extend([[min(xs)+(max(xs)-min(xs))*i/6,min(ys)+(max(ys)-min(ys))*j/6] for i in range(1,6) for j in range(1,6)])
    unique={tuple(p):p for p in points};points=[center]+sorted((p for p in unique.values() if p!=center),key=lambda p:seed_for(seed,key,'pose',p))
    return [(p,yaw) for p in points for yaw in yaws]

def hull(points):
    p=sorted(set(tuple(v[:2]) for v in points))
    if len(p)<3:raise ValueError('실제 건물 형상을 검증할 수 없습니다.')
    def cross(a,b,c):return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    def half(p):
        r=[]
        for v in p:
            while len(r)>1 and cross(r[-2],r[-1],v)<=0:r.pop()
            r.append(v)
        return r
    return [list(v) for v in half(p)[:-1]+half(list(reversed(p)))[:-1]]

def envelope(plan):
    from building_creator.core.semantic.spatial import transform_point,clearance_bounds
    points=[]
    for e in plan.components:
        p=e.payload;c,g=p['component'],p['geometry']
        if g.get('visible',True) and g['kind']=='MESH':points.extend(transform_point(v,c['transform']) for v in g['vertices'])
        for clear in c.get('clearances',[]):
            low,high=clearance_bounds(c,clear)
            points.extend([[x,y,0] for x in (low[0],high[0]) for y in (low[1],high[1])])
    return hull(points)

def placed(poly,xy,yaw):
    c,s=math.cos(yaw),math.sin(yaw)
    return [[xy[0]+c*x-s*y,xy[1]+s*x+c*y] for x,y in poly]
