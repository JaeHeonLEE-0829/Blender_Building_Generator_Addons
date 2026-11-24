"""Boundary topology on plain polygons; no scene or identity allocation here."""
import math
from building_creator.core.regions import EPS,area,on,cross,meet,overlap,validate_polygon


def coverage(original,results):
    """Check full area coverage, containment and disjoint interiors independently."""
    for p in results:validate_polygon(p)
    expected=sum(abs(area(p)) for p in original)
    if abs(sum(abs(area(p)) for p in results)-expected)>EPS:
        raise ValueError('분할·병합 면적이 원본 영역을 빠짐없이 덮지 않습니다.')
    for i,p in enumerate(results):
        if abs(abs(area(p))-sum(overlap(p,q) for q in original))>EPS:
            raise ValueError('결과 경계가 원본 영역 밖이거나 구멍을 만듭니다.')
        if any(overlap(p,q)>EPS for q in results[i+1:]):
            raise ValueError('분할 결과의 내부가 중첩됩니다.')


def cut_points(cut):
    if not isinstance(cut,(list,tuple)) or len(cut)!=2 or any(not isinstance(p,(list,tuple)) or len(p)!=2 or any(type(v) not in (int,float) or not math.isfinite(v) for v in p) for p in cut):
        raise ValueError('분할선은 경계 위 월드 XY 두 점 [[x,y],[x,y]]입니다.')
    return [list(p) for p in cut]

def split(poly,cut):
    """A selected interior chord, with both endpoints on the boundary, yields two rings."""
    validate_polygon(poly)
    a,b=cut_points(cut)
    if math.dist(a,b)<.01:raise ValueError('분할선 길이는 1cm 이상이어야 합니다.')
    edges=list(zip(poly,poly[1:]+poly[:1]))
    if not all(any(on(x,y,p) for x,y in edges) for p in (a,b)):
        raise ValueError('분할선의 양 끝점을 필지 경계 위에 지정하세요.')
    for x,y in edges:
        if abs(cross(a,b,x))<=EPS and abs(cross(a,b,y))<=EPS:
            axis=max(range(2),key=lambda i:abs(b[i]-a[i]))
            if min(max(a[axis],b[axis]),max(x[axis],y[axis]))-max(min(a[axis],b[axis]),min(x[axis],y[axis]))>EPS:
                raise ValueError('분할선이 기존 경계를 따라 겹칩니다.')
        if meet(a,b,x,y) and not (on(x,y,a) or on(x,y,b)):
            raise ValueError('분할선이 중간 경계를 다시 만납니다. 내부의 단일 선분을 지정하세요.')
        for p in (x,y):
            if on(a,b,p) and math.dist(p,a)>EPS and math.dist(p,b)>EPS:
                raise ValueError('분할선이 중간 경계 점에 접촉합니다.')
    ring=[]
    for x,y in edges:
        ring.append(list(x))
        inside=[p for p in (a,b) if on(x,y,p) and min(math.dist(p,x),math.dist(p,y))>EPS]
        ring.extend(sorted(inside,key=lambda p:math.dist(x,p)))
    ia=next(i for i,p in enumerate(ring) if math.dist(p,a)<=EPS)
    ib=next(i for i,p in enumerate(ring) if math.dist(p,b)<=EPS)
    if ia>ib:ia,ib=ib,ia
    # The child containing the first original boundary vertex retains the parcel ID.
    results=[ring[ib:]+ring[:ia+1],ring[ia:ib+1]]
    coverage([poly],results)
    return results


def merge(a,b):
    """Cancel shared subedges and require one nonbranching, hole-free boundary."""
    validate_polygon(a);validate_polygon(b)
    if overlap(a,b)>EPS:raise ValueError('병합 필지의 내부가 이미 중첩됩니다.')
    nodes=[]
    def node(p):
        for i,q in enumerate(nodes):
            if math.dist(p,q)<=EPS:return i
        nodes.append(list(p));return len(nodes)-1
    edges=[];shared=0
    for poly in (a,b):
        p=poly if area(poly)>0 else list(reversed(poly))
        for x,y in zip(p,p[1:]+p[:1]):
            pts=sorted([q for q in a+b if on(x,y,q)]+[x,y],key=lambda q:math.dist(x,q))
            ids=[]
            for q in pts:
                k=node(q)
                if not ids or ids[-1]!=k:ids.append(k)
            for u,v in zip(ids,ids[1:]):
                if (v,u) in edges:edges.remove((v,u));shared+=math.dist(nodes[u],nodes[v])
                elif (u,v) in edges:raise ValueError('중복된 병합 경계입니다.')
                else:edges.append((u,v))
    if shared<.01:raise ValueError('길이 1cm 이상의 실제 공유 경계가 필요합니다. 떨어진 필지·점 접촉은 병합할 수 없습니다.')
    outgoing={};incoming={}
    for u,v in edges:
        if u in outgoing or v in incoming:raise ValueError('병합 경계가 분기·점 접촉하는 잘못된 다각형입니다.')
        outgoing[u]=v;incoming[v]=u
    if not edges or set(outgoing)!=set(incoming):raise ValueError('병합 경계가 닫히지 않습니다.')
    start=edges[0][0];order=[];current=start
    while current not in order:
        order.append(current);current=outgoing[current]
    if current!=start or len(order)!=len(edges):raise ValueError('구멍 또는 분리된 영역을 만드는 병합입니다.')
    result=[nodes[i] for i in order];coverage([a,b],[result])
    return result
