"""Immutable curve support index; identical ordered triangle/edge arithmetic."""
from contextlib import contextmanager
from functools import lru_cache
import heapq,json,math,threading
from building_creator.core.values import canonical_json

_local=threading.local()


def key(road):
    from building_creator.core.road_curves import KEY,data
    value={k:road[k] for k in ('points','width','sidewalk','point_ids','segment_ids','_junction','_junctions') if k in road}
    curve=data(road)
    if curve:
        value['extensions']={KEY:{'version':curve['version'],'segments':{
            sid:{k:item[k] for k in ('point_ids','handle_start','handle_end')} for sid,item in curve['segments'].items()}}}
    return canonical_json(value)


def _tree(items):
    bounds=tuple(f(item[1][i] for item in items) for i,f in ((0,min),(1,min),(2,max),(3,max)))
    if len(items)<=8:return bounds,tuple(items),None,None
    axis=0 if bounds[2]-bounds[0]>=bounds[3]-bounds[1] else 1
    ordered=sorted(items,key=lambda x:(x[1][axis]+x[1][axis+2],x[0]));half=len(items)//2
    return bounds,None,_tree(ordered[:half]),_tree(ordered[half:])


@lru_cache(maxsize=256)
def profile(serialized):
    from building_creator.core.roads import bands
    values=[]
    for i,quad in enumerate(bands(json.loads(serialized))):
        q=tuple(tuple(p) for p in quad);x=[p[0] for p in q];y=[p[1] for p in q]
        # A conservative search envelope admits the original barycentric
        # tolerance; the actual acceptance expression remains unchanged.
        margin=3e-8*max(1,max(x)-min(x),max(y)-min(y))
        bounds=(min(x)-margin,min(y)-margin,max(x)+margin,max(y)+margin)
        triangles=[]
        for ids in ((0,1,2),(0,2,3)):
            a,b,c=[q[j] for j in ids];den=(b[1]-c[1])*(a[0]-c[0])+(c[0]-b[0])*(a[1]-c[1])
            if abs(den)>=1e-12:triangles.append((a,b,c,den))
        values.append((i,bounds,q,tuple(triangles)))
    return _tree(values) if values else None


@contextmanager
def support_session():
    """Scope an immutable id(road)->tree lookup to one synchronous batch call."""
    previous=getattr(_local,'support_cache',None)
    if previous is not None:
        yield previous
        return
    cache={}
    _local.support_cache=cache
    try:
        yield cache
    finally:
        _local.support_cache=None


def _tree_for_road(road):
    cache=getattr(_local,'support_cache',None)
    if cache is not None:
        rid=id(road)
        entry=cache.get(rid)
        if entry is not None and entry[0] is road:
            return entry[1]
        tree=profile(key(road))
        cache[rid]=(road,tree)
        return tree
    return profile(key(road))


def _inside(bounds,x,y):return bounds[0]<=x<=bounds[2] and bounds[1]<=y<=bounds[3]


def _candidates(node,x,y,out):
    bounds,items,left,right=node
    if not _inside(bounds,x,y):return
    if items is not None:
        out.extend(item for item in items if _inside(item[1],x,y))
    else:_candidates(left,x,y,out);_candidates(right,x,y,out)


def _lower(bounds,x,y):
    return math.hypot(max(bounds[0]-x,0,x-bounds[2]),max(bounds[1]-y,0,y-bounds[3]))


def support_from_tree(tree,x,y):
    if tree is None:return float('inf'),0.
    from building_creator.core.environment import segment_distance
    candidates=[];_candidates(tree,x,y,candidates)
    for item in sorted(candidates,key=lambda item:item[0]):
        for a,b,c,den in item[3]:
            u=((b[1]-c[1])*(x-c[0])+(c[0]-b[0])*(y-c[1]))/den;v=((c[1]-a[1])*(x-c[0])+(a[0]-c[0])*(y-c[1]))/den
            if min(u,v,1-u-v)>=-1e-8:return 0.,u*a[2]+v*b[2]+(1-u-v)*c[2]
    # Exact nearest edges, with original iteration-order tie breaking. Bounds
    # only remove candidates; no contact height or acceptance is approximated.
    nearest=(float('inf'),0.,float('inf'));heap=[(_lower(tree[0],x,y),0,tree)];order=0
    while heap:
        lower,_,node=heapq.heappop(heap)
        if math.isfinite(nearest[0]) and lower>nearest[0]+1e-12*max(1,nearest[0]):continue
        bounds,items,left,right=node
        if items is None:
            for child in (left,right):order+=1;heapq.heappush(heap,(_lower(child[0],x,y),order,child))
            continue
        for i,bounds,q,_ in items:
            if math.isfinite(nearest[0]) and _lower(bounds,x,y)>nearest[0]+1e-12*max(1,nearest[0]):continue
            for j,(a,b) in enumerate(zip(q,q[1:]+q[:1])):
                distance,t=segment_distance(x,y,a,b);rank=4*i+j
                if (distance,rank)<(nearest[0],nearest[2]):nearest=(distance,a[2]+t*(b[2]-a[2]),rank)
    return nearest[:2]


def support(road,x,y):
    return support_from_tree(_tree_for_road(road),x,y)
