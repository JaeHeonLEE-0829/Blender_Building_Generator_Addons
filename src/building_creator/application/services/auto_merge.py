"""Automatic intersection merging and flush road/bridge connection planner. No bpy."""
from __future__ import annotations

import math
import struct
from typing import Sequence


def _f32_xy(wx: float, wy: float) -> tuple[float, float]:
    return struct.unpack('ff', struct.pack('ff', float(wx), float(wy)))


def _f32(val: float) -> float:
    return float(struct.unpack('f', struct.pack('f', float(val)))[0])


def _clamp_grade_z(
    ax: float, ay: float, az: float, bx: float, by: float, bz: float, max_grade: float = 0.092
) -> float:
    dist = math.hypot(bx - ax, by - ay)
    if dist <= 1e-6:
        return az
    limit = dist * max_grade
    dz = bz - az
    if abs(dz) > limit:
        return az + math.copysign(limit, dz)
    return bz


def _clamp_junction_grade_z(
    cx: float, cy: float, cz: float, px: float, py: float, pz: float, extent: float, max_grade: float = 0.092
) -> float:
    """Clamp grade from the flat junction gate (`extent` away from center) so `sections()` stays <=10%."""
    gap = max(0.0, math.hypot(px - cx, py - cy) - extent)
    limit = gap * max_grade
    dz = pz - cz
    if abs(dz) > limit:
        return cz + math.copysign(limit, dz)
    return pz


def _is_veg_only_block(reasons: Sequence[str]) -> bool:
    if not reasons:
        return True
    for r in reasons:
        if '잠금·수동 수정 식생' in r:
            return False
        is_veg = '식생' in r and any(k in r for k in ('충돌', '침범', '보존할 수 없습니다'))
        if not is_veg:
            return False
    return True


def _miter_ok(pts: Sequence[Sequence[float]], min_denom: float = 0.30) -> bool:
    if len(pts) < 2:
        return False
    norms = []
    for a, b in zip(pts, pts[1:]):
        length = math.hypot(b[0] - a[0], b[1] - a[1])
        if length < 0.05:
            return False
        norms.append((-(b[1] - a[1]) / length, (b[0] - a[0]) / length))
    for i in range(len(pts)):
        a = norms[max(0, i - 1)]
        b = norms[min(i, len(norms) - 1)]
        nx, ny = a[0] + b[0], a[1] + b[1]
        denom = nx * b[0] + ny * b[1]
        if denom < min_denom:
            return False
    return True


def _seg_intersect_2d(
    a: Sequence[float], b: Sequence[float], c: Sequence[float], d: Sequence[float]
) -> tuple[float, float, float, float] | None:
    """Return `(t_ab, t_cd, ix, iy)` if segments `a->b` and `c->d` strictly cross."""
    abx, aby = b[0] - a[0], b[1] - a[1]
    cdx, cdy = d[0] - c[0], d[1] - c[1]
    den = abx * cdy - aby * cdx
    if abs(den) < 1e-9:
        return None
    acx, acy = c[0] - a[0], c[1] - a[1]
    t = (acx * cdy - acy * cdx) / den
    u = (acx * aby - acy * abx) / den
    if 0.0 < t < 1.0 and 0.0 < u < 1.0:
        return (t, u, a[0] + t * abx, a[1] + t * aby)
    return None


def _project_to_seg_2d(
    px: float, py: float, a: Sequence[float], b: Sequence[float]
) -> tuple[float, float, float, float]:
    """Return `(dist, t, qx, qy)` for orthogonal projection of `(px, py)` onto `a->b`."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    len2 = dx * dx + dy * dy
    if len2 <= 1e-12:
        return (math.hypot(px - a[0], py - a[1]), 0.0, float(a[0]), float(a[1]))
    t = max(0.0, min(1.0, ((px - a[0]) * dx + (py - a[1]) * dy) / len2))
    qx = a[0] + t * dx
    qy = a[1] + t * dy
    return (math.hypot(px - qx, py - qy), t, qx, qy)


def _junction_masks_for_road(data: dict, road_id: str) -> list[list[list[float]]]:
    from building_creator.core.road_junctions import shape as jshape

    masks = []
    for j in data.get('road_junctions', {}).values():
        if any(m.get('road_id') == road_id for m in j.get('members', ())):
            try:
                masks.append(jshape(data, j)[4])
            except Exception:
                pass
    return masks


def _dry_run_road(env, city, region_id: str, plan: dict, width: float, sidewalk: float) -> bool:
    """Validate candidate road plan through authoritative `commands.roads.propose` (ignoring pure veg)."""
    from building_creator.application.commands.roads import propose
    from building_creator.core.city import CityDocument

    town = city if (city is not None and not city.read_only) else CityDocument().edited(
        lambda d: d.update(version='1.2.0')
    )
    try:
        if plan['action'] == 'ADD':
            res = propose(
                env,
                town,
                plan['road_selection_id'],
                region_id,
                'ADD',
                position=list(plan['road_position']),
                insertion=plan['road_insertion'],
            )
        else:
            conn = None
            if plan['road_connection'] != 'NONE':
                conn = {
                    'kind': 'CROSS' if plan['road_connection'] == 'CROSS' else 'T',
                    'endpoint': 'START' if plan['road_connection'] == 'T_START' else 'END',
                    'road_id': plan['road_connect_target_id'],
                    'segment_id': plan['road_connect_segment_id'],
                    'height': float(plan['road_connect_height']),
                }
                if conn['kind'] == 'CROSS' and plan.get('segment_b_index'):
                    conn['segment_b_index'] = int(plan['segment_b_index'])
            res = propose(
                env,
                town,
                '',
                region_id,
                'CREATE',
                position=list(plan['road_position']),
                end_position=list(plan['road_end_position']),
                width=float(width),
                sidewalk=float(sidewalk),
                connection=conn,
                via_points=[list(p) for p in plan.get('road_via_points', ())] or None,
            )
        if not res['blocked']:
            return True
        return _is_veg_only_block(res.get('report', {}).get('reasons', ()))
    except Exception:
        return False


def _bridge_landing_snap_local(
    env, region: dict, frame: dict, physical_gid: str, pt_local: Sequence[float], half: float
) -> dict | None:
    """Find nearest bridge start/end landing in local frame if `pt_local` is within snap radius."""
    from building_creator.core.frames import point
    from building_creator.core.parcels import root

    best = None
    for bid, br in env.data.get('bridges', {}).items():
        if root(env.data, br['ground_id']) != physical_gid:
            continue
        br_pts = br.get('points', ())
        if len(br_pts) != 2:
            continue
        br_fr = env.data['frames'][br['frame_id']]
        p0_w = point(br_fr, br_pts[0])
        p1_w = point(br_fr, br_pts[1])
        l0 = point(frame, p0_w, inverse=True)
        l1 = point(frame, p1_w, inverse=True)
        span_len = math.hypot(l1[0] - l0[0], l1[1] - l0[1])
        if span_len < 1.0:
            continue
        snap_r = max(3.5, float(br.get('width', 2.0)) * 0.75 + half + 1.2)
        for end_idx, (ep, op) in enumerate(((l0, l1), (l1, l0))):
            d = math.hypot(pt_local[0] - ep[0], pt_local[1] - ep[1])
            if d <= snap_r and (best is None or d < best['dist']):
                ux = (ep[0] - op[0]) / span_len
                uy = (ep[1] - op[1]) / span_len
                best = {
                    'dist': d,
                    'bridge_id': bid,
                    'end_idx': end_idx,
                    'point': [float(ep[0]), float(ep[1]), float(ep[2])],
                    'outward': (ux, uy),
                    'width': float(br.get('width', 2.0)),
                }
    return best


def _build_bridge_flush_chain(
    snap: dict,
    other_local: list[float],
    half: float,
    sample_z,
    stub_scale: float = 1.0,
) -> list[list[float]] | None:
    """Build local XYZ polyline `[p0_flush, (p1_apron), ..., other]` exiting a bridge flush."""
    ep = snap['point']
    dx, dy = snap['outward']
    # Reject clicking directly backwards on top of the bridge deck
    to_other_dot = (other_local[0] - ep[0]) * dx + (other_local[1] - ep[1]) * dy
    if to_other_dot < -0.5:
        return None

    # 4cm flush gap outside bridge end face; road_z = ep[2] + 0.06 so soil bed equals ep[2]
    p0 = [ep[0] + dx * 0.04, ep[1] + dy * 0.04, ep[2] + 0.06]
    dist_o = math.hypot(other_local[0] - p0[0], other_local[1] - p0[1])
    if dist_o < 1.6:
        return None
    uox = (other_local[0] - p0[0]) / dist_o
    uoy = (other_local[1] - p0[1]) / dist_o
    sin_ang = abs(dx * uoy - dy * uox)
    cos_ang = dx * uox + dy * uoy

    if sin_ang <= 0.03 and cos_ang > 0.5:
        return [p0, list(other_local)]

    stub = max(1.4, (half + 0.55) * stub_scale)
    if dist_o <= stub + 0.7:
        # Short straight exit along bridge axis with smooth grade clamp
        end_xy = [p0[0] + dx * max(2.0, dist_o), p0[1] + dy * max(2.0, dist_o)]
        raw_end_z = sample_z(end_xy[0], end_xy[1]) + 0.06
        end_z = _clamp_grade_z(p0[0], p0[1], p0[2], end_xy[0], end_xy[1], raw_end_z, max_grade=0.14)
        return [p0, [end_xy[0], end_xy[1], end_z]]

    p1_xy = [p0[0] + dx * stub, p0[1] + dy * stub]
    # Smoothly interpolate & clamp p1 elevation so exiting a bridge onto a steep slope never drops like a cliff
    frac_1 = min(0.75, stub / max(dist_o, stub + 0.1))
    interp_1 = p0[2] + (other_local[2] - p0[2]) * frac_1
    raw_p1_z = sample_z(p1_xy[0], p1_xy[1]) + 0.06
    p1_z = _clamp_grade_z(p0[0], p0[1], p0[2], p1_xy[0], p1_xy[1], 0.65 * interp_1 + 0.35 * raw_p1_z, max_grade=0.14)
    p1 = [p1_xy[0], p1_xy[1], p1_z]

    chain = [p0, p1, list(other_local)]
    if _miter_ok(chain, min_denom=0.32):
        return chain

    # Smooth 45-degree shoulder intermediate point for sharp (>90 deg) turns off a bridge
    side = 1.0 if (dx * uoy - dy * uox) >= 0.0 else -1.0
    nx, ny = -dy * side, dx * side
    bx = (dx + nx) / math.sqrt(2.0)
    by = (dy + ny) / math.sqrt(2.0)
    turn_len = max(1.4, half + 0.6)
    p2_xy = [p1[0] + bx * turn_len, p1[1] + by * turn_len]
    frac_2 = min(0.88, (stub + turn_len) / max(dist_o, stub + turn_len + 0.1))
    interp_2 = p0[2] + (other_local[2] - p0[2]) * frac_2
    raw_p2_z = sample_z(p2_xy[0], p2_xy[1]) + 0.06
    p2_z = _clamp_grade_z(p1[0], p1[1], p1[2], p2_xy[0], p2_xy[1], 0.65 * interp_2 + 0.35 * raw_p2_z, max_grade=0.14)
    chain2 = [p0, p1, [p2_xy[0], p2_xy[1], p2_z], list(other_local)]
    if _miter_ok(chain2, min_denom=0.30):
        return chain2
    return None


def solve_freehand_road_endpoints(
    env,
    region_id: str,
    world_a: Sequence[float],
    world_b: Sequence[float],
    width: float,
    sidewalk: float,
) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    """Trim freehand road start/end off existing roads/sites/bridges so clicks never clip edges."""
    from building_creator.core.bridges import shape as bridge_shape
    from building_creator.core.environment import bounds_of, contains, polygon_distance, road_strips
    from building_creator.core.frames import point
    from building_creator.core.parcels import contains_polygon, root
    from building_creator.core.regions import overlap, polygon
    from building_creator.core.water_network import strip
    from building_creator.generators.bridges import SupportSurface

    region = env.data['regions'].get(region_id)
    if not region:
        return (
            (float(world_a[0]), float(world_a[1]), float(world_a[2])),
            (float(world_b[0]), float(world_b[1]), float(world_b[2])),
        )
    gid = region['ground_id']
    ground = env.data['grounds'].get(gid, {})
    if ground.get('kind') != 'TERRAIN':
        return (
            (float(world_a[0]), float(world_a[1]), float(world_a[2])),
            (float(world_b[0]), float(world_b[1]), float(world_b[2])),
        )

    frame = env.data['frames'][region['frame_id']]
    physical_gid = root(env.data, gid)
    cell_size = float(ground.get('cell_size', 2.0))
    half = max(0.5, float(width) * 0.5 + float(sidewalk))

    raw_la = point(frame, [float(world_a[0]), float(world_a[1]), 0.0], inverse=True)[:2]
    raw_lb = point(frame, [float(world_b[0]), float(world_b[1]), 0.0], inverse=True)[:2]
    raw_len = math.hypot(raw_lb[0] - raw_la[0], raw_lb[1] - raw_la[1])
    if raw_len < 2.1:
        return (
            (float(world_a[0]), float(world_a[1]), float(world_a[2])),
            (float(world_b[0]), float(world_b[1]), float(world_b[2])),
        )

    ux = (raw_lb[0] - raw_la[0]) / raw_len
    uy = (raw_lb[1] - raw_la[1]) / raw_len

    def _to_local_poly(rec, poly):
        if rec.get('frame_id') == region['frame_id']:
            return [p[:2] for p in poly]
        other_fr = env.data['frames'][rec['frame_id']]
        return [point(frame, point(other_fr, [p[0], p[1], 0.0]), inverse=True)[:2] for p in poly]

    obstacles: list[tuple[list[list[float]], float]] = []
    for r in env.data.get('roads', {}).values():
        if root(env.data, r['ground_id']) != physical_gid:
            continue
        extra = (3.05 + cell_size * 1.45) if r.get('surface_version', 1) < 3 else 0.20
        for sp in road_strips(r):
            obstacles.append((_to_local_poly(r, sp), extra))
    for s_rec in env.data.get('sites', {}).values():
        if root(env.data, s_rec['ground_id']) != physical_gid:
            continue
        obstacles.append((_to_local_poly(s_rec, s_rec['polygon']), 3.05 + cell_size * 0.75))
    for br in env.data.get('bridges', {}).values():
        if root(env.data, br['ground_id']) != physical_gid:
            continue
        bspec = bridge_shape(br)
        for poly in [bspec['footprint']] + [p['polygon'] for p in bspec['supports']]:
            obstacles.append((_to_local_poly(br, poly), 0.12))

    reg_poly = polygon(region)
    g_bounds = ground['bounds']

    def _probe_ok(d0: float, d1: float) -> bool:
        pa = [raw_la[0] + ux * d0, raw_la[1] + uy * d0]
        pb = [raw_la[0] + ux * d1, raw_la[1] + uy * d1]
        seg = strip(pa, pb, half)
        if not contains_polygon(reg_poly, seg) or not all(contains(g_bounds, *pt) for pt in seg):
            return False
        for obs_poly, extra in obstacles:
            test_seg = strip(pa, pb, half + extra) if extra > 0.0 else seg
            if overlap(test_seg, obs_poly) > 1e-8:
                return False
            if extra > 0.0 and any(polygon_distance(pt[0], pt[1], obs_poly) < extra for pt in seg):
                return False
        return True

    probe_span = min(1.5, raw_len * 0.35)
    trim_a = 0.0
    if not _probe_ok(0.0, probe_span):
        max_trim_a = min(10.0, raw_len - 2.2)
        cur = 0.25
        while cur <= max_trim_a + 1e-9:
            if _probe_ok(cur, min(raw_len, cur + probe_span)):
                trim_a = cur
                break
            cur = round(cur + 0.25, 4)

    trim_b = 0.0
    if not _probe_ok(max(trim_a, raw_len - probe_span), raw_len):
        max_trim_b = min(10.0, raw_len - trim_a - 2.2)
        cur = 0.25
        while cur <= max_trim_b + 1e-9:
            end_d = raw_len - cur
            if _probe_ok(max(trim_a, end_d - probe_span), end_d):
                trim_b = cur
                break
            cur = round(cur + 0.25, 4)

    if trim_a == 0.0 and trim_b == 0.0:
        return (
            (float(world_a[0]), float(world_a[1]), float(world_a[2])),
            (float(world_b[0]), float(world_b[1]), float(world_b[2])),
        )

    la = [raw_la[0] + ux * trim_a, raw_la[1] + uy * trim_a]
    lb = [raw_lb[0] - ux * trim_b, raw_lb[1] - uy * trim_b]
    surface = SupportSurface(env.data, gid, bounds_of([la, lb], max(4.0, half + 2.0)))
    za = float(surface.height(la[0], la[1])) + 0.06 if trim_a > 0.0 else float(world_a[2]) - float(frame['origin'][2])
    zb = float(surface.height(lb[0], lb[1])) + 0.06 if trim_b > 0.0 else float(world_b[2]) - float(frame['origin'][2])
    wa = point(frame, [la[0], la[1], za])
    wb = point(frame, [lb[0], lb[1], zb])
    return (
        (float(wa[0]), float(wa[1]), float(wa[2])),
        (float(wb[0]), float(wb[1]), float(wb[2])),
    )


def solve_road_plan(
    env,
    region_id: str,
    world_a: Sequence[float],
    world_b: Sequence[float],
    width: float,
    sidewalk: float,
    *,
    city=None,
) -> dict:
    """Resolve two viewport clicks into the best auto-merged road plan (EXTEND / CROSS / T / BRIDGE_LINK / CREATE)."""
    from building_creator.core.environment import bounds_of, polygon_distance
    from building_creator.core.frames import point
    from building_creator.core.parcels import root
    from building_creator.core.road_curves import curved
    from building_creator.core.roads import identities
    from building_creator.generators.bridges import SupportSurface
    from building_creator.generators.environment import raw_height

    region = env.data['regions'].get(region_id)
    fallback_plan = {
        'mode': 'CREATE',
        'label_ko': '새 도로 생성',
        'snap_point': None,
        'preview_points': [
            (float(world_a[0]), float(world_a[1]), float(world_a[2])),
            (float(world_b[0]), float(world_b[1]), float(world_b[2])),
        ],
        'action': 'CREATE',
        'road_selection_id': '',
        'road_insertion': 'END',
        'road_connection': 'NONE',
        'road_connect_target_id': '',
        'road_connect_segment_id': '',
        'road_connect_height': 0.06,
        'road_position': (float(world_a[0]), float(world_a[1]), float(world_a[2])),
        'road_end_position': (float(world_b[0]), float(world_b[1]), float(world_b[2])),
        'road_via_points': [],
        'segment_b_index': 0,
        'hub_anchors': [],
    }
    if not region:
        return fallback_plan

    gid = region['ground_id']
    ground = env.data['grounds'].get(gid, {})
    frame = env.data['frames'][region['frame_id']]
    physical_gid = root(env.data, gid)
    half = max(0.5, float(width) * 0.5 + float(sidewalk))

    la = list(point(frame, [float(world_a[0]), float(world_a[1]), float(world_a[2])], inverse=True))
    lb = list(point(frame, [float(world_b[0]), float(world_b[1]), float(world_b[2])], inverse=True))
    strokes = [st for st in env.data.get('strokes', ()) if st.get('ground_id') == gid]

    surface = None
    if ground.get('kind') == 'TERRAIN':
        try:
            surface = SupportSurface(env.data, gid, bounds_of([la[:2], lb[:2]], max(14.0, half + 8.0)))
        except Exception:
            surface = None

    def _sample_z(lx: float, ly: float) -> float:
        if surface is not None:
            try:
                return float(surface.height(lx, ly))
            except Exception:
                pass
        if ground.get('kind') == 'TERRAIN':
            return float(raw_height(ground, lx, ly, strokes))
        return float(la[2])

    def _to_world(local_pt: Sequence[float]) -> tuple[float, float, float]:
        wp = point(frame, [float(local_pt[0]), float(local_pt[1]), float(local_pt[2])])
        return (float(wp[0]), float(wp[1]), float(wp[2]))

    def _package_create(
        mode: str,
        label_ko: str,
        local_pts: list[list[float]],
        *,
        snap_local: Sequence[float] | None = None,
        road_connection: str = 'NONE',
        target_id: str = '',
        segment_id: str = '',
        connect_height_local: float = 0.0,
        segment_b_index: int = 0,
        hub_anchors_local: Sequence[Sequence[float]] = (),
    ) -> dict:
        wpts = [_to_world(p) for p in local_pts]
        return {
            'mode': mode,
            'label_ko': label_ko,
            'snap_point': _to_world(snap_local) if snap_local is not None else None,
            'preview_points': wpts,
            'action': 'CREATE',
            'road_selection_id': '',
            'road_insertion': 'END',
            'road_connection': road_connection,
            'road_connect_target_id': target_id,
            'road_connect_segment_id': segment_id,
            'road_connect_height': float(connect_height_local) + float(frame['origin'][2]),
            'road_position': wpts[0],
            'road_end_position': wpts[-1],
            'road_via_points': wpts[1:-1],
            'segment_b_index': int(segment_b_index),
            'hub_anchors': [_to_world(a) for a in hub_anchors_local],
        }

    # Index editable same-region roads & which roads are already in junctions
    linked_roads = {
        m['road_id']
        for j in env.data.get('road_junctions', {}).values()
        for m in j.get('members', ())
    }
    region_roads: list[tuple[str, dict, list[str], list[str]]] = []
    for rid, r in env.data.get('roads', {}).items():
        if r.get('ground_id') != gid or r.get('frame_id') != region['frame_id']:
            continue
        if r.get('region_id') and r.get('region_id') != region_id:
            continue
        if any(r.get(k) for k in ('locked', 'detached', 'user_modified', 'overrides')):
            continue
        if len(r.get('points', ())) < 2:
            continue
        pids, sids = identities(r, rid)
        region_roads.append((rid, r, pids, sids))

    # ── Priority 1: Seamless Road Endpoint Continuation (EXTEND) ──────────────
    best_ext = None
    for rid, r, _pids, _sids in region_roads:
        if rid in linked_roads:
            continue
        pts = r['points']
        r_half = float(r['width']) * 0.5 + float(r.get('sidewalk', 0.0))
        snap_r = max(2.6, r_half + half + 0.8)
        for ins, ep_idx, adj_idx in (('START', 0, 1), ('END', -1, -2)):
            ep = pts[ep_idx]
            adj = pts[adj_idx]
            elen = math.hypot(ep[0] - adj[0], ep[1] - adj[1])
            if elen < 0.05:
                continue
            oux, ouy = (ep[0] - adj[0]) / elen, (ep[1] - adj[1]) / elen
            for clicked, other in ((la, lb), (lb, la)):
                dist_ep = math.hypot(clicked[0] - ep[0], clicked[1] - ep[1])
                if dist_ep > snap_r:
                    continue
                dist_o = math.hypot(other[0] - ep[0], other[1] - ep[1])
                if dist_o < 2.0:
                    continue
                nux, nuy = (other[0] - ep[0]) / dist_o, (other[1] - ep[1]) / dist_o
                if oux * nux + ouy * nuy < -0.35:
                    continue
                if best_ext is None or dist_ep < best_ext[0]:
                    other_w = _to_world([other[0], other[1], _sample_z(other[0], other[1]) + 0.06])
                    cand_plan = {
                        'mode': 'EXTEND',
                        'label_ko': '기존 도로 끝에 자연스럽게 이어 그리기',
                        'snap_point': _to_world(ep),
                        'preview_points': [_to_world(ep), other_w],
                        'action': 'ADD',
                        'road_selection_id': rid,
                        'road_insertion': ins,
                        'road_connection': 'NONE',
                        'road_connect_target_id': '',
                        'road_connect_segment_id': '',
                        'road_connect_height': 0.06,
                        'road_position': other_w,
                        'road_end_position': other_w,
                        'road_via_points': [],
                        'segment_b_index': 0,
                    }
                    if _dry_run_road(env, city, region_id, cand_plan, width, sidewalk):
                        best_ext = (dist_ep, cand_plan)
    if best_ext is not None:
        return best_ext[1]

    # Pre-check bridge snaps on A and B (used both standalone and combined with T-junctions)
    br_snap_a = _bridge_landing_snap_local(env, region, frame, physical_gid, la, half)
    br_snap_b = _bridge_landing_snap_local(env, region, frame, physical_gid, lb, half)

    # ── Priority 2: Automatic 4-Way Cross-Intersection (CROSS) ────────────────
    if 0.5 <= float(width) <= 30.0 and 0.0 <= float(sidewalk) <= 5.0:
        best_cross = None
        for rid, r, _pids, sids in region_roads:
            if not (0.5 <= float(r['width']) <= 30.0 and 0.0 <= float(r.get('sidewalk', 0.0)) <= 5.0):
                continue
            hy = float(r['width']) * 0.5 + float(r.get('sidewalk', 0.0))
            jmasks = _junction_masks_for_road(env.data, rid)
            pts = r['points']
            for seg_i, (p, q) in enumerate(zip(pts, pts[1:])):
                sid = sids[seg_i]
                if curved(r, sid):
                    continue
                hit = _seg_intersect_2d(la, lb, p, q)
                if hit is None:
                    continue
                t_click, t_seg, ix, iy = hit
                # Only treat as a 4-way CROSS if BOTH clicked endpoints extend past the existing road's edge;
                # clicking on the road itself to start/end a branch should merge as a T-junction instead.
                if math.hypot(la[0] - ix, la[1] - iy) <= hy + 1.0 or math.hypot(lb[0] - ix, lb[1] - iy) <= hy + 1.0:
                    continue
                seg_len = math.hypot(q[0] - p[0], q[1] - p[1])
                margin = half + 1.15
                if seg_len < 2.0 * margin + 0.1:
                    continue
                # Clamp crossing point inside safe segment interior if near endpoint
                d_along = min(seg_len - margin, max(margin, t_seg * seg_len))
                t_clamped = d_along / seg_len
                cx = p[0] + t_clamped * (q[0] - p[0])
                cy = p[1] + t_clamped * (q[1] - p[1])
                cz = p[2] + t_clamped * (q[2] - p[2])
                if any(polygon_distance(cx, cy, mk) < half + 1.15 for mk in jmasks):
                    continue

                ux = (q[0] - p[0]) / seg_len
                uy = (q[1] - p[1]) / seg_len
                vx, vy = -uy, ux
                if (lb[0] - la[0]) * vx + (lb[1] - la[1]) * vy < 0.0:
                    vx, vy = -vx, -vy

                stem = max(hy + 1.5, 2.8)
                d_in = max(stem, -((la[0] - cx) * vx + (la[1] - cy) * vy))
                d_out = max(stem, (lb[0] - cx) * vx + (lb[1] - cy) * vy)

                click_len = math.hypot(lb[0] - la[0], lb[1] - la[1])
                cux, cuy = (lb[0] - la[0]) / click_len, (lb[1] - la[1]) / click_len
                nearly_perp = abs(cux * ux + cuy * uy) <= 0.32

                p_in_xy = [cx - vx * stem, cy - vy * stem]
                p_out_xy = [cx + vx * stem, cy + vy * stem]
                p_in_z = _clamp_junction_grade_z(cx, cy, cz, p_in_xy[0], p_in_xy[1], _sample_z(*p_in_xy) + 0.06, hy)
                p_out_z = _clamp_junction_grade_z(cx, cy, cz, p_out_xy[0], p_out_xy[1], _sample_z(*p_out_xy) + 0.06, hy)

                candidates_cross: list[tuple[list[list[float]], int]] = []
                if not nearly_perp and math.hypot(la[0] - p_in_xy[0], la[1] - p_in_xy[1]) >= 1.5 and math.hypot(lb[0] - p_out_xy[0], lb[1] - p_out_xy[1]) >= 1.5:
                    az = _clamp_grade_z(p_in_xy[0], p_in_xy[1], p_in_z, la[0], la[1], _sample_z(la[0], la[1]) + 0.06)
                    bz = _clamp_grade_z(p_out_xy[0], p_out_xy[1], p_out_z, lb[0], lb[1], _sample_z(lb[0], lb[1]) + 0.06)
                    poly4 = [[la[0], la[1], az], [p_in_xy[0], p_in_xy[1], p_in_z], [p_out_xy[0], p_out_xy[1], p_out_z], [lb[0], lb[1], bz]]
                    if _miter_ok(poly4):
                        candidates_cross.append((poly4, 1))
                # Always also offer clean straight orthogonal 2-point crossing
                s_xy = [cx - vx * d_in, cy - vy * d_in]
                e_xy = [cx + vx * d_out, cy + vy * d_out]
                sz = _clamp_junction_grade_z(cx, cy, cz, s_xy[0], s_xy[1], _sample_z(*s_xy) + 0.06, hy)
                ez = _clamp_junction_grade_z(cx, cy, cz, e_xy[0], e_xy[1], _sample_z(*e_xy) + 0.06, hy)
                candidates_cross.append(([[s_xy[0], s_xy[1], sz], [e_xy[0], e_xy[1], ez]], 0))

                for lpts, seg_b_idx in candidates_cross:
                    cand = _package_create(
                        'CROSS',
                        '십자(+) 교차로 자동 합치기',
                        lpts,
                        snap_local=[cx, cy, cz],
                        road_connection='CROSS',
                        target_id=rid,
                        segment_id=sid,
                        connect_height_local=cz,
                        segment_b_index=seg_b_idx,
                    )
                    if _dry_run_road(env, city, region_id, cand, width, sidewalk):
                        score = abs(t_click - 0.5)
                        if best_cross is None or score < best_cross[0]:
                            best_cross = (score, cand)
                        break
        if best_cross is not None:
            return best_cross[1]

    # ── Priority 3: Automatic 3-Way T-Junction (T_START / T_END) ──────────────
    if 0.5 <= float(width) <= 30.0 and 0.0 <= float(sidewalk) <= 5.0:
        best_t = None
        for end_tag, clicked, other, other_br_snap in (
            ('T_START', la, lb, br_snap_b),
            ('T_END', lb, la, br_snap_a),
        ):
            for rid, r, _pids, sids in region_roads:
                if not (0.5 <= float(r['width']) <= 30.0 and 0.0 <= float(r.get('sidewalk', 0.0)) <= 5.0):
                    continue
                hy = float(r['width']) * 0.5 + float(r.get('sidewalk', 0.0))
                snap_r = max(2.8, hy + half + 1.5)
                jmasks = _junction_masks_for_road(env.data, rid)
                pts = r['points']
                for seg_i, (p, q) in enumerate(zip(pts, pts[1:])):
                    sid = sids[seg_i]
                    if curved(r, sid):
                        continue
                    dist_seg, t_raw, _qx, _qy = _project_to_seg_2d(clicked[0], clicked[1], p, q)
                    if dist_seg > snap_r:
                        continue
                    seg_len = math.hypot(q[0] - p[0], q[1] - p[1])
                    margin = half + 1.15
                    if seg_len < 2.0 * margin + 0.1:
                        continue
                    d_along = min(seg_len - margin, max(margin, t_raw * seg_len))
                    t_clamped = d_along / seg_len
                    cx = p[0] + t_clamped * (q[0] - p[0])
                    cy = p[1] + t_clamped * (q[1] - p[1])
                    cz = p[2] + t_clamped * (q[2] - p[2])
                    if any(polygon_distance(cx, cy, mk) < half + 1.15 for mk in jmasks):
                        continue

                    ux = (q[0] - p[0]) / seg_len
                    uy = (q[1] - p[1]) / seg_len
                    vx, vy = -uy, ux
                    perp_proj = (other[0] - cx) * vx + (other[1] - cy) * vy
                    if abs(perp_proj) < 0.8:
                        continue
                    if perp_proj < 0.0:
                        vx, vy = -vx, -vy
                        perp_proj = -perp_proj

                    stem = max(hy + 1.6, 3.0)
                    p_stem_xy = [cx + vx * stem, cy + vy * stem]
                    p_stem_z = _clamp_junction_grade_z(cx, cy, cz, p_stem_xy[0], p_stem_xy[1], _sample_z(*p_stem_xy) + 0.06, hy)
                    p_stem = [p_stem_xy[0], p_stem_xy[1], p_stem_z]

                    dist_o = math.hypot(other[0] - cx, other[1] - cy)
                    nearly_perp = dist_o > 1e-4 and (perp_proj / dist_o) >= 0.95

                    candidates_t: list[list[list[float]]] = []
                    # If the other end is ALSO at a bridge landing, connect T-junction directly to bridge!
                    if other_br_snap is not None:
                        br_chain = _build_bridge_flush_chain(other_br_snap, p_stem, half, _sample_z)
                        if br_chain is not None and len(br_chain) >= 2:
                            # br_chain goes [bridge_flush, ..., p_stem]; reverse to start at C -> p_stem -> ... -> bridge_flush
                            merged = [[cx, cy, cz], *reversed(br_chain)]
                            # Clamp grades sequentially along merged chain (max 9.2%)
                            for idx in range(1, len(merged) - 1):
                                prev_p = merged[idx - 1]
                                cur_p = merged[idx]
                                if idx == 1:
                                    cur_p[2] = _clamp_junction_grade_z(prev_p[0], prev_p[1], prev_p[2], cur_p[0], cur_p[1], cur_p[2], hy)
                                else:
                                    cur_p[2] = _clamp_grade_z(prev_p[0], prev_p[1], prev_p[2], cur_p[0], cur_p[1], cur_p[2])
                            if _miter_ok(merged):
                                candidates_t.append(merged)

                    if not nearly_perp and math.hypot(other[0] - p_stem[0], other[1] - p_stem[1]) >= 1.5:
                        oz = _clamp_grade_z(p_stem[0], p_stem[1], p_stem[2], other[0], other[1], _sample_z(other[0], other[1]) + 0.06)
                        poly3 = [[cx, cy, cz], p_stem, [other[0], other[1], oz]]
                        if _miter_ok(poly3):
                            candidates_t.append(poly3)

                    straight_len = max(stem, perp_proj)
                    e_xy = [cx + vx * straight_len, cy + vy * straight_len]
                    ez = _clamp_junction_grade_z(cx, cy, cz, e_xy[0], e_xy[1], _sample_z(*e_xy) + 0.06, hy)
                    candidates_t.append([[cx, cy, cz], [e_xy[0], e_xy[1], ez]])

                    for seq in candidates_t:
                        ordered = list(seq) if end_tag == 'T_START' else list(reversed(seq))
                        lbl = (
                            'T자 교차로 + 다리 끝점 자동 연결'
                            if (other_br_snap is not None and len(ordered) >= 3)
                            else 'T자 교차로 자동 합치기'
                        )
                        cand = _package_create(
                            end_tag,
                            lbl,
                            ordered,
                            snap_local=[cx, cy, cz],
                            road_connection=end_tag,
                            target_id=rid,
                            segment_id=sid,
                            connect_height_local=cz,
                            hub_anchors_local=[other_br_snap['point']] if other_br_snap is not None else (),
                        )
                        if _dry_run_road(env, city, region_id, cand, width, sidewalk):
                            if best_t is None or dist_seg < best_t[0]:
                                best_t = (dist_seg, cand)
                            break
        if best_t is not None:
            return best_t[1]

    # ── Priority 3.5: Branch Cleanly Off an Existing Connection Hub Module ────
    for hid, hub in sorted(env.data.get('connection_hubs', {}).items()):
        if root(env.data, hub['ground_id']) != physical_gid:
            continue
        h_fr = env.data['frames'][hub['frame_id']]
        hc = point(frame, point(h_fr, hub['center']), inverse=True)
        hr = float(hub.get('radius', 2.4))
        for is_start, clicked, other in ((True, la, lb), (False, lb, la)):
            if math.hypot(clicked[0] - hc[0], clicked[1] - hc[1]) > hr + 1.8:
                continue
            dist_o = math.hypot(other[0] - hc[0], other[1] - hc[1])
            if dist_o < hr + 1.8:
                continue
            ux, uy = (other[0] - hc[0]) / dist_o, (other[1] - hc[1]) / dist_o
            # Start road cleanly outside hub rim so hub builds a flared 3D transition apron
            rim_d = hr + 0.15
            p0 = [hc[0] + ux * rim_d, hc[1] + uy * rim_d, hc[2] + 0.06]
            p_end = [other[0], other[1], _clamp_grade_z(p0[0], p0[1], p0[2], other[0], other[1], _sample_z(other[0], other[1]) + 0.06, max_grade=0.14)]
            seq = [p0, p_end] if is_start else [p_end, p0]
            cand = _package_create(
                'HUB_BRANCH',
                '연결점 모듈에서 새 도로 갈래 추가',
                seq,
                snap_local=hc,
                hub_anchors_local=[hc],
            )
            if _dry_run_road(env, city, region_id, cand, width, sidewalk):
                return cand

    # ── Priority 4: Automatic Flush Connection to Existing Bridge Landing ─────
    if br_snap_a is not None or br_snap_b is not None:
        # Both ends at different bridge landings -> connect bridge-to-bridge!
        if br_snap_a is not None and br_snap_b is not None and br_snap_a['bridge_id'] != br_snap_b['bridge_id']:
            ea, da = br_snap_a['point'], br_snap_a['outward']
            eb, db = br_snap_b['point'], br_snap_b['outward']
            stub = max(1.6, half + 0.6)
            p0 = [ea[0] + da[0] * 0.04, ea[1] + da[1] * 0.04, ea[2] + 0.06]
            p1_xy = [p0[0] + da[0] * stub, p0[1] + da[1] * stub]
            p3 = [eb[0] + db[0] * 0.04, eb[1] + db[1] * 0.04, eb[2] + 0.06]
            p2_xy = [p3[0] + db[0] * stub, p3[1] + db[1] * stub]
            p1_z = _clamp_grade_z(p0[0], p0[1], p0[2], p1_xy[0], p1_xy[1], _sample_z(*p1_xy) + 0.06, max_grade=0.14)
            p2_z = _clamp_grade_z(p3[0], p3[1], p3[2], p2_xy[0], p2_xy[1], _sample_z(*p2_xy) + 0.06, max_grade=0.14)
            chain = [
                p0,
                [p1_xy[0], p1_xy[1], p1_z],
                [p2_xy[0], p2_xy[1], p2_z],
                p3,
            ]
            if _miter_ok(chain):
                cand = _package_create(
                    'BRIDGE_LINK',
                    '양쪽 다리 끝점 자동 연결',
                    chain,
                    snap_local=ea,
                    hub_anchors_local=[ea, eb],
                )
                if _dry_run_road(env, city, region_id, cand, width, sidewalk):
                    return cand

        # Single-end bridge connection (the exact live scenario!)
        for is_start, snap, other in (
            (True, br_snap_a, lb),
            (False, br_snap_b, la),
        ):
            if snap is None:
                continue
            other_pt = [other[0], other[1], _sample_z(other[0], other[1]) + 0.06]
            for scale in (1.0, 1.5, 2.2):
                chain = _build_bridge_flush_chain(snap, other_pt, half, _sample_z, stub_scale=scale)
                if chain is None:
                    continue
                ordered = list(chain) if is_start else list(reversed(chain))
                cand = _package_create(
                    'BRIDGE_LINK',
                    '다리 끝점에 도로 + 연결점 모듈 자동 연결',
                    ordered,
                    snap_local=snap['point'],
                    hub_anchors_local=[snap['point']],
                )
                if _dry_run_road(env, city, region_id, cand, width, sidewalk):
                    return cand

    # ── Priority 5: Safe Freehand Road (trimmed off roads/sites/bridges) ──────
    # A click at a bridge landing whose road cannot leave along the bridge axis (a sharp
    # turn) still means "start this road at that bridge". Aim from the landing itself so
    # trimming stops as close to it as the bridge allows, and ask for a joint there.
    free_a, free_b = world_a, world_b
    landing_anchors = []
    for snap, is_start in ((br_snap_a, True), (br_snap_b, False)):
        if snap is None:
            continue
        toe = snap['point']
        toe_road = _to_world([toe[0], toe[1], toe[2] + 0.06])
        if is_start:
            free_a = toe_road
        else:
            free_b = toe_road
        landing_anchors.append(_to_world(toe))
    if math.hypot(free_b[0] - free_a[0], free_b[1] - free_a[1]) < 2.1:
        free_a, free_b, landing_anchors = world_a, world_b, []
    ra, rb = solve_freehand_road_endpoints(env, region_id, free_a, free_b, width, sidewalk)
    fallback_plan['road_position'] = ra
    fallback_plan['road_end_position'] = rb
    fallback_plan['preview_points'] = [ra, rb]
    fallback_plan['hub_anchors'] = landing_anchors
    return fallback_plan


def solve_pedestrian_bridge(
    env,
    region_id: str,
    world_a: Sequence[float],
    world_b: Sequence[float],
    preferred_width: float = 2.4,
    *,
    kind: str = 'PEDESTRIAN',
    sidewalk: float = 0.0,
    _deck_ends: tuple[bool, bool] = (True, True),
    _aims: tuple = (None, None),
) -> dict:
    """Compute valid free bridge endpoints (curb-flush to roads), deck height, ramps, piers, and waters.

    `kind` is 'PEDESTRIAN' or 'VEHICLE' (a road-like deck with a gentle grade). A click that
    hit the level deck of another bridge joins that deck at its edge and height.
    """
    from building_creator.core.bridges import deck_edge_height, deck_joint, shape as bridge_shape
    from building_creator.core.environment import bounds_of, contains, road_strips
    from building_creator.core.facilities import areas as facility_areas
    from building_creator.core.fences import layout as fence_layout
    from building_creator.core.frames import point
    from building_creator.core.ground_surface import clip_halfplane, contact_points, polygon_area
    from building_creator.core.parcels import contains_polygon, root
    from building_creator.core.regions import overlap, polygon
    from building_creator.core.water_network import route as water_route, strip
    from building_creator.core.water_surface import layout as water_layout
    from building_creator.generators.bridges import SupportSurface

    region = env.data['regions'][region_id]
    gid = region['ground_id']
    ground = env.data['grounds'][gid]
    frame = env.data['frames'][region['frame_id']]
    physical_gid = root(env.data, gid)

    raw_la = point(frame, [float(world_a[0]), float(world_a[1]), 0.0], inverse=True)[:2]
    raw_lb = point(frame, [float(world_b[0]), float(world_b[1]), 0.0], inverse=True)[:2]
    raw_length = math.hypot(raw_lb[0] - raw_la[0], raw_lb[1] - raw_la[1])
    if raw_length < 4.5:
        raise ValueError('다리를 놓으려면 시작점과 끝점이 최소 4.5m 이상 떨어져야 합니다.')
    if raw_length > 136.0:
        raise ValueError('다리 길이가 너무 깁니다 (최대 약 136m). 더 가까운 두 지점을 선택하세요.')

    vehicle = kind == 'VEHICLE'
    walk = min(3.0, max(0.0, float(sidewalk or 0.0))) if vehicle else 0.0
    width = min(16.0, max(3.0 if vehicle else 1.2, float(preferred_width or 2.4)))
    # Everything that occupies ground uses the full deck width, sidewalks included.
    total = width + 2.0 * walk
    deck_thickness = 0.6 if vehicle else 0.4
    pier_size = 1.0 if vehicle else 0.5
    water_clearance = 0.5
    wave_allowance = 0.2
    slope_limit = 0.145 if vehicle else 0.96

    def _to_local_poly(rec, poly):
        if rec.get('frame_id') == region['frame_id']:
            return [p[:2] for p in poly]
        other_fr = env.data['frames'][rec['frame_id']]
        return [point(frame, point(other_fr, [p[0], p[1], 0.0]), inverse=True)[:2] for p in poly]

    obstacle_polys: list[list[list[float]]] = []
    for category in ('sites', 'parcels'):
        for rec in env.data.get(category, {}).values():
            if root(env.data, rec['ground_id']) != physical_gid:
                continue
            obstacle_polys.append(_to_local_poly(rec, rec['polygon']))
            if category == 'sites':
                acc = rec.get('access', ())
                for pa, pb in zip(acc, acc[1:]):
                    obstacle_polys.append(_to_local_poly(rec, strip(pa, pb, 0.95)))
    road_polys: list[list[list[float]]] = []
    for r in env.data.get('roads', {}).values():
        if root(env.data, r['ground_id']) == physical_gid:
            for sp in road_strips(r):
                obstacle_polys.append(_to_local_poly(r, sp))
                road_polys.append(obstacle_polys[-1])
    for f in env.data.get('fences', {}).values():
        if root(env.data, f['ground_id']) == physical_gid:
            for part in fence_layout(env.data, f):
                obstacle_polys.append(_to_local_poly(f, part['footprint']))
    for fac in env.data.get('facilities', {}).values():
        if root(env.data, fac['ground_id']) == physical_gid:
            for area_poly in facility_areas(fac):
                obstacle_polys.append(_to_local_poly(fac, area_poly))
    for br in env.data.get('bridges', {}).values():
        if root(env.data, br['ground_id']) == physical_gid:
            bspec = bridge_shape(br)
            for area_poly in [bspec['footprint']] + [p['polygon'] for p in bspec['supports']]:
                obstacle_polys.append(_to_local_poly(br, area_poly))

    waters = water_layout(env.data)
    for wspec in waters.values():
        if wspec['ground_id'] == gid and wspec.get('region_id') != region_id:
            obstacle_polys.append([p[:2] for p in wspec['outline']])

    reg_poly = polygon(region)
    g_bounds = ground['bounds']

    road_slides: dict[int, list[list[float]]] = {}

    def _nearest_road_centerline(pt: Sequence[float]) -> list[float] | None:
        """Nearest road centerline point when `pt` is on or within 2.5 m of that road's edge."""
        best = None
        for r in env.data.get('roads', {}).values():
            if root(env.data, r['ground_id']) != physical_gid:
                continue
            r_half = float(r.get('width', 4.0)) * 0.5 + float(r.get('sidewalk', 0.0))
            r_fr = env.data['frames'][r['frame_id']]
            lpts = [point(frame, point(r_fr, p), inverse=True) for p in r.get('points', ())]
            for pa, pb in zip(lpts, lpts[1:]):
                d, t, qx, qy = _project_to_seg_2d(pt[0], pt[1], pa, pb)
                if d <= r_half + 2.5 and (best is None or d - r_half < best[0]):
                    best = (d - r_half, [float(qx), float(qy)], pa, pb, t)
        if best is None:
            return None
        # Other points of the same stretch of road, nearest first: where the landing may
        # move to when the spot that was clicked is already taken by another landing.
        _gap, snap, pa, pb, t = best
        seg = math.hypot(pb[0] - pa[0], pb[1] - pa[1])
        slides: list[list[float]] = []
        if seg > 1e-6:
            step = max(0.75, total * 0.5)
            for k in range(1, 11):
                for sign in (1.0, -1.0):
                    along = t * seg + sign * k * step
                    if 0.0 <= along <= seg:
                        slides.append([pa[0] + (pb[0] - pa[0]) * along / seg, pa[1] + (pb[1] - pa[1]) * along / seg])
        road_slides[id(snap)] = slides
        return snap

    def _deck_under(world_pt: Sequence[float]) -> dict | None:
        """The other bridge whose level deck the click itself hit (not the ground below it)."""
        if len(world_pt) < 3:
            return None
        lp = point(frame, [float(world_pt[0]), float(world_pt[1]), float(world_pt[2])], inverse=True)
        best = None
        for br in env.data.get('bridges', {}).values():
            if br.get('ground_id') != gid or br.get('frame_id') != region['frame_id'] or len(br.get('points', ())) != 2:
                continue
            if vehicle and br.get('kind') == 'PEDESTRIAN':
                # Cars cannot drive onto a footbridge: a road deck lands beside it instead.
                continue
            spec = bridge_shape(br)
            oa = br['points'][0]
            v, on = spec['direction'], spec['normal']
            station = (lp[0] - oa[0]) * v[0] + (lp[1] - oa[1]) * v[1]
            lateral = (lp[0] - oa[0]) * on[0] + (lp[1] - oa[1]) * on[1]
            top = deck_edge_height(br)
            ramp = float(br['approach_length'])
            if (
                abs(lateral) <= spec['total_width'] * 0.5 + 0.35
                and ramp <= station <= spec['length'] - ramp
                and top - 0.25 <= lp[2] <= top + float(br['rail_height']) + 0.4
                and (best is None or abs(lateral) < best[0])
            ):
                best = (abs(lateral), {'bridge': br, 'spec': spec, 'station': station})
        return None if best is None else best[1]

    def _deck_axis_point(deck: dict, other_xy: Sequence[float]) -> list[float] | None:
        """Point on the host deck's centreline to aim at so the new deck arrives at 30 degrees or more."""
        br, spec = deck['bridge'], deck['spec']
        oa = br['points'][0]
        v, on = spec['direction'], spec['normal']
        foot = (other_xy[0] - oa[0]) * v[0] + (other_xy[1] - oa[1]) * v[1]
        away = abs((other_xy[0] - oa[0]) * on[0] + (other_xy[1] - oa[1]) * on[1])
        if away <= spec['total_width'] * 0.5 + 1.0:
            return None
        ramp = float(br['approach_length'])
        station = float(deck['station'])
        for _ in range(3):
            sine = away / math.hypot(away, station - foot)
            opening = total * 0.5 / max(sine, 0.5)
            lo = max(ramp + 0.4 + opening, foot - 1.6 * away)
            hi = min(spec['length'] - ramp - 0.4 - opening, foot + 1.6 * away)
            if lo > hi:
                return None
            station = min(hi, max(lo, station))
        return [oa[0] + v[0] * station, oa[1] + v[1] * station]

    def _nearest_bridge_landing(pt: Sequence[float]) -> list[float] | None:
        """Landing point of another bridge within reach of `pt`: continue from that bridge."""
        best = None
        for br in env.data.get('bridges', {}).values():
            if root(env.data, br['ground_id']) != physical_gid:
                continue
            br_fr = env.data['frames'][br['frame_id']]
            reach = 3.0 + float(br.get('width', 2.0)) * 0.5
            for bp in br.get('points', ()):
                lp = point(frame, point(br_fr, bp), inverse=True)
                d = math.hypot(pt[0] - lp[0], pt[1] - lp[1])
                if d <= reach and (best is None or d < best[0]):
                    best = (d, [float(lp[0]), float(lp[1])])
        return None if best is None else best[1]

    click_la, click_lb = list(raw_la), list(raw_lb)
    raw_ux = raw_uy = 0.0

    def _set_axis(pa: Sequence[float], pb: Sequence[float]) -> None:
        nonlocal raw_la, raw_lb, raw_length, raw_ux, raw_uy
        raw_la, raw_lb = [float(pa[0]), float(pa[1])], [float(pb[0]), float(pb[1])]
        raw_length = math.hypot(raw_lb[0] - raw_la[0], raw_lb[1] - raw_la[1])
        raw_ux = (raw_lb[0] - raw_la[0]) / raw_length
        raw_uy = (raw_lb[1] - raw_la[1]) / raw_length

    _set_axis(raw_la, raw_lb)

    def _landing_clear(d0: float, d1: float, pad: float = 0.03, over_water: bool = False) -> bool:
        pa = [raw_la[0] + raw_ux * d0, raw_la[1] + raw_uy * d0]
        pb = [raw_la[0] + raw_ux * d1, raw_la[1] + raw_uy * d1]
        # Toe uses exact deck width + tiny 3cm curb gap so bridges land virtually flush against roads
        probe = strip(pa, pb, total * 0.5 + pad)
        if not contains_polygon(reg_poly, probe) or not all(contains(g_bounds, *pt) for pt in probe):
            return False
        if any(overlap(probe, obs) > 1e-8 for obs in obstacle_polys):
            return False
        if over_water:
            return True
        for wspec in waters.values():
            if wspec['ground_id'] == gid and overlap(probe, wspec['outline']) > 1e-8:
                return False
        return True

    # An end joined to another bridge's deck is level at deck height: it may hang over water.
    deck_a = _deck_under(world_a) if _deck_ends[0] else None
    deck_b = _deck_under(world_b) if _deck_ends[1] else None

    def _trim_landings() -> tuple[float, float, bool, bool]:
        """Back each end out along the axis until its toe is clear; report whether it ended clear."""
        wet_a, wet_b = deck_a is not None, deck_b is not None
        probe_len = min(1.5, raw_length * 0.28)
        trim_a = 0.0
        if not _landing_clear(0.0, probe_len, over_water=wet_a):
            max_ta = min(10.0, raw_length - 4.6)
            cur = 0.2
            while cur <= max_ta + 1e-9:
                if _landing_clear(cur, min(raw_length, cur + probe_len), over_water=wet_a):
                    # Fine 0.04m polish backwards so landing sits ~3-6cm flush against road curb
                    fine = max(0.0, cur - 0.16)
                    while fine < cur - 1e-9:
                        if _landing_clear(fine, min(raw_length, fine + probe_len), over_water=wet_a):
                            cur = fine
                            break
                        fine = round(fine + 0.04, 4)
                    trim_a = cur
                    break
                cur = round(cur + 0.2, 4)

        trim_b = 0.0
        if not _landing_clear(max(trim_a, raw_length - probe_len), raw_length, over_water=wet_b):
            max_tb = min(10.0, raw_length - trim_a - 4.6)
            cur = 0.2
            while cur <= max_tb + 1e-9:
                end_d = raw_length - cur
                if _landing_clear(max(trim_a, end_d - probe_len), end_d, over_water=wet_b):
                    fine = max(0.0, cur - 0.16)
                    while fine < cur - 1e-9:
                        fd = raw_length - fine
                        if _landing_clear(max(trim_a, fd - probe_len), fd, over_water=wet_b):
                            cur = fine
                            break
                        fine = round(fine + 0.04, 4)
                    trim_b = cur
                    break
                cur = round(cur + 0.2, 4)
        ok_a = _landing_clear(trim_a, min(raw_length, trim_a + probe_len), over_water=wet_a)
        end_b = raw_length - trim_b
        ok_b = _landing_clear(max(trim_a, end_b - probe_len), end_b, over_water=wet_b)
        return trim_a, trim_b, ok_a, ok_b

    # A click on or just beside a road means "land on that road". Left where it was
    # clicked, the landing sits on the embankment below the road and needs stairs to
    # reach it. Aim at the road centerline instead; trimming then backs the toe out
    # until it is flush to the curb. Keep the click itself if that leaves no clear toe.
    # A click beside another bridge's landing continues from that landing the same way.
    road_la = None if deck_a else _nearest_road_centerline(click_la)
    road_lb = None if deck_b else _nearest_road_centerline(click_lb)
    # Re-laying an existing bridge: aim where its own axis meets the road, so it stays on its line.
    if _aims[0] is not None and not deck_a:
        road_la = [float(_aims[0][0]), float(_aims[0][1])]
    if _aims[1] is not None and not deck_b:
        road_lb = [float(_aims[1][0]), float(_aims[1][1])]
    snap_la = road_la or _nearest_bridge_landing(click_la) or click_la
    snap_lb = road_lb or _nearest_bridge_landing(click_lb) or click_lb
    # A click on another bridge's deck aims at that deck's centreline; trimming then
    # backs the toe out to the deck's edge exactly as it does against a road.
    if deck_a is not None:
        aim = _deck_axis_point(deck_a, click_lb if deck_b is not None else snap_lb)
        if aim is None:
            deck_a = None
        else:
            snap_la = click_la = aim
    if deck_b is not None:
        aim = _deck_axis_point(deck_b, snap_la)
        if aim is None:
            deck_b = None
        else:
            snap_lb = click_lb = aim

    from building_creator.generators.bridges import road_landing_height
    landing_ref = {'width': width, 'sidewalk': sidewalk, 'ground_id': gid, 'frame_id': region['frame_id']}

    def _toes(trims: tuple[float, float, bool, bool]) -> tuple[list[float], list[float]]:
        return (
            [raw_la[0] + raw_ux * trims[0], raw_la[1] + raw_uy * trims[0]],
            [raw_lb[0] - raw_ux * trims[1], raw_lb[1] - raw_uy * trims[1]],
        )

    trim_a = trim_b = 0.0
    chosen_a, chosen_b = click_la, click_lb
    settled = (0.0, 0.0, False, False)
    for cand_a, cand_b in ((snap_la, snap_lb), (click_la, snap_lb), (snap_la, click_lb), (click_la, click_lb)):
        if math.hypot(cand_b[0] - cand_a[0], cand_b[1] - cand_a[1]) < 4.5:
            continue
        _set_axis(cand_a, cand_b)
        settled = _trim_landings()
        trim_a, trim_b, ok_a, ok_b = settled
        if (ok_a or cand_a is click_la) and (ok_b or cand_b is click_lb):
            chosen_a, chosen_b = cand_a, cand_b
            break
    else:
        _set_axis(click_la, click_lb)
        settled = _trim_landings()
        trim_a, trim_b = settled[0], settled[1]

    # A landing aimed at a road must end up touching it. Where the clicked spot is taken
    # (another bridge already lands there) trimming backs the toe far out onto the low
    # ground beside the embankment; slide along the road to the nearest free curb instead.
    from building_creator.core.environment import polygon_distance

    def _on_curb(end: int, trims: tuple[float, float, bool, bool]) -> bool:
        """The toe is a clear landing whose nearest corner stands against a road."""
        toe = _toes(trims)[end]
        if not trims[2 + end] or road_landing_height(env.data, landing_ref, toe) is None:
            return False
        # Arriving at an angle, a square toe touches the curb with one corner while its centre
        # stands back; measured at the centre, a toe a metre short of the road would pass.
        for side in (-1.0, 1.0):
            cx = toe[0] - raw_uy * side * total * 0.5
            cy = toe[1] + raw_ux * side * total * 0.5
            if any(polygon_distance(cx, cy, poly) <= 0.3 for poly in road_polys):
                return True
        return False

    for end, road_pt in ((0, road_la), (1, road_lb)):
        if road_pt is None or _on_curb(end, settled):
            continue
        # Nearest free spot first. Moving this landing must not push the other one off its road.
        other = 1 - end
        keep_other = (road_la, road_lb)[other] is not None and _on_curb(other, settled)
        for slide in road_slides.get(id(road_pt), ()):
            cand_a, cand_b = (slide, chosen_b) if end == 0 else (chosen_a, slide)
            if math.hypot(cand_b[0] - cand_a[0], cand_b[1] - cand_a[1]) < 4.5:
                continue
            _set_axis(cand_a, cand_b)
            trims = _trim_landings()
            if _on_curb(end, trims) and (not keep_other or _on_curb(other, trims)):
                chosen_a, chosen_b = cand_a, cand_b
                break
        _set_axis(chosen_a, chosen_b)
        settled = _trim_landings()
        trim_a, trim_b = settled[0], settled[1]

    cand_la = [raw_la[0] + raw_ux * trim_a, raw_la[1] + raw_uy * trim_a]
    cand_lb = [raw_lb[0] - raw_ux * trim_b, raw_lb[1] - raw_uy * trim_b]

    wa_xy = point(frame, [cand_la[0], cand_la[1], 0.0])[:2]
    wb_xy = point(frame, [cand_lb[0], cand_lb[1], 0.0])[:2]
    wa_x32, wa_y32 = _f32_xy(wa_xy[0], wa_xy[1])
    wb_x32, wb_y32 = _f32_xy(wb_xy[0], wb_xy[1])
    la = point(frame, [wa_x32, wa_y32, 0.0], inverse=True)[:2]
    lb = point(frame, [wb_x32, wb_y32, 0.0], inverse=True)[:2]

    length = math.hypot(lb[0] - la[0], lb[1] - la[1])
    if length < 4.5:
        raise ValueError('도로·경계 여유를 확보하면 다리 길이가 4.5m 미만입니다. 조금 더 넓게 두 지점을 클릭하세요.')

    surface = SupportSurface(env.data, gid, bounds_of([la, lb], max(4.0, total + 1.0)))
    # A landing whose toe touches a road meets that road's surface, not the
    # embankment soil beside it (which can already be a metre lower).
    road_za = road_landing_height(env.data, landing_ref, la)
    road_zb = road_landing_height(env.data, landing_ref, lb)
    za = float(surface.height(la[0], la[1])) if road_za is None else float(road_za)
    zb = float(surface.height(lb[0], lb[1])) if road_zb is None else float(road_zb)

    # A landing against another bridge's deck stands at that deck's height. Confirm with the
    # same rule the generator uses; a toe that did not reach the edge lands on the ground instead.
    def _joined(end: int, deck: dict | None) -> bool:
        if deck is None:
            return False
        host_z = float(deck_edge_height(deck['bridge']))
        probe = {
            'bridge_id': '', 'kind': kind, 'ground_id': gid, 'frame_id': region['frame_id'],
            'width': width, 'sidewalk': walk,
            'points': [[la[0], la[1], host_z if end == 0 else za], [lb[0], lb[1], host_z if end == 1 else zb]],
        }
        return deck_joint(probe, end, deck['bridge']) is not None

    joined = (_joined(0, deck_a), _joined(1, deck_b))
    if (deck_a is not None, deck_b is not None) != joined:
        return solve_pedestrian_bridge(
            env, region_id, world_a, world_b, preferred_width, kind=kind, sidewalk=sidewalk, _deck_ends=joined, _aims=_aims
        )
    if joined[0]:
        za = float(deck_edge_height(deck_a['bridge']))
    if joined[1]:
        zb = float(deck_edge_height(deck_b['bridge']))
    # The deck must not hump above a landing that is itself another bridge's deck.
    top_joined = (joined[0] and za >= zb) or (joined[1] and zb >= za)

    ux = (lb[0] - la[0]) / length
    uy = (lb[1] - la[1]) / length
    nx, ny = -uy, ux

    def _at(dist: float) -> list[float]:
        return [la[0] + ux * dist, la[1] + uy * dist]

    footprint = strip(la, lb, total * 0.5)
    overhang_fp = strip(la, lb, (total + 0.4) * 0.5)

    crossed_ids: list[str] = []
    max_water_z = -math.inf
    dry_ramp_cap = 30.0
    min_channel_w = math.inf
    corridors: list[list[list[float]]] = []

    for wspec in waters.values():
        if wspec['ground_id'] != gid:
            continue
        wid = wspec['identity']
        if overlap(footprint, wspec['outline']) <= 1e-8 and overlap(overhang_fp, wspec['outline']) <= 1e-8:
            continue
        if wspec.get('region_id') == region_id:
            crossed_ids.append(wid)
        for face in wspec.get('water_faces', ()):
            piece = [wspec['water_vertices'][i] for i in face]
            for pa, pb in zip(footprint, footprint[1:] + footprint[:1]):
                piece = clip_halfplane(piece, pa, pb)
            if polygon_area(piece) > 1e-10:
                for p in piece:
                    if p[2] > max_water_z:
                        max_water_z = float(p[2])
        for step_i in range(1, 60):
            r_try = length * 0.48 * (step_i / 60.0)
            ramp_a = strip(la, _at(r_try), (total + 0.4) * 0.5)
            ramp_b = strip(_at(length - r_try), lb, (total + 0.4) * 0.5)
            if (not joined[0] and overlap(ramp_a, wspec['outline']) > 1e-8) or (
                not joined[1] and overlap(ramp_b, wspec['outline']) > 1e-8
            ):
                dry_ramp_cap = min(dry_ramp_cap, max(1.0, r_try - 0.35))
                break
        edge_rec = env.data.get('water_edges', {}).get(wid)
        if edge_rec:
            min_channel_w = min(min_channel_w, float(edge_rec['width']))
            wpath = water_route(env.data, edge_rec)
            ch_w = min(1.0, max(0.25, float(edge_rec['width']) * 0.45))
            corridors.extend(strip(ca, cb, ch_w * 0.5) for ca, cb in zip(wpath, wpath[1:]))

    channel_clearance = 1.0
    if math.isfinite(min_channel_w):
        channel_clearance = round(min(1.0, max(0.25, min_channel_w * 0.45)), 3)

    max_ramp = min(30.0, (length - 2.2) * 0.5, dry_ramp_cap)
    if max_ramp < 1.0:
        max_ramp = min(30.0, max(1.0, (length - 2.2) * 0.5))

    ideal_ramp = min(max_ramp, max(1.5, round(length * 0.2, 2)))
    candidates: list[float] = [ideal_ramp]
    for frac in (0.15, 0.25, 0.32, 0.40, 0.46, 0.10):
        c = round(min(max_ramp, max(1.0, length * frac)), 2)
        if 1.0 <= c <= max_ramp and c not in candidates:
            candidates.append(c)
    for extra_c in (round(max_ramp, 2), 1.0):
        if 1.0 <= extra_c <= max_ramp and extra_c not in candidates:
            candidates.append(extra_c)

    chosen_ramp = ideal_ramp
    chosen_deck = max(za, zb) + (0.0 if top_joined else 0.75)
    chosen_pier_sp = min(20.0, max(4.0, round(max(6.0, max(2.0, length - 2.0 * ideal_ramp) * 0.35), 2)))
    best_fallback_deck = max(za, zb) + (0.0 if top_joined else 0.75)
    found_solution = False

    joint_level = max([z for z, on_deck in ((za, joined[0]), (zb, joined[1])) if on_deck], default=0.0)

    def _search(profile: str) -> None:
        """'LEVEL' into a deck joint, 'THROUGH' like a road, or the ordinary 'ARCH' over both landings."""
        nonlocal chosen_ramp, chosen_deck, chosen_pier_sp, best_fallback_deck, found_solution
        for ramp in candidates:
            span = length - 2.0 * ramp
            if not (2.0 <= span <= 80.0):
                continue
            abut_0 = strip(_at(ramp - 0.3), _at(ramp + 0.3), (total + 0.4) * 0.5)
            abut_1 = strip(_at(length - ramp - 0.3), _at(length - ramp + 0.3), (total + 0.4) * 0.5)
            if any(overlap(ab, obs) > 1e-8 for ab in (abut_0, abut_1) for obs in obstacle_polys):
                continue
            if any(overlap(ab, corr) > 1e-8 for ab in (abut_0, abut_1) for corr in corridors):
                continue
            try:
                abut_high = max(surface.support(abut_0)[1], surface.support(abut_1)[1])
            except ValueError:
                continue

            seg0_area = strip(la, _at(ramp), total * 0.5)
            seg1_area = strip(_at(ramp), _at(length - ramp), total * 0.5)
            seg2_area = strip(_at(length - ramp), lb, total * 0.5)

            free_req = abut_high + deck_thickness + 0.12
            if math.isfinite(max_water_z):
                free_req = max(free_req, max_water_z + wave_allowance + water_clearance + deck_thickness + 0.08)

            for px, py in contact_points(seg1_area, surface.triangles):
                free_req = max(free_req, float(surface.height(px, py)) + deck_thickness + 0.12)
            base_req = max(free_req, max(za, zb) + (0.0 if top_joined else 0.15))

            for px, py in contact_points(seg0_area, surface.triangles):
                t = max(0.0, min(1.0, ((px - la[0]) * ux + (py - la[1]) * uy) / ramp))
                lat = abs((px - la[0]) * nx + (py - la[1]) * ny)
                allow = (1.0 - t) * (0.06 + 2.5 * lat)
                needed_top = float(surface.height(px, py)) - allow + 0.015
                if t > 1e-4:
                    free_req = max(free_req, za + (needed_top - za) / t)
                    if needed_top > za:
                        base_req = max(base_req, za + (needed_top - za) / t)

            p2_start = _at(length - ramp)
            for px, py in contact_points(seg2_area, surface.triangles):
                t = max(0.0, min(1.0, ((px - p2_start[0]) * ux + (py - p2_start[1]) * uy) / ramp))
                lat = abs((px - la[0]) * nx + (py - la[1]) * ny)
                allow = t * (0.06 + 2.5 * lat)
                needed_top = float(surface.height(px, py)) - allow + 0.015
                rem = 1.0 - t
                if rem > 1e-4:
                    free_req = max(free_req, zb + (needed_top - zb) / rem)
                    if needed_top > zb:
                        base_req = max(base_req, zb + (needed_top - zb) / rem)

            default_sp = min(20.0, max(4.0, round(max(6.0, span * 0.35), 2)))
            sp_candidates = [default_sp]
            for try_sp in (min(20.0, round(span + 0.5, 2)), 8.0, 10.0, 12.0, 15.0, 6.0, 5.0, 4.0, 20.0):
                if 2.0 <= try_sp <= 20.0 and try_sp not in sp_candidates:
                    sp_candidates.append(try_sp)

            for try_sp in sp_candidates:
                cnt = max(1, math.floor(span / try_sp))
                st = (span - (cnt - 1) * try_sp) * 0.5
                pier_ok = True
                pier_high = -math.inf
                for i in range(cnt):
                    pd = ramp + st + i * try_sp
                    p_area = strip(_at(pd - pier_size * 0.5), _at(pd + pier_size * 0.5), pier_size * 0.5)
                    if any(overlap(p_area, corr) > 1e-8 for corr in corridors) or any(
                        overlap(p_area, obs) > 1e-8 for obs in obstacle_polys
                    ):
                        pier_ok = False
                        break
                    try:
                        pier_high = max(pier_high, surface.support(p_area)[1])
                    except ValueError:
                        pier_ok = False
                        break
                if not pier_ok:
                    continue

                if profile == 'LEVEL':
                    # Run level into the other bridge's deck; the far landing ramps up or down to it.
                    if (
                        max(free_req, pier_high + deck_thickness + 0.12) <= joint_level + 1e-4
                        and max(abs(joint_level - za), abs(joint_level - zb)) <= slope_limit * ramp
                    ):
                        chosen_ramp = ramp
                        chosen_pier_sp = try_sp
                        chosen_deck = joint_level
                        found_solution = True
                        break
                    continue
                if profile == 'THROUGH':
                    # A road does not hump over its own landings: between two roads at different
                    # heights the deck sits between them, as low as the ground underneath allows.
                    need = max(free_req, pier_high + deck_thickness + 0.12)
                    lowest = max(za, zb) - slope_limit * ramp
                    highest = min(za, zb) + slope_limit * ramp
                    if lowest <= highest + 1e-9 and need <= highest + 1e-9:
                        chosen_ramp = ramp
                        chosen_pier_sp = try_sp
                        chosen_deck = min(highest, max(need, lowest, (za + zb) * 0.5))
                        found_solution = True
                        break
                    continue
                req_deck = max(base_req, pier_high + deck_thickness + 0.12)
                best_fallback_deck = max(best_fallback_deck, req_deck)
                max_allowed_deck = min(za, zb) + slope_limit * ramp
                if req_deck <= max_allowed_deck:
                    chosen_ramp = ramp
                    chosen_pier_sp = try_sp
                    hump = 0.0 if top_joined else (min(0.6, 0.03 * ramp) if vehicle else min(1.1, 0.08 * ramp))
                    chosen_deck = min(max_allowed_deck, max(req_deck, max(za, zb) + hump))
                    found_solution = True
                    break
            if found_solution:
                break

    # A landing on another bridge's deck is best met level: try that first, and only
    # then the ordinary deck that rises above both of its landings.
    if any(joined):
        _search('LEVEL')
    if not found_solution and vehicle:
        _search('THROUGH')
    if not found_solution:
        _search('ARCH')

    if not found_solution:
        chosen_ramp = max(1.0, min(max_ramp, round((length - 2.2) * 0.5, 2)))
        chosen_deck = max(best_fallback_deck, max(za, zb) + (0.0 if top_joined else 0.25))

    origin_z = float(frame['origin'][2])
    wa_z32 = _f32(za + origin_z)
    wb_z32 = _f32(zb + origin_z)
    deck_height_world = _f32(chosen_deck + origin_z)

    # Identify any bridge landings close to an existing road or Connection Hub -> auto-place 3D Bridgehead Hub!
    hub_anchors: list[tuple[float, float, float]] = []
    for end, (cand_w, cand_l) in enumerate((((wa_x32, wa_y32, wa_z32), la), ((wb_x32, wb_y32, wb_z32), lb))):
        if joined[end]:
            # Deck to deck: the two slabs close against each other, there is nothing to pave.
            continue
        near_road_or_hub = False
        for r in env.data.get('roads', {}).values():
            if root(env.data, r['ground_id']) != physical_gid:
                continue
            r_half = float(r.get('width', 4.0)) * 0.5 + float(r.get('sidewalk', 0.0))
            r_fr = env.data['frames'][r['frame_id']]
            r_lpts = [point(frame, point(r_fr, p), inverse=True) for p in r.get('points', ())]
            for pa, pb in zip(r_lpts, r_lpts[1:]):
                if _project_to_seg_2d(cand_l[0], cand_l[1], pa, pb)[0] <= r_half + total * 0.5 + 3.2:
                    near_road_or_hub = True
                    break
            if near_road_or_hub:
                break
        if not near_road_or_hub:
            for hub in env.data.get('connection_hubs', {}).values():
                if root(env.data, hub['ground_id']) != physical_gid:
                    continue
                h_fr = env.data['frames'][hub['frame_id']]
                hw = point(h_fr, hub['center'])
                if math.hypot(cand_w[0] - hw[0], cand_w[1] - hw[1]) <= float(hub.get('radius', 2.4)) + 3.5:
                    near_road_or_hub = True
                    break
        if near_road_or_hub:
            hub_anchors.append((float(cand_w[0]), float(cand_w[1]), float(cand_w[2])))
            continue
        # Two bridges meeting on open ground share a landing plaza centred between their toes.
        nearest_toe = None
        for br in env.data.get('bridges', {}).values():
            if root(env.data, br['ground_id']) != physical_gid:
                continue
            br_fr = env.data['frames'][br['frame_id']]
            reach = 3.0 + (total + float(br.get('width', 2.0))) * 0.5
            for bp in br.get('points', ()):
                tw = point(br_fr, bp)
                d = math.hypot(cand_w[0] - tw[0], cand_w[1] - tw[1])
                if d <= reach and (nearest_toe is None or d < nearest_toe[0]):
                    nearest_toe = (d, tw)
        if nearest_toe is not None:
            tw = nearest_toe[1]
            hub_anchors.append((
                (float(cand_w[0]) + float(tw[0])) * 0.5,
                (float(cand_w[1]) + float(tw[1])) * 0.5,
                (float(cand_w[2]) + float(tw[2])) * 0.5,
            ))

    return {
        'kind': kind,
        'region_id': region_id,
        'world_start': (float(wa_x32), float(wa_y32), float(wa_z32)),
        'world_end': (float(wb_x32), float(wb_y32), float(wb_z32)),
        'deck_height': float(deck_height_world),
        'approach_length': round(float(chosen_ramp), 3),
        'pier_spacing': round(float(chosen_pier_sp), 3),
        'width': round(float(width), 3),
        'sidewalk': round(float(walk), 3),
        'deck_thickness': deck_thickness,
        'pier_size': pier_size,
        'deck_joined': joined,
        'channel_clearance': channel_clearance,
        'water_ids': sorted(set(crossed_ids)),
        'road_a_id': '',
        'road_a_end': 'END',
        'road_b_id': '',
        'road_b_end': 'START',
        'hub_anchors': hub_anchors,
    }


def solve_bridge_plan(
    env,
    region_id: str,
    world_a: Sequence[float],
    world_b: Sequence[float],
    preferred_width: float = 2.4,
    *,
    city=None,
    kind: str = 'PEDESTRIAN',
    sidewalk: float = 0.0,
) -> dict:
    """Try a true vertex-welded ROAD bridge when two aligned road endpoints are clicked, else a free bridge.

    The free bridge is `kind`: 'PEDESTRIAN', or 'VEHICLE' for a road-like deck that may land
    anywhere. A vehicle bridge started at a road's end carries that road's width and sidewalks on.
    """
    from building_creator.application.commands.bridges import propose as bridge_propose
    from building_creator.core.city import CityDocument
    from building_creator.core.frames import point
    from building_creator.core.road_connections import endpoint as road_endpoint
    from building_creator.core.roads import identities

    region = env.data['regions'].get(region_id)
    if region is not None:
        gid = region['ground_id']
        frame = env.data['frames'][region['frame_id']]
        cand_a = None
        cand_b = None
        for rid, r in env.data.get('roads', {}).items():
            if r.get('ground_id') != gid or r.get('frame_id') != region['frame_id']:
                continue
            if r.get('region_id') and r.get('region_id') != region_id:
                continue
            if float(r.get('width', 0.0)) < 3.0:
                continue
            pids, _sids = identities(r, rid)
            if len(pids) < 2:
                continue
            for end_name, pid in (('START', pids[0]), ('END', pids[-1])):
                try:
                    ep = road_endpoint(env.data, rid, pid)
                except Exception:
                    continue
                wp = ep['world']
                da = math.hypot(world_a[0] - wp[0], world_a[1] - wp[1])
                db = math.hypot(world_b[0] - wp[0], world_b[1] - wp[1])
                if da <= 2.8 and (cand_a is None or da < cand_a[0]):
                    cand_a = (da, rid, end_name, pid, ep)
                if db <= 2.8 and (cand_b is None or db < cand_b[0]):
                    cand_b = (db, rid, end_name, pid, ep)

        if cand_a is not None and cand_b is not None and (cand_a[1], cand_a[3]) != (cand_b[1], cand_b[3]):
            ep_a, ep_b = cand_a[4], cand_b[4]
            if ep_a['width'] == ep_b['width'] and ep_a['sidewalk'] == ep_b['sidewalk']:
                pa, pb = ep_a['world'], ep_b['world']
                dist = math.hypot(pb[0] - pa[0], pb[1] - pa[1])
                if dist >= 4.5:
                    dir_ab = [(pb[0] - pa[0]) / dist, (pb[1] - pa[1]) / dist]
                    if (
                        math.hypot(ep_a['outward'][0] - dir_ab[0], ep_a['outward'][1] - dir_ab[1]) <= 1e-6
                        and math.hypot(ep_b['outward'][0] + dir_ab[0], ep_b['outward'][1] + dir_ab[1]) <= 1e-6
                    ):
                        # Candidate is an exact aligned vehicular ROAD bridge!
                        ped_ref = solve_pedestrian_bridge(env, region_id, pa, pb, preferred_width=ep_a['width'])
                        town = city if (city is not None and not city.read_only) else CityDocument().edited(
                            lambda d: d.update(version='1.2.0')
                        )
                        try:
                            za = float(ep_a['position'][2])
                            zb = float(ep_b['position'][2])
                            ramp = min(30.0, max(1.5, round(dist * 0.22, 2)))
                            deck_h = min(min(za, zb) + 0.098 * ramp, max(za, zb) + 0.6)
                            q = bridge_propose(
                                env,
                                town,
                                region_id,
                                'CREATE',
                                kind='ROAD',
                                road_endpoints=[
                                    {'road_id': cand_a[1], 'point_id': cand_a[3]},
                                    {'road_id': cand_b[1], 'point_id': cand_b[3]},
                                ],
                                water_ids=ped_ref['water_ids'],
                                width=float(ep_a['width']),
                                sidewalk=float(ep_a['sidewalk']),
                                deck_thickness=0.4,
                                deck_height=deck_h,
                                approach_length=ramp,
                                pier_spacing=ped_ref['pier_spacing'],
                                pier_size=0.5,
                                rail_height=1.1,
                                water_clearance=0.5,
                                wave_allowance=0.2,
                                channel_clearance=ped_ref['channel_clearance'],
                                foundation_embed=0.75,
                            )
                            if not q['blocked'] or _is_veg_only_block(q['report']['reasons']):
                                return {
                                    'kind': 'ROAD',
                                    'region_id': region_id,
                                    'world_start': (float(pa[0]), float(pa[1]), float(pa[2])),
                                    'world_end': (float(pb[0]), float(pb[1]), float(pb[2])),
                                    'deck_height': _f32(deck_h + float(frame['origin'][2])),
                                    'approach_length': round(float(ramp), 3),
                                    'pier_spacing': ped_ref['pier_spacing'],
                                    'width': float(ep_a['width']),
                                    'sidewalk': float(ep_a['sidewalk']),
                                    'channel_clearance': ped_ref['channel_clearance'],
                                    'water_ids': ped_ref['water_ids'],
                                    'road_a_id': cand_a[1],
                                    'road_a_end': cand_a[2],
                                    'road_b_id': cand_b[1],
                                    'road_b_end': cand_b[2],
                                }
                        except Exception:
                            pass

    if kind == 'VEHICLE':
        near = None
        if region is not None:
            # Only a road end the bridge actually leaves in line with (within about 30 degrees).
            span = math.hypot(world_b[0] - world_a[0], world_b[1] - world_a[1]) or 1.0
            away = ((world_b[0] - world_a[0]) / span, (world_b[1] - world_a[1]) / span)
            for cand, sign in ((cand_a, 1.0), (cand_b, -1.0)):
                if cand is not None and sign * (cand[4]['outward'][0] * away[0] + cand[4]['outward'][1] * away[1]) >= 0.85:
                    near = cand
                    break
        if near is not None:
            preferred_width, sidewalk = float(near[4]['width']), float(near[4]['sidewalk'])
        return solve_pedestrian_bridge(
            env, region_id, world_a, world_b, preferred_width=preferred_width, kind='VEHICLE', sidewalk=sidewalk
        )
    return solve_pedestrian_bridge(env, region_id, world_a, world_b, preferred_width=preferred_width)


def _axis_road_aim(data: dict, bridge: dict, end: int, reach: float) -> list[float] | None:
    """Where the bridge's own axis, run on past landing `end`, meets a road centreline within `reach`."""
    from building_creator.core.parcels import root

    points = bridge['points']
    toe, far = points[end], points[1 - end]
    length = math.hypot(toe[0] - far[0], toe[1] - far[1])
    if length <= 1e-9:
        return None
    ux, uy = (toe[0] - far[0]) / length, (toe[1] - far[1]) / length
    physical_gid = root(data, bridge['ground_id'])
    best = None
    for r in data.get('roads', {}).values():
        if root(data, r['ground_id']) != physical_gid or r.get('frame_id') != bridge['frame_id']:
            continue
        span = float(r.get('width', 4.0)) * 0.5 + float(r.get('sidewalk', 0.0)) + reach
        tip = (toe[0] + ux * span, toe[1] + uy * span)
        for pa, pb in zip(r['points'], r['points'][1:]):
            hit = _seg_intersect_2d(toe, tip, pa, pb)
            if hit is not None and (best is None or hit[0] * span < best[0]):
                best = (hit[0] * span, [hit[2], hit[3]])
    return None if best is None else best[1]


def solve_bridge_conversion(
    env,
    bridge_id: str,
    kind: str,
    *,
    width: float | None = None,
    sidewalk: float | None = None,
    _resize: bool = False,
    _shift: float = 0.0,
) -> dict:
    """Re-plan an existing free bridge as another kind along its own line.

    The record keeps its identity; its kind, deck and landings are re-solved (a road deck
    needs gentler approaches, a wider one stops further from a curb it meets at an angle).
    A landing keeps what it stood on: a road stays that road, another bridge's deck stays
    that deck. Where that cannot be kept the change is refused with the reason.
    """
    from building_creator.core.bridges import deck_guests, deck_joints
    from building_creator.core.frames import point
    from building_creator.core.parcels import root
    from building_creator.generators.bridges import road_landing_height

    bridge = env.data.get('bridges', {}).get(bridge_id)
    if bridge is None:
        raise ValueError('다시 놓을 다리를 먼저 선택하세요.' if _resize else '종류를 바꿀 다리를 먼저 선택하세요.')
    if kind not in ('PEDESTRIAN', 'VEHICLE'):
        raise ValueError('보행교 또는 차량교로만 바꿀 수 있습니다.')
    if bridge['kind'] == 'ROAD':
        raise ValueError('두 도로 끝점에 결합된 도로교는 종류를 바꿀 수 없습니다. 삭제한 뒤 새로 놓으세요.')
    if bridge['kind'] == kind and not _resize:
        raise ValueError('이미 ' + ('차량교' if kind == 'VEHICLE' else '보행교') + '입니다.')
    if any(bridge.get(k) for k in ('locked', 'detached', 'user_modified', 'overrides')):
        raise ValueError('잠금·보호된 다리는 ' + ('폭' if _resize else '종류') + '를 바꿀 수 없습니다. 먼저 잠금을 해제하세요.')
    # Bridges standing on this deck are re-laid against the new deck in the same change.
    guests = deck_guests(env.data, bridge)
    for gid in guests:
        if deck_guests(env.data, env.data['bridges'][gid]):
            raise ValueError(
                '이 다리에 붙은 다리(' + gid[-6:] + ') 위에 또 다른 다리가 붙어 있습니다. 가장 끝에 붙은 다리부터 지운 뒤 다시 시도하세요.'
            )
    full_env = env
    if guests:
        env = env.edited(lambda d: [d['bridges'].pop(g) for g in guests])
    frame = env.data['frames'][bridge['frame_id']]
    region = env.data['regions'][bridge['region_id']]
    points = bridge['points']
    old_length = math.hypot(points[1][0] - points[0][0], points[1][1] - points[0][1])
    old_joints = deck_joints(env.data, bridge)
    if kind == 'VEHICLE':
        for joint in old_joints:
            if joint is not None and env.data['bridges'][joint['bridge_id']]['kind'] == 'PEDESTRIAN':
                raise ValueError(
                    '이 다리는 보행교(' + joint['bridge_id'][-6:] + ')의 상판에 붙어 있습니다. 차는 보행교로 올라설 수 없으니, '
                    '받는 다리를 먼저 차량교로 바꾸거나 이 다리를 지우고 차량교로 새로 놓으세요.'
                )
    on_road = [old_joints[e] is None and road_landing_height(env.data, bridge, points[e]) is not None for e in (0, 1)]
    same_frame = bridge['frame_id'] == region['frame_id']
    physical_gid = root(env.data, bridge['ground_id'])
    if _shift:
        # Laid on a line beside its own: the whole bridge moved sideways (to its left when positive).
        left = (-(points[1][1] - points[0][1]) / old_length, (points[1][0] - points[0][0]) / old_length)
        points = [[p[0] + left[0] * _shift, p[1] + left[1] * _shift, p[2]] for p in points]

    if kind == 'VEHICLE':
        new_width = max(3.0, float(width) if width else 6.0)
        new_walk = 1.0 if sidewalk is None else float(sidewalk)
    else:
        new_width = float(width) if width else min(float(bridge['width']), 2.4)
        new_walk = 0.0

    aims: list = [None, None]
    adopted = None
    for end in (0, 1):
        if not on_road[end] or not same_frame:
            continue
        toe, far = points[end], points[1 - end]
        ux, uy = (toe[0] - far[0]) / old_length, (toe[1] - far[1]) / old_length
        best = None
        for r in env.data.get('roads', {}).values():
            if root(env.data, r['ground_id']) != physical_gid or r.get('frame_id') != bridge['frame_id']:
                continue
            half = float(r.get('width', 4.0)) * 0.5 + float(r.get('sidewalk', 0.0))
            reach = half + new_width + 2.0 * new_walk + 6.0
            tip = (toe[0] + ux * reach, toe[1] + uy * reach)
            for pa, pb in zip(r['points'], r['points'][1:]):
                hit = _seg_intersect_2d(toe, tip, pa, pb)
                if hit is not None and (best is None or hit[0] < best[0]):
                    best = (hit[0], [hit[2], hit[3]])
            # A vehicle bridge that starts at a road's end face, in line with it, carries that road's
            # width and sidewalks on. Standing near the end of a side road across another road does not.
            if kind == 'VEHICLE' and not _resize and adopted is None and float(r.get('width', 0.0)) >= 3.0:
                for road_end, inner in ((r['points'][0], r['points'][1]), (r['points'][-1], r['points'][-2])):
                    run = math.hypot(road_end[0] - inner[0], road_end[1] - inner[1])
                    if run <= 1e-6 or math.hypot(road_end[0] - toe[0], road_end[1] - toe[1]) > 1.0:
                        continue
                    ox, oy = (road_end[0] - inner[0]) / run, (road_end[1] - inner[1]) / run
                    aside = abs((toe[0] - road_end[0]) * -oy + (toe[1] - road_end[1]) * ox)
                    if -(ux * ox + uy * oy) >= 0.85 and aside <= float(r['width']) * 0.5:
                        adopted = (float(r['width']), float(r.get('sidewalk', 0.0)))
        if best is not None:
            aims[end] = best[1]
    if adopted is not None:
        new_width, new_walk = adopted
    total = new_width + 2.0 * new_walk

    # An end that stands on another bridge's deck is aimed at that deck's centre line, on this
    # bridge's own axis: its recorded toe stops short of the deck's edge, where no deck is found.
    from building_creator.core.bridges import deck_edge_height

    targets = [list(p) for p in points]
    for end in (0, 1):
        if old_joints[end] is None:
            continue
        host = env.data['bridges'][old_joints[end]['bridge_id']]
        near, far = points[end], points[1 - end]
        gx, gy = near[0] - far[0], near[1] - far[1]
        hx, hy = host['points'][1][0] - host['points'][0][0], host['points'][1][1] - host['points'][0][1]
        cross = gx * hy - gy * hx
        targets[end] = [near[0], near[1], deck_edge_height(host)]
        if abs(cross) > 1e-9:
            along = ((host['points'][0][0] - far[0]) * hy - (host['points'][0][1] - far[1]) * hx) / cross
            targets[end] = [far[0] + gx * along, far[1] + gy * along, deck_edge_height(host)]
    world_a, world_b = (point(frame, p) for p in targets)
    without = env.edited(lambda d: d['bridges'].pop(bridge_id))
    plan = solve_pedestrian_bridge(
        without, bridge['region_id'], world_a, world_b, preferred_width=new_width, kind=kind, sidewalk=new_walk,
        _aims=tuple(aims),
    )

    label = '차량교' if kind == 'VEHICLE' else '보행교'
    narrower = ' 차도·보도 폭을 줄여 다시 시도하세요.' if kind == 'VEHICLE' else ''
    landings = [point(frame, p, inverse=True) for p in (plan['world_start'], plan['world_end'])]
    landing_ref = {'width': plan['width'], 'sidewalk': plan['sidewalk'], 'ground_id': bridge['ground_id'], 'frame_id': bridge['frame_id']}
    for end in (0, 1):
        if old_joints[end] is not None and not plan['deck_joined'][end]:
            raise ValueError(
                f'폭 {total:g}m {label}는 지금 붙어 있는 다른 다리의 상판에 다시 붙일 자리가 없습니다.' + narrower
            )
        if on_road[end] and road_landing_height(without.data, landing_ref, landings[end]) is None:
            raise ValueError(
                f'폭 {total:g}m {label}는 이 도로 가장자리에 붙일 자리가 없습니다(옆 다리·교차로와 겹칩니다).' + narrower
            )
    new_length = math.hypot(landings[1][0] - landings[0][0], landings[1][1] - landings[0][1])
    if new_length < old_length * 0.6:
        raise ValueError(
            f'이 자리는 폭 {total:g}m {label}를 놓기에 너무 비스듬하거나 짧습니다. '
            '도로와 비스듬히 만나는 다리는 폭이 넓을수록 끝이 도로에서 멀어집니다.' + narrower
        )
    plan['bridge_id'] = bridge_id
    plan['matched_road'] = adopted is not None
    plan['companions'] = {}
    if guests:
        from building_creator.application.commands.bridges import propose as bridge_propose
        from building_creator.core.bridges import deck_edge_height
        from building_creator.core.city import CityDocument

        town = CityDocument().edited(lambda d: d.update(version='1.2.0'))
        origin_z = float(frame['origin'][2])
        staged = bridge_propose(
            env, town, bridge['region_id'], 'EDIT', bridge_id=bridge_id, kind=plan['kind'], points=landings,
            water_ids=plan['water_ids'], reset=True, width=plan['width'], sidewalk=plan['sidewalk'],
            deck_thickness=plan['deck_thickness'], deck_height=plan['deck_height'] - origin_z,
            approach_length=plan['approach_length'], pier_spacing=plan['pier_spacing'], pier_size=plan['pier_size'],
            channel_clearance=plan['channel_clearance'],
        )
        if staged['blocked']:
            raise ValueError(staged['report']['reasons'][0] if staged['report']['reasons'] else '이 자리에는 놓을 수 없습니다.')
        host = staged['environment'].data['bridges'][bridge_id]
        for gid in guests:
            guest = full_env.data['bridges'][gid]
            joints = deck_joints(full_env.data, guest)
            end = next(e for e in (0, 1) if joints[e] is not None and joints[e]['bridge_id'] == bridge_id)
            guest_frame = full_env.data['frames'][guest['frame_id']]
            near, far = guest['points'][end], guest['points'][1 - end]
            # Aim where its own axis crosses the host's centreline, so it stays on its line and
            # only stops earlier (or later) at the deck's new edge.
            gx, gy = near[0] - far[0], near[1] - far[1]
            hx, hy = host['points'][1][0] - host['points'][0][0], host['points'][1][1] - host['points'][0][1]
            cross = gx * hy - gy * hx
            target = [near[0], near[1]]
            if abs(cross) > 1e-9:
                along = ((host['points'][0][0] - far[0]) * hy - (host['points'][0][1] - far[1]) * hx) / cross
                target = [far[0] + gx * along, far[1] + gy * along]
            near_world = point(guest_frame, [target[0], target[1], deck_edge_height(host)])
            far_world = point(guest_frame, far)
            worlds = (near_world, far_world) if end == 0 else (far_world, near_world)
            # Its other landing stays where it is: on a road, aim along its own axis again.
            guest_aims: list = [None, None]
            if guest['frame_id'] == full_env.data['regions'][guest['region_id']]['frame_id'] and road_landing_height(
                full_env.data, guest, far
            ) is not None:
                guest_aims[1 - end] = _axis_road_aim(
                    full_env.data, guest, 1 - end, float(guest['width']) + 2.0 * float(guest['sidewalk']) + 6.0
                )
            try:
                relaid = solve_pedestrian_bridge(
                    staged['environment'], guest['region_id'], worlds[0], worlds[1], preferred_width=float(guest['width']),
                    kind=guest['kind'], sidewalk=float(guest['sidewalk']), _aims=tuple(guest_aims),
                )
            except ValueError:
                relaid = None
            if relaid is None or not relaid['deck_joined'][end]:
                raise ValueError(
                    '이 다리에 붙어 있는 다리(' + gid[-6:] + ')를 바뀐 상판에 다시 붙일 자리가 없습니다. '
                    '그 다리를 먼저 지우고 종류를 바꾼 뒤 새 상판에 다시 놓으세요.'
                )
            guest_origin = float(guest_frame['origin'][2])
            plan['companions'][gid] = {
                'points': [point(guest_frame, p, inverse=True) for p in (relaid['world_start'], relaid['world_end'])],
                'water_ids': relaid['water_ids'],
                'deck_thickness': relaid['deck_thickness'],
                'deck_height': relaid['deck_height'] - guest_origin,
                'approach_length': relaid['approach_length'],
                'pier_spacing': relaid['pier_spacing'],
                'pier_size': relaid['pier_size'],
                'channel_clearance': relaid['channel_clearance'],
            }
    return plan


def solve_bridge_resize(env, bridge_id: str, *, width: float, sidewalk: float = 0.0) -> dict:
    """Re-plan an existing free bridge at another width along its own line.

    A wider deck that meets a road at an angle has to stop further back, and its ramps and
    deck height follow; a landing keeps the road or the deck it stood on, and bridges standing
    on this one are laid against its new edge (`companions`).

    Where the asked width does not fit, the bridge is tried on a line beside its own (a
    neighbour at the same curb leaves room on one side only), then at the widths between the
    asked one and the one it has, widest first. `note` tells what was done instead of what was
    asked; when nothing wider than the present bridge fits, the reason is raised.
    """
    from building_creator.application.commands.bridges import propose as bridge_propose
    from building_creator.core.city import CityDocument
    from building_creator.core.frames import point

    bridge = env.data.get('bridges', {}).get(bridge_id)
    if bridge is None:
        raise ValueError('다시 놓을 다리를 먼저 선택하세요.')
    kind = bridge['kind']
    if kind not in ('PEDESTRIAN', 'VEHICLE'):
        raise ValueError('두 도로 끝점에 결합된 도로교의 폭은 연결된 도로를 따릅니다.')
    width = max(3.0, float(width)) if kind == 'VEHICLE' else float(width)
    sidewalk = float(sidewalk) if kind == 'VEHICLE' else 0.0
    had_width, had_walk = float(bridge['width']), float(bridge['sidewalk'])
    town = CityDocument().edited(lambda d: d.update(version='1.2.0'))
    frame = env.data['frames'][bridge['frame_id']]
    steepest = 0.15 if kind == 'VEHICLE' else 1.0

    def attempt(size, shift):
        plan = solve_bridge_conversion(env, bridge_id, kind, width=size[0], sidewalk=size[1], _resize=True, _shift=shift)
        landings = [point(frame, q, inverse=True) for q in (plan['world_start'], plan['world_end'])]
        deck = plan['deck_height'] - float(frame['origin'][2])
        if any(abs(deck - q[2]) / plan['approach_length'] > steepest + 1e-6 for q, joined in zip(landings, plan['deck_joined']) if not joined):
            raise ValueError('기울기')
        check = bridge_propose(
            env, town, bridge['region_id'], 'EDIT', bridge_id=bridge_id, kind=kind, points=landings,
            water_ids=plan['water_ids'], reset=True, width=plan['width'], sidewalk=plan['sidewalk'],
            deck_thickness=plan['deck_thickness'], deck_height=deck, approach_length=plan['approach_length'],
            pier_spacing=plan['pier_spacing'], pier_size=plan['pier_size'], channel_clearance=plan['channel_clearance'],
            companions=plan.get('companions') or None,
        )
        if check['blocked'] and not _is_veg_only_block(check['report']['reasons']):
            raise ValueError(check['report']['reasons'][0] if check['report']['reasons'] else '이 자리에는 놓을 수 없습니다.')
        plan['shift'] = shift
        return plan

    def growth(size):
        return (size[0] + 2.0 * size[1] - had_width - 2.0 * had_walk) / 2.0

    # Widths to try: the one asked, then part of the way back toward the present one. Sidewalks
    # give way before the carriageway does.
    sizes = [(width, sidewalk)]
    if growth(sizes[0]) > 1e-6:
        for part in (0.75, 0.5, 0.25):
            lane = had_width + (width - had_width) * part if width > had_width else width
            walk = had_walk + (sidewalk - had_walk) * part if sidewalk > had_walk else sidewalk
            size = (round(lane * 4.0) / 4.0, round(walk * 4.0) / 4.0)
            if 1e-6 < growth(size) < growth(sizes[-1]) - 1e-6:
                sizes.append(size)
    refusal = None
    for index, size in enumerate(sizes):
        grow = growth(size)
        # Beside its own line: far enough that the edge facing a neighbour stays where it was.
        shifts = [0.0] + ([side * step for step in ((grow, grow + 0.75) if index == 0 else (grow,)) for side in (1.0, -1.0)] if grow > 1e-6 else [])
        for shift in shifts:
            try:
                plan = attempt(size, shift)
            except ValueError as exc:
                refusal = refusal or exc
                continue
            notes = []
            total = width + 2.0 * sidewalk
            if index:
                fitted = f'차도 {size[0]:g}m·보도 {size[1]:g}m' if kind == 'VEHICLE' else f'폭 {size[0]:g}m'
                notes.append(f'폭 {total:g}m는 이 자리에 들어가지 않아 {fitted}로 놓았습니다.')
            if shift:
                notes.append(f'옆 다리·도로와 겹치지 않도록 다리를 옆으로 {abs(shift):g}m 옮겼습니다.')
            plan['note'] = ' '.join(notes)
            return plan
    if '기울기' in str(refusal) or '경사' in str(refusal):
        raise ValueError(
            f'폭 {width + 2.0 * sidewalk:g}m로 넓히면 양 끝이 도로에서 더 물러나 다리가 짧아지고, 오르내리는 기울기가 한계를 넘습니다. '
            '더 좁게 하거나, 다리를 지우고 더 길게 다시 놓으세요.'
        )
    raise refusal


def build_snap_cache(env) -> dict:
    """Precompute world-space road endpoints, road segments, and bridge landings for 60fps hover snap."""
    from building_creator.core.frames import point
    from building_creator.core.road_curves import curved
    from building_creator.core.roads import identities

    frames = env.data.get('frames', {})
    linked_roads = {
        m['road_id']
        for j in env.data.get('road_junctions', {}).values()
        for m in j.get('members', ())
    }
    road_ends: list[dict] = []
    road_segs: list[dict] = []
    bridge_ends: list[dict] = []
    bridge_decks: list[dict] = []

    for rid, r in env.data.get('roads', {}).items():
        pts = r.get('points', ())
        if len(pts) < 2:
            continue
        fr = frames.get(r.get('frame_id'), {'origin': [0.0, 0.0, 0.0], 'yaw': 0.0})
        wpts = [point(fr, p) for p in pts]
        half_r = float(r.get('width', 4.0)) * 0.5 + float(r.get('sidewalk', 0.0))
        if rid not in linked_roads:
            road_ends.append({'road_id': rid, 'pos': wpts[0], 'half': half_r})
            road_ends.append({'road_id': rid, 'pos': wpts[-1], 'half': half_r})
        _pids, sids = identities(r, rid)
        for i, (pa, pb) in enumerate(zip(wpts, wpts[1:])):
            if curved(r, sids[i]):
                continue
            road_segs.append({'road_id': rid, 'a': pa, 'b': pb, 'half': half_r})

    for bid, br in env.data.get('bridges', {}).items():
        pts = br.get('points', ())
        if len(pts) != 2:
            continue
        fr = frames.get(br.get('frame_id'), {'origin': [0.0, 0.0, 0.0], 'yaw': 0.0})
        w0, w1 = point(fr, pts[0]), point(fr, pts[1])
        half_b = float(br.get('width', 2.0)) * 0.5
        span_len = math.hypot(w1[0] - w0[0], w1[1] - w0[1])
        ramp_len = float(br.get('approach_length', 0.0))
        if span_len - 2.0 * ramp_len > 0.5:
            bridge_decks.append({
                'bridge_id': bid,
                'a': w0,
                'b': w1,
                'length': span_len,
                'ramp': ramp_len,
                'half': half_b + float(br.get('sidewalk', 0.0)),
                'top': float(br.get('deck_height', 0.0)) + float(fr['origin'][2]),
                'rail': float(br.get('rail_height', 1.1)),
            })
        for end_idx, (ep, op) in enumerate(((w0, w1), (w1, w0))):
            occupied = any(
                math.hypot(re['pos'][0] - ep[0], re['pos'][1] - ep[1]) <= max(2.8, re['half'] + half_b + 0.9)
                for re in road_ends
            )
            bridge_ends.append({
                'bridge_id': bid,
                'end_idx': end_idx,
                'pos': ep,
                'other': op,
                'half': half_b,
                'occupied': occupied,
            })

    hubs: list[dict] = []
    for hid, hub in env.data.get('connection_hubs', {}).items():
        fr = frames.get(hub.get('frame_id'), {'origin': [0.0, 0.0, 0.0], 'yaw': 0.0})
        cw = point(fr, hub['center'])
        hubs.append({
            'hub_id': hid,
            'pos': cw,
            'radius': float(hub.get('radius', 2.4)),
            'port_count': len(hub.get('ports', [])),
            'style': str(hub.get('style', 'BRIDGEHEAD')),
        })

    return {
        'road_ends': road_ends,
        'road_segs': road_segs,
        'bridge_ends': bridge_ends,
        'bridge_decks': bridge_decks,
        'hubs': hubs,
    }


def solve_short_bridge_to_road_snap(
    env,
    region_id: str,
    world_a: Sequence[float],
    world_b: Sequence[float],
    *,
    city=None,
) -> dict | None:
    """When clicking across a short gap (<4.5m) between an existing bridge end and a road, extend that bridge flush to the road curb."""
    from building_creator.application.commands.bridges import propose as bridge_propose
    from building_creator.core.city import CityDocument
    from building_creator.core.frames import point
    from building_creator.core.parcels import root

    region = env.data['regions'].get(region_id)
    if not region:
        return None
    gid = region['ground_id']
    physical_gid = root(env.data, gid)
    frame = env.data['frames'][region['frame_id']]

    la = point(frame, [float(world_a[0]), float(world_a[1]), float(world_a[2])], inverse=True)
    lb = point(frame, [float(world_b[0]), float(world_b[1]), float(world_b[2])], inverse=True)
    if math.hypot(lb[0] - la[0], lb[1] - la[1]) > 5.5:
        return None

    # Check if one end is near an existing editable PEDESTRIAN bridge landing and the other is near a road
    def _near_road_local(pt_loc: Sequence[float]) -> tuple[float, list[float]] | None:
        best_r = None
        for r in env.data.get('roads', {}).values():
            if root(env.data, r['ground_id']) != physical_gid:
                continue
            r_fr = env.data['frames'][r['frame_id']]
            r_pts = [point(frame, point(r_fr, p), inverse=True) for p in r.get('points', ())]
            r_half = float(r.get('width', 2.2)) * 0.5 + float(r.get('sidewalk', 0.0))
            for pa, pb in zip(r_pts, r_pts[1:]):
                d, t, qx, qy = _project_to_seg_2d(pt_loc[0], pt_loc[1], pa, pb)
                if d <= max(2.5, r_half + 1.4):
                    qz = pa[2] + t * (pb[2] - pa[2])
                    if best_r is None or d < best_r[0]:
                        best_r = (d, [qx, qy, qz])
        return best_r

    for br_pt, rd_pt in ((la, lb), (lb, la)):
        br_snap = _bridge_landing_snap_local(env, region, frame, physical_gid, br_pt, half=1.0)
        if br_snap is None:
            continue
        rd_hit = _near_road_local(rd_pt)
        if rd_hit is None:
            continue
        bid = br_snap['bridge_id']
        br = env.data['bridges'].get(bid)
        if not br or br.get('kind') != 'PEDESTRIAN' or br.get('region_id') != region_id:
            continue
        if any(br.get(k) for k in ('locked', 'detached', 'user_modified', 'overrides')):
            continue
        br_fr = env.data['frames'][br['frame_id']]
        ep_world = point(br_fr, br['points'][br_snap['end_idx']])
        pinned_idx = 1 - br_snap['end_idx']
        pinned_world = point(br_fr, br['points'][pinned_idx])
        road_world = point(frame, rd_hit[1])
        gap = math.hypot(road_world[0] - ep_world[0], road_world[1] - ep_world[1])
        if gap > 5.0:
            continue

        # Re-solve this bridge from road_world to pinned_world (excluding itself from obstacles)
        env_without = env.edited(lambda d, key=bid: d['bridges'].pop(key, None))
        try:
            if br_snap['end_idx'] == 0:
                solved = solve_pedestrian_bridge(env_without, region_id, road_world, pinned_world, preferred_width=br['width'])
                new_lpts = [point(br_fr, solved['world_start'], inverse=True), list(br['points'][1])]
                w_start, w_end = solved['world_start'], tuple(float(v) for v in pinned_world)
            else:
                solved = solve_pedestrian_bridge(env_without, region_id, pinned_world, road_world, preferred_width=br['width'])
                new_lpts = [list(br['points'][0]), point(br_fr, solved['world_end'], inverse=True)]
                w_start, w_end = tuple(float(v) for v in pinned_world), solved['world_end']
        except Exception:
            continue

        town = city if (city is not None and not city.read_only) else CityDocument().edited(
            lambda d: d.update(version='1.2.0')
        )
        try:
            q = bridge_propose(
                env,
                town,
                region_id,
                'EDIT',
                bridge_id=bid,
                kind='PEDESTRIAN',
                points=new_lpts,
                water_ids=solved['water_ids'],
                reset=True,
                width=solved['width'],
                sidewalk=0.0,
                deck_thickness=float(br.get('deck_thickness', 0.4)),
                deck_height=solved['deck_height'] - float(br_fr['origin'][2]),
                approach_length=solved['approach_length'],
                pier_spacing=solved['pier_spacing'],
                pier_size=float(br.get('pier_size', 0.5)),
                rail_height=float(br.get('rail_height', 1.1)),
                water_clearance=float(br.get('water_clearance', 0.5)),
                wave_allowance=float(br.get('wave_allowance', 0.2)),
                channel_clearance=solved['channel_clearance'],
                foundation_embed=float(br.get('foundation_embed', 0.75)),
            )
            if not q['blocked'] or _is_veg_only_block(q['report']['reasons']):
                return {
                    'mode': 'BRIDGE_EXTEND_TO_ROAD',
                    'bridge_id': bid,
                    'region_id': region_id,
                    'world_start': w_start,
                    'world_end': w_end,
                    'deck_height': solved['deck_height'],
                    'approach_length': solved['approach_length'],
                    'pier_spacing': solved['pier_spacing'],
                    'width': solved['width'],
                    'channel_clearance': solved['channel_clearance'],
                    'water_ids': solved['water_ids'],
                }
        except Exception:
            continue
    return None


def preview_hover_snap(
    snap_cache: dict,
    mode: str,
    pt_a: Sequence[float] | None,
    hover: Sequence[float] | None,
    width: float,
    sidewalk: float,
) -> dict:
    """Fast (<0.1ms) live hover snap preview for Viewport HUD and gold snap crosshair."""
    result = {'kind': '', 'label': '', 'point': None}
    if not snap_cache or hover is None:
        return result
    half = max(0.5, float(width) * 0.5 + float(sidewalk))

    def _find_point_snap(pt: Sequence[float]) -> tuple[str, str, tuple[float, float, float]] | None:
        px, py = float(pt[0]), float(pt[1])
        for hub in snap_cache.get('hubs', ()):
            hp = hub['pos']
            if math.hypot(px - hp[0], py - hp[1]) <= max(2.8, hub['radius'] + 1.2):
                lbl = (
                    f'연결점 모듈({hub["port_count"]}갈래) · 클릭 시 갈래 추가/교체'
                    if hub['port_count'] > 0
                    else '연결점 모듈에 바로 연결'
                )
                return ('HUB_PORT', lbl, (float(hp[0]), float(hp[1]), float(hp[2])))
        if mode == 'ROAD_DRAW':
            # Occupied bridge landings take priority over road_ends so users see the warning before clicking
            for item in snap_cache['bridge_ends']:
                if not item.get('occupied'):
                    continue
                wp = item['pos']
                if math.hypot(px - wp[0], py - wp[1]) <= max(3.5, item['half'] * 1.5 + half + 1.2):
                    return ('OCCUPIED', '이미 도로가 연결된 다리 끝 · 클릭 시 교체/갈래 선택', (float(wp[0]), float(wp[1]), float(wp[2])))
            for item in snap_cache['road_ends']:
                wp = item['pos']
                if math.hypot(px - wp[0], py - wp[1]) <= max(2.6, item['half'] + half + 0.8):
                    return ('EXTEND', '기존 도로 끝 이어 그리기', (float(wp[0]), float(wp[1]), float(wp[2])))
            for item in snap_cache['bridge_ends']:
                wp = item['pos']
                if math.hypot(px - wp[0], py - wp[1]) <= max(3.5, item['half'] * 1.5 + half + 1.2):
                    return ('BRIDGE_LINK', '다리 끝점 + 연결점 모듈 자동 연결', (float(wp[0]), float(wp[1]), float(wp[2])))
            for seg in snap_cache['road_segs']:
                d, t, qx, qy = _project_to_seg_2d(px, py, seg['a'], seg['b'])
                if d <= max(2.8, seg['half'] + half + 1.5):
                    qz = seg['a'][2] + t * (seg['b'][2] - seg['a'][2])
                    return ('T_JUNCTION', 'T자 교차로 자동 합치기', (float(qx), float(qy), float(qz)))
        elif mode == 'BRIDGE_DRAW':
            # The cursor is on another bridge's level deck itself: the new bridge joins that deck.
            if len(pt) >= 3:
                for deck in snap_cache.get('bridge_decks', ()):
                    ax, ay = deck['a'][0], deck['a'][1]
                    vx, vy = (deck['b'][0] - ax) / deck['length'], (deck['b'][1] - ay) / deck['length']
                    station = (px - ax) * vx + (py - ay) * vy
                    lateral = abs((px - ax) * -vy + (py - ay) * vx)
                    if (
                        lateral <= deck['half'] + 0.35
                        and deck['ramp'] <= station <= deck['length'] - deck['ramp']
                        and deck['top'] - 0.25 <= float(pt[2]) <= deck['top'] + deck['rail'] + 0.55
                    ):
                        return ('DECK_JOIN', '다리 상판에 바로 이어 붙이기', (float(px), float(py), float(deck['top'])))
            for item in snap_cache['bridge_ends']:
                wp = item['pos']
                if math.hypot(px - wp[0], py - wp[1]) <= max(3.0, item['half'] * 1.5 + 1.4):
                    return ('OCCUPIED', '이미 다리가 연결된 위치 · 클릭 시 교체/갈래 선택', (float(wp[0]), float(wp[1]), float(wp[2])))
            for item in snap_cache['road_ends']:
                wp = item['pos']
                if math.hypot(px - wp[0], py - wp[1]) <= 2.8:
                    return ('ROAD_BRIDGE', '도로 끝점 자동 연결', (float(wp[0]), float(wp[1]), float(wp[2])))
            for seg in snap_cache['road_segs']:
                d, t, qx, qy = _project_to_seg_2d(px, py, seg['a'], seg['b'])
                if d <= max(2.5, seg['half'] + half + 0.8):
                    qz = seg['a'][2] + t * (seg['b'][2] - seg['a'][2])
                    return ('CURB_SNAP', '도로 연석 + 교두보 연결점 자동 생성', (float(qx), float(qy), float(qz)))
        return None

    # Check short-gap bridge-to-road flush extension when dragging between a bridge end and a nearby road
    if mode in ('ROAD_DRAW', 'BRIDGE_DRAW') and pt_a is not None:
        dist_ab = math.hypot(hover[0] - pt_a[0], hover[1] - pt_a[1])
        if 0.2 <= dist_ab <= 5.5:
            def _near_br(p):
                return any(math.hypot(p[0] - b['pos'][0], p[1] - b['pos'][1]) <= max(3.5, b['half'] * 1.5 + 2.0) for b in snap_cache['bridge_ends'])
            def _near_rd(p):
                for seg in snap_cache['road_segs']:
                    d, t, qx, qy = _project_to_seg_2d(p[0], p[1], seg['a'], seg['b'])
                    if d <= max(2.5, seg['half'] + 1.4):
                        return (float(qx), float(qy), float(seg['a'][2] + t * (seg['b'][2] - seg['a'][2])))
                return None
            if _near_br(pt_a) and (rd_p := _near_rd(hover)) is not None:
                return {'kind': 'BRIDGE_EXTEND_TO_ROAD', 'label': '다리 끝을 도로 연석에 밀착 연장', 'point': rd_p}
            if _near_br(hover) and (rd_p := _near_rd(pt_a)) is not None:
                return {'kind': 'BRIDGE_EXTEND_TO_ROAD', 'label': '다리 끝을 도로 연석에 밀착 연장', 'point': rd_p}

    # Check Cross-intersection first when dragging second point in ROAD_DRAW
    if mode == 'ROAD_DRAW' and pt_a is not None:
        for seg in snap_cache['road_segs']:
            hit = _seg_intersect_2d(pt_a, hover, seg['a'], seg['b'])
            if hit is not None:
                _t1, t2, ix, iy = hit
                if math.hypot(pt_a[0] - ix, pt_a[1] - iy) <= seg['half'] + 1.0 or math.hypot(hover[0] - ix, hover[1] - iy) <= seg['half'] + 1.0:
                    continue
                iz = seg['a'][2] + t2 * (seg['b'][2] - seg['a'][2])
                return {'kind': 'CROSS', 'label': '십자(+) 교차로 자동 합치기', 'point': (float(ix), float(iy), float(iz))}

    snapped = _find_point_snap(hover)
    if snapped is None and pt_a is not None:
        snapped = _find_point_snap(pt_a)
    if snapped is not None:
        return {'kind': snapped[0], 'label': snapped[1], 'point': snapped[2]}
    return result
