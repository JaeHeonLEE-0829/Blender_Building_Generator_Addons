"""Finite float32 support contours for generated terrain. All inputs are local XY."""
import math
import struct

from building_creator.core.environment import bounds_of, intersects, polygon_distance, segment_distance
from building_creator.core.ground_surface import clip_halfplane, polygon_area
from building_creator.core.regions import area, meet, triangles, validate_polygon


def _binary32(value):
    return struct.unpack('>f', struct.pack('>f', value))[0]


def _axis_shift(value, direction):
    """Only shift an axis-aligned cut if native nearest rounding loses support."""
    rounded = _binary32(round(value, 10))
    if (rounded - value) * direction >= 0:
        return 0.
    bits = struct.unpack('>I', struct.pack('>f', rounded))[0]
    if rounded == 0:
        bits = 1 if direction > 0 else 0x80000001
    else:
        bits += 1 if rounded * direction > 0 else -1
    outer = struct.unpack('>f', struct.pack('>I', bits))[0]
    # The partition welds plan XY at ten decimal places. At very small local
    # coordinates this decimal grid is coarser than binary32.
    if (_binary32(round(outer, 10)) - value) * direction < 0:
        outer += direction * 1e-10
    return (outer - value) * direction


def _edges(points):
    return zip(points, points[1:] + points[:1])


def support_contour(polygon):
    """Intersect adjacent offset edge lines, keeping the input winding and order."""
    orientation = 1 if area(polygon) > 0 else -1
    extents = [max(abs(p[i]) for p in polygon) for i in (0, 1)]
    # A subdivision point can round independently of the two edge endpoints.
    # Bound each coordinate by a full local ULP, including a binade crossing.
    ulps = [max(2.**-149, 2.**(math.frexp(v)[1] - 24)) + 1e-10 for v in extents]
    normals = []
    shifts = []
    for a, b in _edges(polygon):
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy)
        nx, ny = orientation * dy / length, -orientation * dx / length
        normals.append((nx, ny))
        if dx == 0 or dy == 0:
            axis = 0 if dx == 0 else 1
            shift = _axis_shift(a[axis], (nx, ny)[axis])
        else:
            shift = abs(nx) * ulps[0] + abs(ny) * ulps[1]
        shifts.append(shift)
    if not any(shifts):
        return polygon
    result = []
    for i, p in enumerate(polygon):
        (ax, ay), (bx, by) = normals[i-1], normals[i]
        s, t = shifts[i-1], shifts[i]
        det = ax * by - ay * bx
        if abs(det) < 1e-12:
            if ax * bx + ay * by < 0 or s != t:
                raise ValueError('보호 대지의 퇴화 경계를 단정밀도로 실현할 수 없습니다.')
            dx, dy = ax * s, ay * s
        else:
            dx, dy = (s * by - ay * t) / det, (ax * t - s * bx) / det
        # Reject an acute miter if it would consume neighboring edge detail.
        if math.hypot(dx, dy) >= min(math.dist(p, polygon[i-1]), math.dist(p, polygon[(i+1) % len(polygon)])) / 2:
            raise ValueError('보호 대지의 모서리가 단정밀도 지지면보다 좁습니다.')
        result.append([p[0] + dx, p[1] + dy])
    validate_polygon(result)
    return result


def _added_faces(original, contour):
    # Unchanged edges (including tangential endpoint motion) add no area.
    # A touching road/site on such an edge keeps its original authority.
    for (a, b), (c, d) in zip(_edges(original), _edges(contour)):
        for face in ([a, b, d], [a, d, c]):
            u, v, w = face
            cross = (v[0]-u[0])*(w[1]-u[1]) - (v[1]-u[1])*(w[0]-u[0])
            if cross:
                yield face


def _overlaps(face, polygon):
    if not intersects(bounds_of(face), bounds_of(polygon)):
        return False
    # Work locally so shoelace cancellation at large world coordinates cannot
    # erase the narrow strip we are specifically checking.
    x, y = face[0]
    local = [[p[0]-x, p[1]-y] for p in face]
    other = [[p[0]-x, p[1]-y] for p in polygon]
    for tri in triangles(other):
        piece = local
        for a, b in _edges(tri):
            piece = clip_halfplane(piece, a, b)
        if polygon_area(piece) > 0:
            return True
    return False


def _road_contact(face, road):
    if road.get('surface_version', 1) >= 3:
        from building_creator.core.roads import bands
        return any(_overlaps(face, [p[:2] for p in band]) for band in bands(road))
    # Earlier road definitions protect capsules, including round end caps.
    radius = road['width'] / 2 + road.get('sidewalk', 0)
    for a, b in zip(road['points'], road['points'][1:]):
        if polygon_distance(*a[:2], face) < radius or polygon_distance(*b[:2], face) < radius:
            return True
        if any(segment_distance(*p, a, b)[0] < radius or meet(p, q, a, b) for p, q in _edges(face)):
            return True
    return False


def native_support_sites(sites, roads):
    contours = [support_contour(s['polygon']) for s in sites]
    result = []
    for i, (site, contour) in enumerate(zip(sites, contours)):
        if contour is site['polygon']:
            result.append(site)
            continue
        name = site.get('placement_id', str(site['polygon'][0]))
        for face in _added_faces(site['polygon'], contour):
            for j, other in enumerate(contours):
                if i != j and sites[j]['height'] != site['height'] and _overlaps(face, other):
                    neighbor = sites[j].get('placement_id', str(other[0]))
                    raise ValueError(f'인접한 보호 대지 사이에 단정밀도 지지면을 만들 공간이 없습니다. {name}, {neighbor}')
            for road in roads:
                if _road_contact(face, road):
                    identity = road.get('point_ids') or road['points'][0]
                    raise ValueError(f'보호 도로에 단정밀도 지지면이 침범합니다. {name}, {identity}')
        result.append({**site, 'polygon': contour})
    return result