"""Intersection rings of existing simple polygons, preserving boundary vertices.

No triangulation is used to invent a new outline. Split the two directed
boundaries at actual intersections, retain their interior pieces, then trace
the resulting rings. Captured surface clipping is a separate operation.
"""
import math
from building_creator.core.regions import EPS,area,on,cross,overlap,validate_polygon


def contains(poly,p):
    if any(on(a,b,p) for a,b in zip(poly,poly[1:]+poly[:1])):return True
    inside=False
    for a,b in zip(poly,poly[1:]+poly[:1]):
        if (a[1]>p[1])!=(b[1]>p[1]) and p[0]<a[0]+(p[1]-a[1])*(b[0]-a[0])/(b[1]-a[1]):inside=not inside
    return inside


def intersection(a,b):
    validate_polygon(a);validate_polygon(b)
    expected=overlap(a,b)
    if expected<=EPS:return []
    first=[list(v) for v in (a if area(a)>0 else a[::-1])]
    second=[list(v) for v in (b if area(b)>0 else b[::-1])]
    nodes=[]
    def node(p):
        for i,q in enumerate(nodes):
            if math.dist(p,q)<=EPS:return i
        nodes.append(list(p));return len(nodes)-1
    # Original source coordinates win when an intersection coincides with an
    # existing vertex under the same geometry EPS used by the parcel model.
    for p in first+second:node(p)
    edges=set()
    for poly,other in ((first,second),(second,first)):
        for p,q in zip(poly,poly[1:]+poly[:1]):
            points=[p,q]+[v for v in other if on(p,q,v)]
            dx,dy=q[0]-p[0],q[1]-p[1]
            for x,y in zip(other,other[1:]+other[:1]):
                ex,ey=y[0]-x[0],y[1]-x[1];den=dx*ey-dy*ex
                if den==0:continue
                t=((x[0]-p[0])*ey-(x[1]-p[1])*ex)/den
                u=((x[0]-p[0])*dy-(x[1]-p[1])*dx)/den
                if 0<=t<=1 and 0<=u<=1:points.append([p[0]+t*dx,p[1]+t*dy])
            ordered=[]
            for v in sorted(points,key=lambda v:(v[0]-p[0])*dx+(v[1]-p[1])*dy):
                key=node(v)
                if not ordered or ordered[-1]!=key:ordered.append(key)
            for start,end in zip(ordered,ordered[1:]):
                x,y=nodes[start],nodes[end]
                if not contains(other,[(x[0]+y[0])/2,(x[1]+y[1])/2]):continue
                if (end,start) in edges:edges.remove((end,start))
                else:edges.add((start,end))
    outgoing={};incoming={}
    for start,end in sorted(edges):
        if start in outgoing or end in incoming:raise ValueError('마당 절단 결과가 점 접촉·분기합니다. 단순 경계로 대응할 수 없습니다.')
        outgoing[start]=end;incoming[end]=start
    if set(outgoing)!=set(incoming):raise ValueError('마당 절단 결과의 경계가 닫히지 않습니다.')
    remaining=set(outgoing);result=[]
    while remaining:
        start=min(remaining,key=lambda i:tuple(nodes[i]));order=[];current=start
        while current not in order:
            if current not in remaining:raise ValueError('마당 절단 경계가 다른 결과와 잘못 연결됐습니다.')
            order.append(current);remaining.remove(current);current=outgoing[current]
        if current!=start:raise ValueError('마당 절단 경계가 자기 접촉합니다.')
        ring=[nodes[i] for i in order]
        # Only redundant new clipping vertices may disappear; original yard
        # vertices remain so their stable IDs can follow the exact boundary.
        changed=True
        while changed and len(ring)>3:
            changed=False
            for i,p in enumerate(ring):
                x,y=ring[i-1],ring[(i+1)%len(ring)]
                if not any(math.dist(p,v)<=EPS for v in first) and on(x,y,p):
                    ring.pop(i);changed=True;break
        if area(ring)<=0:raise ValueError('마당 절단이 구멍·역방향 경계를 만듭니다.')
        validate_polygon(ring);result.append(ring)
    if abs(sum(abs(area(v)) for v in result)-expected)>EPS:raise ValueError('마당 절단 결과가 원래 교집합 면적을 빠짐없이 덮지 않습니다.')
    for i,ring in enumerate(result):
        amount=abs(area(ring))
        if abs(overlap(ring,a)-amount)>EPS or abs(overlap(ring,b)-amount)>EPS or any(overlap(ring,v)>EPS for v in result[i+1:]):raise ValueError('마당 절단 결과가 범위 밖이거나 내부 중첩입니다.')
    return sorted(result,key=lambda v:tuple(tuple(p) for p in v))
