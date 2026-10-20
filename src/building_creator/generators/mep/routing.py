"""Deterministic Manhattan visibility routing with explicit ports/pins and obstacles."""
import heapq
import itertools
import math


def blocked(a, b, obstacles, padding=0):
    for obstacle in obstacles:
        low,high=obstacle
        enter, leave = 0., 1.
        for i in range(3):
            lo, hi = low[i]-padding, high[i]+padding
            if abs(b[i]-a[i]) < 1e-10:
                if not lo < a[i] < hi:
                    enter, leave = 1., 0.
                    break
            else:
                t0, t1 = sorted(((lo-a[i])/(b[i]-a[i]), (hi-a[i])/(b[i]-a[i])))
                enter, leave = max(enter,t0), min(leave,t1)
        if enter < leave and leave > 0 and enter < 1:
            if not hasattr(obstacle,'intersects') or obstacle.intersects(a,b,padding):
                return True
    return False


def route(start, end, obstacles=(), pins=(), clearance=.05):
    def segment(a, b):
        a, b = tuple(a), tuple(b)
        # Fast axis permutations avoid constructing a grid for ordinary risers.
        for axes in itertools.permutations(range(3)):
            points = [a]
            for axis in axes:
                p = list(points[-1]); p[axis] = b[axis]
                if tuple(p) != points[-1]:
                    points.append(tuple(p))
            if all(not blocked(p,q,obstacles,clearance) for p,q in zip(points,points[1:])):
                return points
        coordinates = [sorted({a[i],b[i]} | {v[i]+sign*(clearance+.001)
                      for low, high in obstacles for v,sign in ((low,-1),(high,1))}) for i in range(3)]
        if math.prod(map(len, coordinates)) > 100000:
            raise ValueError('Routing grid exceeds budget; add route pins')
        origin = tuple(coordinates[i].index(a[i]) for i in range(3))
        goal = tuple(coordinates[i].index(b[i]) for i in range(3))
        queue, costs, parent = [(0., origin)], {origin:0.}, {}
        while queue:
            distance, node = heapq.heappop(queue)
            if distance != costs[node]:
                continue
            if node == goal:
                path = [node]
                while path[-1] != origin:
                    path.append(parent[path[-1]])
                return [tuple(coordinates[i][p[i]] for i in range(3)) for p in reversed(path)]
            p = tuple(coordinates[i][node[i]] for i in range(3))
            for axis in range(3):
                for delta in (-1,1):
                    nxt = list(node); nxt[axis] += delta
                    if not 0 <= nxt[axis] < len(coordinates[axis]):
                        continue
                    nxt = tuple(nxt); q = tuple(coordinates[i][nxt[i]] for i in range(3))
                    cost = distance + abs(q[axis]-p[axis])
                    if cost < costs.get(nxt,math.inf) and not blocked(p,q,obstacles,clearance):
                        costs[nxt] = cost; parent[nxt] = node
                        heapq.heappush(queue,(cost,nxt))
        raise ValueError('No clearance-safe MEP route')
    result = []
    waypoints = [start,*pins,end]
    for a,b in zip(waypoints,waypoints[1:]):
        part = segment(a,b)
        result.extend(part if not result else part[1:])
    return result
