"""Bounded deterministic planting on semantic surfaces or outside a footprint.

Inputs and outputs are copied domain values in building/world metres. No Blender
instances are constructed here; candidate indices supply stable placement slots.
"""
import math
import random

from building_creator.core.values import seed_for
from building_creator.generators.site.footprint import validate_polygon

MAX_CANDIDATES = 100_000
MAX_INSTANCES = 25_000


def _inside(point, polygon):
    x, y = point[:2]
    inside = False
    for a, b in zip(polygon, polygon[1:] + polygon[:1]):
        if (a[1] > y) != (b[1] > y):
            if x < (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) + a[0]:
                inside = not inside
    return inside


def _distance(point, a, b):
    delta = [b[i] - a[i] for i in (0, 1)]
    t = max(0, min(1, sum((point[i] - a[i]) * delta[i] for i in (0, 1)) /
                   sum(value * value for value in delta)))
    return math.hypot(*(point[i] - a[i] - t * delta[i] for i in (0, 1)))


def scatter(polygon, count, *, seed=0, surfaces=(), clearances=(),
            accepted_roles=('VEGETATION', 'SITE.PLANTING', 'LANDSCAPE'),
            radius=.55, height=2.45, spacing=1.2, setback=1.2, band_width=2.,
            candidate_budget=MAX_CANDIDATES, instance_budget=MAX_INSTANCES, pattern='SCATTER',side='ALL'):
    """Return positions, stable candidate slots, semantic IDs and audit metrics.

    Explicit surfaces are mappings with ``id``, ``role``, 2D ``polygon`` and
    optional ``elevation``. Only accepted roles scatter; an explicit list without
    eligible surfaces produces no output (never silently falls back). Clearance
    inputs are world-axis-aligned ``(minimum, maximum)`` boxes. Plant footprint
    radius and height conservatively expand these boxes during rejection.
    """
    footprint = validate_polygon(polygon)
    if pattern not in ('SCATTER','STREET'):
        raise ValueError('Unknown planting layout')
    if side not in ('ALL','FRONT','BACK','LEFT','RIGHT'):
        raise ValueError('Unknown planting side')
    if surfaces and side!='ALL':
        raise ValueError('가져온 식재 영역에서는 배치 방향을 전체로 설정하세요 / Explicit planting surfaces require ALL sides')
    for value, name, maximum in ((count, 'count', None),
                                 (candidate_budget, 'candidate_budget', MAX_CANDIDATES),
                                 (instance_budget, 'instance_budget', MAX_INSTANCES)):
        if type(value) is not int or value < 0 or (maximum is not None and value > maximum):
            raise ValueError('Invalid vegetation ' + name)
    for value in (radius, height, spacing, setback, band_width):
        if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            raise ValueError('Vegetation dimensions must be finite and nonnegative')
    boxes = []
    for bounds in clearances:
        if len(bounds) != 2 or any(len(p) != 3 or not all(math.isfinite(v) for v in p) for p in bounds):
            raise ValueError('Clearance requires finite world bounds')
        low, high = bounds
        if any(low[i] > high[i] for i in range(3)):
            raise ValueError('Clearance bounds are reversed')
        boxes.append(([low[0]-radius, low[1]-radius, low[2]-height],
                      [high[0]+radius, high[1]+radius, high[2]]))
    supplied = list(surfaces)
    regions = []
    identities = set()
    for surface in supplied:
        identity = surface['id']
        if not isinstance(identity, str) or not identity or identity in identities:
            raise ValueError('Semantic planting surfaces require unique IDs')
        identities.add(identity)
        points = validate_polygon(surface['polygon'])
        z = surface.get('elevation', 0.)
        if type(z) not in (int, float) or not math.isfinite(z):
            raise ValueError('Invalid planting elevation')
        if surface['role'] in accepted_roles:
            regions.append((identity, points, z))
    regions.sort(key=lambda item: item[0])
    edges = list(zip(footprint, footprint[1:] + footprint[:1]))
    boundary_edges=edges[:]
    if side!='ALL':
        a,b=edges[0]; angle=math.atan2(b[1]-a[1],b[0]-a[0])
        direction={'FRONT':-math.pi/2,'BACK':math.pi/2,'LEFT':math.pi,'RIGHT':0}[side]+angle
        normal=(math.cos(direction),math.sin(direction))
        extreme=max(sum(v*n for v,n in zip(point,normal)) for point in footprint)
        edges=[(a,b) for a,b in edges if all(abs(sum(v*n for v,n in zip(pt,normal))-extreme)<1e-6 for pt in (a,b))]
        if not edges:raise ValueError('No outer edge matches the selected planting side')
    lengths = [math.dist(a, b) for a, b in edges]
    perimeter = sum(lengths)
    positions, candidate_indices, surface_ids = [], [], []
    rejected = {'footprint': 0, 'surface': 0, 'clearance': 0, 'spacing': 0}
    cells = {}
    target = min(count, instance_budget)
    examined = 0
    rng = random.Random(seed_for(seed, 'vegetation.scatter'))
    street=[]
    if pattern=='STREET' and not supplied:
        pitch=max(spacing,radius*2+.2,.1)
        rows=min(1000,1+int(band_width/pitch))
        stations=[max(0,int(length/pitch)) for length in lengths]
        for row in range(rows):
            for station in range(min(MAX_CANDIDATES,max(stations,default=0))):
                for edge_index,n in enumerate(stations):
                    if station<n:
                        street.append((edge_index,(station+.5)/n,row*pitch))
                        if len(street)>=candidate_budget:
                            break
                if len(street)>=candidate_budget:
                    break
            if len(street)>=candidate_budget:
                break
    attempts=(min(candidate_budget,len(street)) if pattern=='STREET' and not supplied else candidate_budget)
    for index in range(attempts if not supplied or regions else 0):
        if len(positions) >= target:
            break
        examined += 1
        if regions:
            identity, points, z = regions[index % len(regions)]
            low = [min(p[i] for p in points) for i in (0, 1)]
            high = [max(p[i] for p in points) for i in (0, 1)]
            point = [rng.uniform(low[i], high[i]) for i in (0, 1)] + [z]
            if not _inside(point, points) or any(_distance(point, a, b) < radius
                    for a, b in zip(points, points[1:] + points[:1])):
                rejected['surface'] += 1
                continue
        else:
            identity = 'SITE.EXTERIOR'
            if pattern=='STREET':
                edge_index,t,band=street[index]
                offset=setback+radius+band
            else:
                distance = rng.random() * perimeter
                edge_index = 0
                while edge_index < len(edges)-1 and distance > lengths[edge_index]:
                    distance -= lengths[edge_index]
                    edge_index += 1
                t=distance/lengths[edge_index]
                offset=setback+radius+rng.random()*band_width
            a, b = edges[edge_index]
            length = lengths[edge_index]
            point = [a[0] + (b[0]-a[0])*t + (b[1]-a[1])/length*offset,
                     a[1] + (b[1]-a[1])*t - (b[0]-a[0])/length*offset, 0.]
        if _inside(point, footprint) or any(_distance(point, a, b) < radius for a, b in boundary_edges):
            rejected['footprint'] += 1
            continue
        if any(all(low[i] <= point[i] <= high[i] for i in range(3)) for low, high in boxes):
            rejected['clearance'] += 1
            continue
        cell = tuple(math.floor(value / spacing) for value in point[:2]) if spacing else None
        if spacing and any(math.dist(point, other) < spacing
                           for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                           for other in cells.get((cell[0]+dx, cell[1]+dy), ())):
            rejected['spacing'] += 1
            continue
        positions.append(point)
        candidate_indices.append(index)
        surface_ids.append(identity)
        if spacing:
            cells.setdefault(cell, []).append(point)
    warnings = []
    if count > instance_budget:
        warnings.append('VEGETATION.INSTANCE_BUDGET')
    if len(positions) < target:
        warnings.append('VEGETATION.INSUFFICIENT_CLEAR_SPACE')
    return {'positions': positions, 'candidate_indices': candidate_indices, 'surface_ids': surface_ids,
            'metrics': {'requested': count, 'candidate_budget': candidate_budget, 'examined': examined,
                        'instance_budget': instance_budget, 'accepted': len(positions), 'rejected': rejected},
            'warnings': warnings}
