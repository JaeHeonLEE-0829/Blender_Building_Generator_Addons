"""Explicit joins across a parcel cut; the parcels/edges remain authoritative."""
import math

VERSION = '1.1.0'
ENVIRONMENT_VERSION = '1.26.0'


def joins(fence):
    from building_creator.core.fence_topology import KEY
    return fence.get('extensions', {}).get(KEY, {}).get('joins', {})


def plane(data, fence, point_id):
    """Interior half-plane of the actual omitted cut edge, never its inset."""
    from building_creator.core.fences import ordered_edges
    from building_creator.core.regions import area
    p = data['parcels'][fence['parcel_id']]
    index = p['point_ids'].index(point_id)
    edges = ordered_edges(p, fence)
    adjacent = (index - 1, index)
    omitted = [i % len(edges) for i in adjacent if edges[i][1]['omitted']]
    if len(omitted) != 1:
        raise ValueError('담장 절단 접합은 활성 외곽과 생략 경계가 하나씩 필요합니다: '+fence['fence_id']+' / '+point_id)
    i = omitted[0]
    return {'a': p['polygon'][i], 'b': p['polygon'][(i+1) % len(edges)],
            'sign': 1 if area(p['polygon']) > 0 else -1}


def distance(clip, p):
    a, b = clip['a'], clip['b']
    return clip['sign']*((b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0]))


def clip_polygon(polygon, clip):
    result = []
    for a, b in zip(polygon, polygon[1:]+polygon[:1]):
        da, db = distance(clip, a), distance(clip, b)
        if da >= 0:
            result.append(list(a))
        if (da < 0) != (db < 0):
            t = da/(da-db)
            result.append([a[k]+t*(b[k]-a[k]) for k in range(len(a))])
    # A vertex exactly on the plane can be produced by two adjacent edges.
    clean = []
    for p in result:
        if not clean or math.dist(p, clean[-1]) > 1e-10:
            clean.append(p)
    if len(clean) > 1 and math.dist(clean[0], clean[-1]) <= 1e-10:
        clean.pop()
    return clean


def endpoint(data, fence, point_id, ring):
    """Intersect an active offset edge with the raw cut, on either side alike."""
    from building_creator.core.fences import ordered_edges
    p = data['parcels'][fence['parcel_id']]
    i = p['point_ids'].index(point_id)
    edges = ordered_edges(p, fence)
    active = [j % len(edges) for j in (i-1, i) if not edges[j][1]['omitted']]
    if len(active) != 1:
        raise ValueError('담장 절단 접합의 외곽 경계가 모호합니다: '+point_id)
    j = active[0]
    a, b = p['polygon'][j], p['polygon'][(j+1) % len(edges)]
    from building_creator.core.regions import area
    sign = 1 if area(p['polygon']) > 0 else -1
    length = math.dist(a, b); u = [(b[k]-a[k])/length for k in (0, 1)]
    base = [a[0]-sign*u[1]*edges[j][1]['inset'], a[1]+sign*u[0]*edges[j][1]['inset']]
    clip = plane(data, fence, point_id); c, d = clip['a'], clip['b']; v = [d[k]-c[k] for k in (0, 1)]
    den = u[0]*v[1]-u[1]*v[0]
    if abs(den) < 1e-8:
        raise ValueError('담장 절단선과 외곽이 평행하거나 퇴화했습니다: '+point_id)
    t = ((c[0]-base[0])*v[1]-(c[1]-base[1])*v[0])/den
    return [base[k]+t*u[k] for k in (0, 1)]


def create(before, desired, results, originals):
    """Pair only the two explicit result endpoints of one old active edge."""
    from building_creator.core.fences import ordered_edges
    from building_creator.core.fence_topology import KEY
    from building_creator.core.regions import on
    candidates = {}
    for fid, fence in results.items():
        p = desired['parcels'][fence['parcel_id']]; edges = ordered_edges(p, fence)
        for i, (point_id, q) in enumerate(zip(p['point_ids'], p['polygon'])):
            active = [(eid, e) for eid, e in (edges[i-1], edges[i]) if not e['omitted']]
            if len(active) != 1:
                continue
            matches = [s for s in originals if not s[2]['omitted'] and on(s[3], s[4], q)
                       and math.dist(q, s[3]) > 1e-7 and math.dist(q, s[4]) > 1e-7]
            if len(matches) != 1:
                continue
            source, source_edge, _, _, _ = matches[0]
            candidates.setdefault((source, source_edge), []).append((fid, point_id, active[0][0], q))
    paired = []
    for (source, source_edge), rows in candidates.items():
        remaining = list(rows)
        while remaining:
            row = remaining.pop(0)
            others = [v for v in remaining if math.dist(row[3], v[3]) <= 1e-7]
            if not others:
                continue  # An old authored open endpoint is not a new join.
            if len(others) != 1:
                raise ValueError('담장 절단 접합의 양쪽 필지가 모호합니다: '+source_edge)
            other = others[0]; remaining.remove(other)
            if row[0] == other[0]:
                raise ValueError('같은 담장에 되접힌 절단 접합입니다: '+row[0])
            for a, b in ((row, other), (other, row)):
                value = results[a[0]].setdefault('extensions', {}).setdefault(KEY, {})
                value.update(version=VERSION)
                value.setdefault('joins', {})[a[1]] = {'other_fence_id': b[0], 'other_point_id': b[1],
                    'edge_id': a[2], 'other_edge_id': b[2], 'source_fence_id': source, 'source_edge_id': source_edge}
            paired.append({'fence_ids': [row[0], other[0]], 'point_ids': [row[1], other[1]],
                           'source_fence_id': source, 'source_edge_id': source_edge})
    return paired


def validate(data):
    from building_creator.core.fences import offset_ring, ordered_edges
    from building_creator.core.fence_topology import FIELDS
    from building_creator.core.values import validate_id
    for fid, fence in data.get('fences', {}).items():
        for point_id, join in joins(fence).items():
            validate_id(point_id, 'ppt')
            for key,prefix in (('other_fence_id','fenc'),('other_point_id','ppt'),('edge_id','fed'),('other_edge_id','fed'),('source_fence_id','fenc'),('source_edge_id','fed')):validate_id(join[key],prefix)
            other = data['fences'].get(join['other_fence_id'])
            back = joins(other).get(join['other_point_id']) if other else None
            if not other or not back or back['other_fence_id'] != fid or back['other_point_id'] != point_id:
                raise ValueError('담장 절단 접합의 반대쪽 참조가 끊어졌습니다: '+fid+' / '+point_id)
            if any(other[k] != fence[k] for k in FIELDS):
                raise ValueError('담장 절단 접합의 소유자·프레임·지면·구역이 다릅니다: '+fid)
            for key in ('source_fence_id', 'source_edge_id'):
                if join[key] != back[key]:
                    raise ValueError('담장 절단 접합의 원본 대응이 다릅니다: '+fid)
            if join['edge_id'] != back['other_edge_id'] or join['other_edge_id'] != back['edge_id']:
                raise ValueError('담장 절단 접합의 경계 대응이 다릅니다: '+fid)
            p = data['parcels'][fence['parcel_id']]; op = data['parcels'][other['parcel_id']]
            if point_id not in p['point_ids'] or join['other_point_id'] not in op['point_ids'] or join['edge_id'] not in fence['edges'] or point_id not in fence['edges'][join['edge_id']]['points'] or fence['edges'][join['edge_id']]['omitted']:
                raise ValueError('담장 절단 접합의 실제 경계점·활성 구간이 끊어졌습니다: '+fid+' / '+point_id)
            a = offset_ring(p, fence)[0][p['point_ids'].index(point_id)]
            b = offset_ring(op, other)[0][op['point_ids'].index(join['other_point_id'])]
            if math.dist(a, b) > 1e-7:
                raise ValueError('담장 절단 접합 위치가 다릅니다: '+fid+' / '+other['fence_id'])
            e = fence['edges'][join['edge_id']]; oe = other['edges'][join['other_edge_id']]
            if any(e[k] != oe[k] for k in ('height', 'kit', 'material', 'mode', 'inset', 'omitted')):
                raise ValueError('담장 절단 접합은 양쪽의 높이·키트·재질·이격이 같아야 합니다: '+fid)
            ca = plane(data, fence, point_id); cb = plane(data, other, join['other_point_id'])
            ua=[ca['sign']*(ca['b'][k]-ca['a'][k]) for k in (0,1)]
            ub=[cb['sign']*(cb['b'][k]-cb['a'][k]) for k in (0,1)]
            if sum(ua[k]*ub[k] for k in (0,1))>=0:
                raise ValueError('담장 절단 접합이 같은 쪽에 중복됩니다: '+fid)


def blocked(fences):
    return [(fid, sorted({v['other_fence_id'] for v in joins(f).values()}))
            for fid, f in fences.items() if joins(f)]


def support_envelope(data, fence, part, point_id):
    """Both halves use the union of already measured support, never new soil."""
    from building_creator.core.fence_topology import KEY
    from building_creator.core.values import stable_id
    join = joins(fence)[point_id]
    other = data.get('fences', {}).get(join['other_fence_id'])
    if not other:
        return None  # A proposal is still assembling the two result records.
    edge = other['edges'][join['other_edge_id']]
    key = stable_id('fpart', edge.get('identity_fence_id', other['fence_id']), ('corner', join['other_point_id']))
    key = other.get('extensions', {}).get(KEY, {}).get('routes', {}).get(key, {}).get('part_id', key)
    a = fence.get('samples', {}).get(part['part_id'])
    b = other.get('samples', {}).get(key)
    if a is None or b is None:
        return None
    return [min(*a, *b), max(*a, *b)]
