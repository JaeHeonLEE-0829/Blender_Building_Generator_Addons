"""How a free bridge landing closes against the side of the road it stands beside. No bpy.

A landing is stored as the centre of a square toe that trimming keeps clear of the
road. Arriving at an angle, that toe stands back from the curb and a square end leaves
a wedge of nothing between deck and road. The joint derived here runs the deck on to
the road's own edge instead: cut along the edge (round its bends too), at the road's
height all the way across, with rounded corners where the deck's edge turns into the
road's edge. Nothing is stored; everything follows from the bridge and road records.
"""
from __future__ import annotations

import math

from building_creator.core.bridges import free, known

MIN_SINE = 0.5        # the deck arrives at 30 degrees or more to the road
SIDEWALK = 0.15       # height of a sidewalk above its carriageway
COVER = 0.012         # a deck laid over the road's sidewalk lies this far above it
BELOW = 0.06          # masonry under a deck or corner reaches this far up into its slab


def sample(offsets, values, offset: float) -> float:
    """Value at a lateral offset, straight between the offsets a joint was worked out at."""
    if offset <= offsets[0]:
        return values[0]
    for (o0, v0), (o1, v1) in zip(zip(offsets, values), zip(offsets[1:], values[1:])):
        if offset <= o1:
            return v0 if o1 - o0 <= 1e-12 else v0 + (offset - o0) / (o1 - o0) * (v1 - v0)
    return values[-1]


def _curved(road: dict, road_id: str) -> set[int]:
    from building_creator.core.road_curves import curved
    from building_creator.core.roads import identities

    _point_ids, segment_ids = identities(road, road_id)
    return {i for i, sid in enumerate(segment_ids) if curved(road, sid)}


def _edge(points, left: float, distance: float, lift: float) -> list[list[float]]:
    """The road's centre line moved `distance` to one side, mitred at its bends."""
    normals = []
    for pa, pb in zip(points, points[1:]):
        run = math.dist(pa[:2], pb[:2]) or 1.0
        normals.append([-(pb[1] - pa[1]) / run * left, (pb[0] - pa[0]) / run * left])
    result = []
    for index, p in enumerate(points):
        before, after = normals[max(0, index - 1)], normals[min(index, len(normals) - 1)]
        mitre = 1.0 + before[0] * after[0] + before[1] * after[1]
        nx, ny = ((before[0] + after[0]) / mitre, (before[1] + after[1]) / mitre) if mitre > 0.3 else after
        result.append([p[0] + nx * distance, p[1] + ny * distance, p[2] + lift])
    return result


def _laid(data: dict, road_id: str, road: dict) -> list[list[float]]:
    """The road's centre line as it is laid: level through each junction, not straight between its recorded points."""
    from building_creator.core.road_junctions import laid

    try:
        return laid(data, road_id)['points']
    except (KeyError, ValueError):
        return road['points']


def _nearest(line, x: float, y: float) -> tuple[int, float]:
    """Where a line passes nearest to a point: (index of that stretch, height there)."""
    best = None
    for index, (a, b) in enumerate(zip(line, line[1:])):
        ex, ey = b[0] - a[0], b[1] - a[1]
        length2 = ex * ex + ey * ey
        t = 0.0 if length2 <= 1e-18 else max(0.0, min(1.0, ((x - a[0]) * ex + (y - a[1]) * ey) / length2))
        distance = math.hypot(x - a[0] - ex * t, y - a[1] - ey * t)
        if best is None or distance < best[0] - 1e-9:
            best = (distance, index, a[2] + (b[2] - a[2]) * t)
    return best[1], best[2]


def _room(line, index: int, x: float, y: float, turn: int) -> float:
    """How far a line runs on from a point on stretch `index` before it bends or changes grade."""
    a, b = line[index], line[index + 1]
    run = math.dist(a[:2], b[:2])
    v = [(b[0] - a[0]) / run, (b[1] - a[1]) / run]
    grade = (b[2] - a[2]) / run
    along = (x - a[0]) * v[0] + (y - a[1]) * v[1]
    room = run - along if turn > 0 else along
    k = index + turn
    while 0 <= k < len(line) - 1:
        c, d = line[k], line[k + 1]
        length = math.dist(c[:2], d[:2])
        if length > 1e-9:
            if ((d[0] - c[0]) * v[0] + (d[1] - c[1]) * v[1]) / length < 0.99995 or abs((d[2] - c[2]) / length - grade) > 0.002:
                break
            room += length
        k += turn
    return room


def _reach(edge, origin, direction):
    """First crossing of a line by a ray: (distance, segment index, point with height), else None."""
    best = None
    for index, (a, b) in enumerate(zip(edge, edge[1:])):
        ex, ey = b[0] - a[0], b[1] - a[1]
        det = direction[0] * ey - direction[1] * ex
        if abs(det) <= 1e-12:
            continue
        ax, ay = a[0] - origin[0], a[1] - origin[1]
        mu = (ax * ey - ay * ex) / det
        t = (ax * direction[1] - ay * direction[0]) / det
        if -1e-9 <= t <= 1.0 + 1e-9 and mu >= -0.15 and (best is None or mu < best[0]):
            best = (mu, index, [a[0] + ex * t, a[1] + ey * t, a[2] + (b[2] - a[2]) * t])
    return best


def _clear_along(data: dict, bridge: dict, origin, direction, limit: float, beside) -> float:
    """Free length from `origin` along `direction` before another bridge's deck line is in the way.

    Only a bridge that lands on this side of the road counts (`beside` tells of a point whether
    it is): one arriving from across the road stops at its own curb.
    """
    best = limit
    for bid, other in data.get('bridges', {}).items():
        if bid == bridge['bridge_id'] or not known(other) or len(other.get('points', ())) != 2:
            continue
        if any(other.get(k) != bridge.get(k) for k in ('ground_id', 'frame_id')):
            continue
        a, b = other['points']
        if not beside(min((a, b), key=lambda q: math.dist(q[:2], origin[:2]))):
            continue
        run = math.dist(a[:2], b[:2])
        if run <= 1e-9:
            continue
        ux, uy = (b[0] - a[0]) / run, (b[1] - a[1]) / run
        half = other['width'] / 2 + other['sidewalk']
        # In the other bridge's own axes: its deck line, run on 12 m past each landing.
        along = (origin[0] - a[0]) * ux + (origin[1] - a[1]) * uy
        across = (origin[0] - a[0]) * -uy + (origin[1] - a[1]) * ux
        d_along = direction[0] * ux + direction[1] * uy
        d_across = direction[0] * -uy + direction[1] * ux
        enter, leave = 0.0, limit
        for position, rate, low, high in ((along, d_along, -12.0, run + 12.0), (across, d_across, -half, half)):
            if abs(rate) <= 1e-12:
                if not low <= position <= high:
                    enter, leave = 1.0, 0.0
                continue
            first, second = (low - position) / rate, (high - position) / rate
            enter, leave = max(enter, min(first, second)), min(leave, max(first, second))
        if enter <= leave:
            best = min(best, enter)
    return best


def road_joint(data: dict, bridge: dict, end: int, *, neighbours: bool = True) -> dict | None:
    """The joint of landing `end` with the side of a road, else None.

    `offsets` are the lateral offsets (left of the bridge's direction is positive) the
    joint is worked out at: both edges of the deck, both edges of its carriageway and
    every bend of the road in between. Each cut lists, per offset, how far along the
    bridge's axis it lies from the landing (`extend`, in the bridge's own direction)
    and the height of the deck surface there (`z`). Between offsets it is straight.
    """
    if not free(bridge) or len(bridge.get('points', ())) != 2:
        return None
    a, b = bridge['points']
    length = math.dist(a[:2], b[:2])
    if length <= 1e-9:
        return None
    u = [(b[0] - a[0]) / length, (b[1] - a[1]) / length]
    n = [-u[1], u[0]]
    sign = 1.0 if end else -1.0
    w = [u[0] * sign, u[1] * sign]                     # out of the bridge, toward the road
    p = bridge['points'][end]
    carriage = bridge['width'] / 2
    walk = bridge['sidewalk']
    half = carriage + walk
    ramp = bridge['approach_length']

    best = None
    for rid, road in sorted(data.get('roads', {}).items()):
        if road.get('ground_id') != bridge['ground_id'] or road.get('frame_id') != bridge['frame_id']:
            continue
        r_carriage = road['width'] / 2
        r_walk = road.get('sidewalk', 0) or 0
        step = SIDEWALK if r_walk > 0 else 0.0
        laid = None
        for index, (pa, pb) in enumerate(zip(road['points'], road['points'][1:])):
            run = math.dist(pa[:2], pb[:2])
            if run <= 1e-9:
                continue
            v = [(pb[0] - pa[0]) / run, (pb[1] - pa[1]) / run]
            s0 = (p[0] - pa[0]) * v[0] + (p[1] - pa[1]) * v[1]
            across = (p[0] - pa[0]) * -v[1] + (p[1] - pa[1]) * v[0]
            # The stretch of road the landing stands beside (a bend may put its foot just past an end).
            if not -1.0 <= s0 <= run + 1.0 or abs(across) <= r_carriage:
                continue
            left = 1.0 if across > 0 else -1.0
            if w[0] * -v[1] * left + w[1] * v[0] * left > -MIN_SINE:
                continue
            # The landing stands at the road's level: the height its record gives here (what a
            # landing was given before junctions were looked at) or the height the road is laid at.
            recorded = pa[2] + (pb[2] - pa[2]) * max(0.0, min(1.0, s0 / run)) + step
            if abs(recorded - p[2]) > 0.02:
                laid = laid or _laid(data, rid, road)
                if abs(_nearest(laid, p[0], p[1])[1] + step - p[2]) > 0.02:
                    continue
            # The square toe was trimmed until its nearest corner stood at the road's edge.
            edge_line = _edge(road['points'], left, r_carriage + r_walk, 0.0)
            corners = [_reach(edge_line, [p[0] + n[0] * o, p[1] + n[1] * o], w) for o in (half, -half)]
            if any(hit is None for hit in corners):
                continue
            gap = min(hit[0] for hit in corners)
            if gap <= 0.7 and (best is None or gap < best[0]):
                best = (gap, rid, road, index, left, r_carriage, r_walk)
    if best is None:
        return None
    _gap, rid, road, anchor, left, r_carriage, r_walk = best
    r_half = r_carriage + r_walk
    over = bridge['kind'] == 'VEHICLE' and r_walk > 0   # the deck covers the road's sidewalk
    lift = (SIDEWALK if r_walk > 0 else 0.0) + (COVER if over else 0.0)
    raised = 0.0 if r_walk > 0 else (SIDEWALK if walk else 0.0)
    # Where the road's edges lie follows from its record; how high they lie, from the road as laid.
    laid = _laid(data, rid, road)
    outer = _edge(road['points'], left, r_half, 0.0)    # where the deck's own edges and rails stop
    lane = _edge(road['points'], left, r_carriage, 0.0)
    gutter = _edge(road['points'], left, r_carriage - 0.45, 0.0)
    laid_outer = _edge(laid, left, r_half, lift)
    laid_lane = _edge(laid, left, r_carriage, lift)
    laid_gutter = _edge(laid, left, r_carriage - 0.45, 0.01)
    curved = _curved(road, rid)

    def at(o: float, mu: float) -> list[float]:
        return [p[0] + n[0] * o + w[0] * mu, p[1] + n[1] * o + w[1] * mu]

    offsets = {-half, -carriage, carriage, half}
    for line in (laid_outer, laid_lane) if over else (laid_outer,):
        for vertex in line[1:-1]:
            o = (vertex[0] - p[0]) * n[0] + (vertex[1] - p[1]) * n[1]
            if -half + 0.05 < o < half - 0.05 and -0.15 <= (vertex[0] - p[0]) * w[0] + (vertex[1] - p[1]) * w[1] <= 40.0:
                offsets.add(o)
    offsets = sorted(offsets)

    def cut(line, laid_line, short: float) -> dict | None:
        hits = [_reach(line, at(o, 0.0), w) for o in offsets]
        if any(hit is None or hit[1] in curved or abs(hit[1] - anchor) > 2 for hit in hits):
            return None
        hits = [(mu, index, [x, y, _nearest(laid_line, x, y)[1]]) for mu, index, (x, y, _z) in hits]
        return {'extend': [sign * (hit[0] - short) for hit in hits], 'z': [hit[2][2] for hit in hits], 'hits': hits}

    edge = cut(outer, laid_outer, 0.0)
    cuts = [cut(outer, laid_outer, 0.0), cut(lane, laid_lane, 0.01)] if over else [cut(outer, laid_outer, 0.01)]
    if edge is None or any(c is None for c in cuts):
        return None
    base = length if end else 0.0

    def walk_lift(o: float, value: float) -> float:
        return value if walk and abs(o) > carriage + 1e-9 else 0.0

    def mu_edge(o: float) -> float:
        return sign * sample(offsets, edge['extend'], o)

    def top(o: float, mu: float) -> float:
        """Deck surface on the line at offset `o`, `mu` metres out from the toe face."""
        mu_x = mu_edge(o)
        z_edge = sample(offsets, edge['z'], o) + walk_lift(o, raised)
        if mu >= mu_x:
            return z_edge
        return z_edge + min(1.0, (mu_x - mu) / (mu_x + ramp)) * (bridge['deck_height'] + walk_lift(o, SIDEWALK) - z_edge)

    # Masonry tops out just inside the underside of the slab it carries: a twisted deck end is
    # nowhere a flat plane, and a top near the surface would break through it.
    depth = max(0.08, float(bridge.get('deck_thickness', 0.4)) - BELOW)
    # A roadway's corner may reach further along both edges, so that a sharp corner still turns wide.
    radius0, reach0 = (1.5, 4.0) if bridge['kind'] == 'VEHICLE' else (0.8, 1.2)
    side_a, side_b = road['points'][anchor], road['points'][anchor + 1]

    def beside(q) -> bool:
        return ((q[0] - side_a[0]) * -(side_b[1] - side_a[1]) + (q[1] - side_a[1]) * (side_b[0] - side_a[0])) * left > 0
    fillets: dict[int, dict | None] = {}
    supports: list[list[list[float]]] = []
    for side in (1, -1):
        fillets[side] = None
        o = side * half
        mu_x, _segment, corner = edge['hits'][-1 if side > 0 else 0]
        # The stretch of the laid edge the corner lies on: one grade from end to end.
        stretch = _nearest(laid_outer, corner[0], corner[1])[0]
        ea, eb = laid_outer[stretch], laid_outer[stretch + 1]
        run = math.dist(ea[:2], eb[:2])
        if run <= 1e-9:
            continue
        v = [(eb[0] - ea[0]) / run, (eb[1] - ea[1]) / run]
        grade = (eb[2] - ea[2]) / run
        # Along the road's edge the deck lies to one side of this corner; turn away from it.
        turn = 1 if (v[0] * n[0] + v[1] * n[1]) * side > 0 else -1
        e_r = [v[0] * turn, v[1] * turn]                # along the road's edge, away from the deck
        e_d = [-w[0], -w[1]]                            # along the deck's edge, away from the road
        phi = math.acos(max(-1.0, min(1.0, e_r[0] * e_d[0] + e_r[1] * e_d[1])))
        if not math.radians(12) <= phi <= math.radians(172):
            continue
        room = [reach0, _room(laid_outer, stretch, corner[0], corner[1], turn) - 0.05, (mu_x + ramp) * 0.9]
        if neighbours:
            room.append(_clear_along(data, bridge, corner, e_r, reach0 + 0.5, beside) - 0.05)
        radius = min(radius0, min(room) * math.tan(phi / 2))
        if radius < 0.4:
            continue
        d = radius / math.tan(phi / 2)
        z_x = corner[2] + walk_lift(o, raised)
        z_road = z_x + grade * turn * d
        z_deck = top(o, mu_x - d)
        # The corner's surface is the plane through the corner, the road's edge and the deck's edge.
        det = e_r[0] * e_d[1] - e_r[1] * e_d[0]
        slope_r, slope_d = (z_road - z_x) / d, (z_deck - z_x) / d
        gradient = [(slope_r * e_d[1] - slope_d * e_r[1]) / det, (e_r[0] * slope_d - e_d[0] * slope_r) / det]
        bisector = [e_r[0] + e_d[0], e_r[1] + e_d[1]]
        norm = math.hypot(*bisector)
        centre = [corner[k] + bisector[k] / norm * radius / math.sin(phi / 2) for k in (0, 1)]
        first = math.atan2(corner[1] + e_d[1] * d - centre[1], corner[0] + e_d[0] * d - centre[0])
        last = math.atan2(corner[1] + e_r[1] * d - centre[1], corner[0] + e_r[0] * d - centre[0])
        sweep = (last - first + math.pi) % math.tau - math.pi
        steps = max(2, math.ceil(abs(sweep) / math.radians(15)))
        fillet = {
            'radius': radius,
            'reach': d,
            'centre': centre,
            'corner': [corner[0], corner[1], z_x],
            'gradient': gradient,
            # From the deck's edge round to the road's edge.
            'directions': [[math.cos(first + sweep * i / steps), math.sin(first + sweep * i / steps)] for i in range(steps + 1)],
            'station': base + sign * (mu_x - d),
        }
        fillets[side] = fillet
        rim = [fillet_point(fillet, direction, 0.0) for direction in fillet['directions']]
        supports.append([[x, y, z - depth] for x, y, z in [fillet['corner']] + rim])

    # Masonry under the deck between its toe face and the road, reaching into the road's edge:
    # one block under each strip of the deck, so its top follows the deck's own twist.
    for o0, o1 in zip(offsets, offsets[1:]):
        block = [[*at(o, mu), top(o, mu) - depth] for o, mu in ((o1, mu_edge(o1) + 0.5), (o0, mu_edge(o0) + 0.5), (o0, 0.0), (o1, 0.0))]
        supports.append(block)

    ramp_quad = None
    if over:
        # The deck ends a sidewalk's height above the carriageway: a short ramp down into the gutter.
        inside = [o for o in offsets if -carriage - 1e-9 <= o <= carriage + 1e-9]
        high = [[*at(o, sign * sample(offsets, cuts[1]['extend'], o)), sample(offsets, cuts[1]['z'], o)] for o in inside]
        low = [_reach(gutter, at(o, 0.0), w) for o in inside]
        if all(hit is not None for hit in low):
            ramp_quad = high + [[hit[2][0], hit[2][1], _nearest(laid_gutter, hit[2][0], hit[2][1])[1]] for hit in reversed(low)]

    return {
        'road_id': rid,
        'end': end,
        'over': over,
        'raise': raised,
        'sidewalk': r_walk,
        'offsets': offsets,
        'edge': {'extend': edge['extend'], 'z': edge['z']},
        'sections': [{'extend': c['extend'], 'z': c['z']} for c in cuts],
        'fillets': fillets,
        'supports': supports,
        'ramp': ramp_quad,
        # The two ends of the mouth on the road's edge.
        'mouth': [list(edge['hits'][0][2][:2]), list(edge['hits'][-1][2][:2])],
    }


def fillet_point(fillet: dict, direction, inset: float) -> list[float]:
    """Point of a rounded corner on the arc moved `inset` metres into the paved side."""
    radius = fillet['radius'] + inset
    x = fillet['centre'][0] + direction[0] * radius
    y = fillet['centre'][1] + direction[1] * radius
    corner, gradient = fillet['corner'], fillet['gradient']
    return [x, y, corner[2] + gradient[0] * (x - corner[0]) + gradient[1] * (y - corner[1])]


def road_joints(data: dict, bridge: dict) -> list[dict | None]:
    """The road joint at each landing: [start, end]. A landing on another bridge's deck has none."""
    from building_creator.core.bridges import deck_joints

    if not free(bridge):
        return [None, None]
    on_deck = deck_joints(data, bridge)
    return [None if on_deck[end] is not None or in_junction(data, bridge['bridge_id'], end) else road_joint(data, bridge, end) for end in (0, 1)]


def in_junction(data: dict, bridge_id: str, end: int) -> bool:
    """A landing taken into a junction that has cut its road back ends square, as a mouth of that junction.

    The road's edge it would close against is no longer there: the junction paves that ground.
    """
    name = 'END' if end else 'START'
    for hub in data.get('connection_hubs', {}).values():
        ports = hub.get('ports', ())
        if any(p.get('trim') for p in ports) and any(
            p.get('target_kind') == 'BRIDGE' and p.get('target_id') == bridge_id and p.get('target_end') == name for p in ports
        ):
            return True
    return False


def signature(data: dict, bridge: dict) -> tuple:
    """What of a bridge's road joints depends on its neighbours: the size of each rounded corner."""
    result = []
    for joint in road_joints(data, bridge):
        if joint is None:
            result.append(None)
        else:
            result.append(tuple(None if joint['fillets'][side] is None else round(joint['fillets'][side]['radius'], 6) for side in (1, -1)))
    return tuple(result)
