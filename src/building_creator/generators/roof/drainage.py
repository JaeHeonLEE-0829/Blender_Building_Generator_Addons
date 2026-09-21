"""Deterministic downhill drainage evidence from roof surface samples."""
import math


def solve_drainage(vertices,edges,drains=(),overflow_height=.15):
    neighbors={i:[] for i in range(len(vertices))}
    for a,b in edges:
        neighbors[a].append(b); neighbors[b].append(a)
    downstream={}
    slopes={}
    for i,p in enumerate(vertices):
        lower=[j for j in neighbors[i] if vertices[j][2]<p[2]-1e-8]
        target=min(lower,key=lambda j:(vertices[j][2],j)) if lower else None
        downstream[i]=target
        slopes[i]=(p[2]-vertices[target][2])/max(math.dist(p[:2],vertices[target][:2]),1e-8) if target is not None else 0
    low=[i for i,target in downstream.items() if target is None]
    drains=set(drains)
    if not drains:
        drains=set(low)
    invalid=drains-set(range(len(vertices)))
    if invalid:
        raise ValueError('Drain reference outside roof surface')
    basins={}
    for start in neighbors:
        target=start
        while downstream[target] is not None:
            target=downstream[target]
        basins.setdefault(target,[]).append(start)
    return {'low_points':[vertices[i] for i in low], 'drain_candidates':[vertices[i] for i in sorted(drains)],
            'downstream':{str(i):j for i,j in downstream.items()},'slopes':{str(i):s for i,s in slopes.items()},
            'overflow_evidence':[{'basin':i,'level':vertices[i][2]+overflow_height,'unserved':i not in drains} for i in basins],
            'basins':{str(i):members for i,members in basins.items()}}
