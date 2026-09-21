"""Pure bounded MEP trunk/branch routing with actual deduplicated topology."""
import math

from building_creator.generators.mep.routing import route
from building_creator.core.values import digest


def _point(value):
    if not isinstance(value,(list,tuple)) or len(value)!=3 or any(
            type(x) not in (float,int) or not math.isfinite(x) for x in value):
        raise ValueError('MEP network points require three finite coordinates')
    return tuple(value)


def _on(point,a,b):
    direction=[b[i]-a[i] for i in range(3)]
    offset=[point[i]-a[i] for i in range(3)]
    length2=sum(v*v for v in direction)
    if length2==0:
        return math.dist(point,a)<=1e-9
    t=sum(offset[i]*direction[i] for i in range(3))/length2
    tolerance=1e-9/max(math.sqrt(length2),1e-9)
    return -tolerance<=t<=1+tolerance and math.dist(point,[a[i]+t*direction[i] for i in range(3)])<=1e-9


def _intersection(a,b,c,d):
    """Coincident closest points of nonparallel finite segments in three dimensions."""
    u=[b[i]-a[i] for i in range(3)]; v=[d[i]-c[i] for i in range(3)]
    w=[a[i]-c[i] for i in range(3)]
    dot=lambda x,y:sum(x[i]*y[i] for i in range(3))
    uu,vv,uv=dot(u,u),dot(v,v),dot(u,v)
    determinant=uu*vv-uv*uv
    if determinant<=1e-14*uu*vv:
        return None  # Collinear endpoints are already handled by splitting.
    uw,vw=dot(u,w),dot(v,w)
    first=(uv*vw-vv*uw)/determinant
    second=(uu*vw-uv*uw)/determinant
    if not 0<=first<=1 or not 0<=second<=1:
        return None
    p=tuple(a[i]+first*u[i] for i in range(3))
    q=tuple(c[i]+second*v[i] for i in range(3))
    if math.dist(p,q)>1e-9:
        return None
    # Reuse endpoint coordinates when intersections coincide within precision.
    return next((point for point in (a,b,c,d) if math.dist(point,p)<=1e-9),p)


def solve_network(start,end,*,junctions=(),branches=(),obstacles=(),clearance=.06,pins=(),router=None):
    """Route trunk through ordered junctions and branches from named junctions.

    ``pins`` influence the first trunk leg; branch ``pins`` influence that branch.
    Junction descriptions require ``id`` and ``position``. Branches require
    ``junction_id`` and ``end``, with optional ``id`` and ``pins``. Unnamed
    branches derive identity from their declarative contents, so input reordering
    cannot change topology. Coordinate intersections are explicit connections.
    Only nodes with at least three distinct neighbours are reported as junctions.
    """
    start,end=_point(start),_point(end)
    if start==end:
        raise ValueError('MEP trunk endpoints must differ')
    if type(clearance) not in (int,float) or not math.isfinite(clearance) or clearance<0:
        raise ValueError('Invalid MEP clearance')
    if len(junctions)>128 or len(branches)>256 or len(pins)>256 or len(obstacles)>2048:
        raise ValueError('MEP network input budget exceeded')
    named={}
    for junction in junctions:
        if not isinstance(junction,dict) or set(junction)!={'id','position'}:
            raise ValueError('Junction requires only id and position')
        identity=junction['id']
        if not isinstance(identity,str) or not identity or identity in named:
            raise ValueError('Duplicate or invalid junction ID')
        point=_point(junction['position'])
        if point in [start,end,*named.values()]:
            raise ValueError('Junction positions must be distinct interior trunk points')
        named[identity]=point
    trunk_pins=[_point(p) for p in pins]
    boxes=[]
    for low,high in obstacles:
        low,high=_point(low),_point(high)
        if any(low[i]>high[i] for i in range(3)):
            raise ValueError('Reversed route obstacle bounds')
        boxes.append((low,high))
    def route_leg(a,b,leg_pins):
        if router is None:
            return route(a,b,boxes,leg_pins,clearance)
        routed=[]
        for first,last in zip([a,*leg_pins],[*leg_pins,b]):
            part=[_point(point) for point in router(first,last)]
            if not part or part[0]!=first or part[-1]!=last:
                raise ValueError('Network router changed required endpoints')
            routed.extend(part if not routed else part[1:])
        return routed
    specs=[]
    identities=set()
    for branch in branches:
        if not isinstance(branch,dict) or set(branch)-{'id','junction_id','end','pins'} or not {'junction_id','end'}<=set(branch):
            raise ValueError('Invalid branch description')
        origin=branch['junction_id']
        if origin not in named:
            raise ValueError('Branch references missing junction')
        endpoint=_point(branch['end'])
        if endpoint==named[origin]:
            raise ValueError('Branch endpoint equals its junction')
        branch_pins=branch.get('pins',())
        if len(branch_pins)>256:
            raise ValueError('Branch pin budget exceeded')
        branch_pins=[_point(p) for p in branch_pins]
        identity=branch.get('id') or digest([origin,endpoint,branch_pins])[:24]
        if not isinstance(identity,str) or identity in identities:
            raise ValueError('Duplicate or invalid branch ID')
        identities.add(identity)
        specs.append((identity,origin,endpoint,branch_pins))
    trunk=[]
    waypoints=[start,*named.values(),end]
    for index,(a,b) in enumerate(zip(waypoints,waypoints[1:])):
        leg=route_leg(a,b,trunk_pins if index==0 else ())
        trunk.extend(leg if not trunk else leg[1:])
    paths=[{'id':'trunk','kind':'TRUNK','points':trunk}]
    for identity,origin,endpoint,branch_pins in sorted(specs):
        paths.append({'id':identity,'kind':'BRANCH','junction_id':origin,
                      'points':route_leg(named[origin],endpoint,branch_pins)})
    return graph_from_polylines(paths,declared_junctions=named)


def graph_from_polylines(polylines,*,declared_junctions=None):
    """Rebuild graph after adapter-independent endpoint stubs are added to paths.

    First path is the trunk, later paths are branches; each has a unique id,
    kind and points. Diagonal endpoint stubs are supported. Junction declarations
    annotate named points, while degree alone determines actual graph junctions.
    """
    if not polylines or len(polylines)>257:
        raise ValueError('Invalid network polyline budget')
    paths=[{**path,'points':[_point(p) for p in path['points']]} for path in polylines]
    if paths[0].get('kind')!='TRUNK' or any(p.get('kind')!='BRANCH' for p in paths[1:]):
        raise ValueError('Network requires one trunk followed by branch paths')
    if len({p['id'] for p in paths})!=len(paths) or any(len(p['points'])<2 for p in paths):
        raise ValueError('Network paths require distinct IDs and two points')
    named={key:_point(point) for key,point in (declared_junctions or {}).items()}
    start,end=paths[0]['points'][0],paths[0]['points'][-1]
    segments=[(a,b) for path in paths for a,b in zip(path['points'],path['points'][1:]) if a!=b]
    if len(segments)>2000:
        raise ValueError('MEP topology segment budget exceeded')
    points={tuple(p) for path in paths for p in path['points']}
    if any(point not in points for point in named.values()):
        raise ValueError('Named junction missing from routed polylines')
    # Split crossings as well as collinear overlaps before assigning edge IDs.
    for index,(a,b) in enumerate(segments):
        for c,d in segments[index+1:]:
            point=_intersection(a,b,c,d)
            if point is not None:
                points.add(point)
    if len(points)>10000:
        raise ValueError('MEP topology node budget exceeded')
    nodes=sorted(points); indices={p:i for i,p in enumerate(nodes)}
    path_edges=[]; edge_set=set()
    normalized=[]
    for path in paths:
        keys=[]; polyline=[]
        for a,b in zip(path['points'],path['points'][1:]):
            if a==b:
                continue
            split=sorted((p for p in nodes if _on(p,a,b)),key=lambda p:math.dist(a,p))
            polyline.extend(split if not polyline else split[1:])
            for first,second in zip(split,split[1:]):
                key=tuple(sorted((indices[first],indices[second])))
                edge_set.add(key); keys.append(key)
        path_edges.append(keys)
        normalized.append({**path,'points':[list(p) for p in polyline]})
    edges=sorted(edge_set); edge_indices={key:i for i,key in enumerate(edges)}
    neighbours={i:set() for i in range(len(nodes))}
    for a,b in edges:
        neighbours[a].add(b); neighbours[b].add(a)
    graph={'nodes':[list(p) for p in nodes],'edges':[list(e) for e in edges],
           'junctions':[i for i in range(len(nodes)) if len(neighbours[i])>=3],
           'declared_junctions':{identity:indices[point] for identity,point in named.items()},
           'trunk':[edge_indices[key] for key in path_edges[0]],
           'branches':{path['id']:[edge_indices[key] for key in keys]
                       for path,keys in zip(paths[1:],path_edges[1:])},
           'ports':[{'role':'SOURCE','node':indices[start]},{'role':'TARGET','node':indices[end]}]+
                   [{'role':'BRANCH_TARGET','branch_id':path['id'],'node':indices[path['points'][-1]]}
                    for path in paths[1:]]}
    return {'polylines':normalized,'graph':graph,
            'metrics':{'nodes':len(nodes),'edges':len(edges),'branches':len(paths)-1,
                       'junctions':len(graph['junctions'])}}
