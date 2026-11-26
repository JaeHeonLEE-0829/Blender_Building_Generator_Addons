"""Authoritative 3D Modular Connection Hub schema, validation, and occupancy detection. No bpy.

A Connection Hub (`connection_hubs`) is a real 3D architectural module (bridgehead plaza,
roundabout, or stone-stepped transition deck) that cleanly joins any combination of roads
and bridges at arbitrary angles and elevations without gaps, kinks, or floating cliffs.
"""
from __future__ import annotations

import math
from typing import Sequence

from building_creator.core.values import stable_id, validate_id

VERSION = '1.0.0'
STYLES = ('BRIDGEHEAD', 'PLAZA', 'ROUNDABOUT')
MATERIALS = ('sidewalk', 'asphalt', 'retaining')
PORT_KINDS = ('ROAD', 'BRIDGE')
PORT_ENDS = ('START', 'END', 'INTERIOR', 'INTERIOR_A', 'INTERIOR_B')
FLAGS = ('locked', 'detached', 'user_modified', 'overrides')


def known(record) -> bool:
    return isinstance(record, dict) and record.get('hub_version') == VERSION


def _finite_vec(value, length: int, label: str) -> list[float]:
    if not isinstance(value, (list, tuple)) or len(value) != length:
        raise ValueError(f'연결점 모듈 좌표 형식이 잘못되었습니다: {label}')
    out = []
    for item in value:
        if type(item) not in (int, float) or not math.isfinite(item):
            raise ValueError(f'연결점 모듈 좌표가 유한 숫자가 아닙니다: {label}')
        out.append(float(item))
    return out


def _finite_number(record: dict, key: str, lo: float, hi: float, hid: str) -> float:
    val = record.get(key)
    if type(val) not in (int, float) or not math.isfinite(val) or not (lo <= val <= hi):
        raise ValueError(f'연결점 모듈 치수 범위 밖입니다: {key} / {hid}')
    return float(val)


def validate_port(port: dict, hid: str) -> None:
    if not isinstance(port, dict):
        raise ValueError(f'연결점 포트 형식이 잘못되었습니다: {hid}')
    pid = port.get('port_id')
    if not isinstance(pid, str) or not pid.strip():
        raise ValueError(f'연결점 포트 ID가 비어 있습니다: {hid}')
    if port.get('target_kind') not in PORT_KINDS:
        raise ValueError(f'지원하지 않는 연결점 대상 종류입니다: {port.get("target_kind")} / {hid}')
    if not isinstance(port.get('target_id'), str) or not port['target_id']:
        raise ValueError(f'연결점 대상 ID가 비어 있습니다: {hid}')
    if port.get('target_end') not in PORT_ENDS:
        raise ValueError(f'연결점 끝점 구분이 잘못되었습니다: {port.get("target_end")} / {hid}')
    _finite_vec(port.get('point'), 3, f'{hid}:{pid}:point')
    direction = _finite_vec(port.get('direction'), 2, f'{hid}:{pid}:direction')
    if math.hypot(direction[0], direction[1]) <= 1e-6:
        raise ValueError(f'연결점 포트 방향 벡터 길이가 0입니다: {hid}:{pid}')
    _finite_number(port, 'width', 0.8, 32.0, f'{hid}:{pid}')
    _finite_number(port, 'sidewalk', 0.0, 6.0, f'{hid}:{pid}')


def validate_record(hub: dict) -> None:
    hid = hub.get('hub_id', '')
    validate_id(hid, 'chub')
    if not known(hub):
        raise ValueError('미지원 연결점 모듈 기록을 보존합니다: ' + hid)
    if hub.get('style') not in STYLES:
        raise ValueError('지원하지 않는 연결점 모듈 스타일입니다: ' + hid)
    if hub.get('material') not in MATERIALS:
        raise ValueError('지원하지 않는 연결점 모듈 포장 재질입니다: ' + hid)
    _finite_vec(hub.get('center'), 3, f'{hid}:center')
    _finite_number(hub, 'radius', 1.4, 18.0, hid)
    ports = hub.get('ports')
    if not isinstance(ports, list):
        raise ValueError('연결점 포트 목록 형식이 잘못되었습니다: ' + hid)
    seen_ports: set[str] = set()
    for port in ports:
        validate_port(port, hid)
        pid = port['port_id']
        if pid in seen_ports:
            raise ValueError(f'중복된 연결점 포트 ID입니다: {hid}:{pid}')
        seen_ports.add(pid)


def validate(data: dict, *, local: bool = False) -> None:
    from building_creator.core.environment import contains

    for hid, hub in sorted(data.get('connection_hubs', {}).items()):
        if hid != hub.get('hub_id'):
            raise ValueError('연결점 모듈 ID가 원래 기록과 다릅니다: ' + hid)
        validate_record(hub)
        region = data.get('regions', {}).get(hub.get('region_id'))
        ground = data.get('grounds', {}).get(hub.get('ground_id'))
        if region is None or ground is None:
            raise ValueError('연결점 모듈의 구역·지면 참조가 끊어졌습니다: ' + hid)
        if any(hub.get(k) != region.get(k) for k in ('ground_id', 'owner_id', 'frame_id')):
            if not (local and hub.get('ground_id') == region.get('ground_id')):
                raise ValueError('연결점 모듈의 소유자·프레임·지면 참조가 일치하지 않습니다: ' + hid)
        cx, cy = hub['center'][0], hub['center'][1]
        if not contains(ground['bounds'], cx, cy):
            raise ValueError('연결점 모듈 중심이 지면 범위를 벗어납니다: ' + hid)


def _project_seg_2d(
    px: float, py: float, a: Sequence[float], b: Sequence[float]
) -> tuple[float, float, float, float]:
    dx, dy = b[0] - a[0], b[1] - a[1]
    len2 = dx * dx + dy * dy
    if len2 <= 1e-12:
        return (math.hypot(px - a[0], py - a[1]), 0.0, float(a[0]), float(a[1]))
    t = max(0.0, min(1.0, ((px - a[0]) * dx + (py - a[1]) * dy) / len2))
    qx, qy = a[0] + t * dx, a[1] + t * dy
    return (math.hypot(px - qx, py - qy), t, qx, qy)


def _sample_bridge_path_at_along(br: dict, end_name: str, along_from_end: float) -> list[float]:
    """Evaluate exact 3D point on a bridge's deck/ramp `along_from_end` meters inward from START or END."""
    from building_creator.core.bridges import shape as bridge_shape

    spec = bridge_shape(br)
    path = spec['path'] if end_name == 'START' else list(reversed(spec['path']))
    rem = max(0.0, float(along_from_end))
    for a, b in zip(path, path[1:]):
        seg = math.hypot(b[0] - a[0], b[1] - a[1])
        if seg <= 1e-6:
            continue
        if rem <= seg:
            t = rem / seg
            return [
                a[0] + (b[0] - a[0]) * t,
                a[1] + (b[1] - a[1]) * t,
                a[2] + (b[2] - a[2]) * t,
            ]
        rem -= seg
    return list(path[-1])


def _road_surface_z_at(env_data: dict, physical_gid: str, to_local, pt: Sequence[float], reach: float) -> float | None:
    """Surface height of the road whose edge is within `reach` of `pt` (sidewalk top if it has one)."""
    from building_creator.core.parcels import root

    best = None
    for r in env_data.get('roads', {}).values():
        if root(env_data, r['ground_id']) != physical_gid:
            continue
        raw_pts = r.get('points', ())
        if len(raw_pts) < 2:
            continue
        walk = float(r.get('sidewalk', 0.0))
        r_half = float(r.get('width', 4.0)) * 0.5 + walk
        lpts = [to_local(r['frame_id'], p) for p in raw_pts]
        for pa, pb in zip(lpts, lpts[1:]):
            d, t, _qx, _qy = _project_seg_2d(float(pt[0]), float(pt[1]), pa, pb)
            if d <= r_half + reach and (best is None or d - r_half < best[0]):
                seg = math.hypot(pb[0] - pa[0], pb[1] - pa[1]) or 1.0
                lateral = abs((pb[0] - pa[0]) * (float(pt[1]) - pa[1]) - (pb[1] - pa[1]) * (float(pt[0]) - pa[0])) / seg
                # In line with the road's end the toe meets the carriageway, not the raised sidewalk.
                on_sidewalk = walk > 0.0 and lateral > float(r.get('width', 4.0)) * 0.5
                best = (d - r_half, pa[2] + t * (pb[2] - pa[2]) + (0.15 if on_sidewalk else 0.0))
    return None if best is None else best[1]


def road_end_setback(port: dict, others: Sequence[dict], margin: float = 0.6) -> float:
    """How far a road's end must be cut back to stand clear of the other branches of a joint.

    A road drawn up to (or past) the line of another branch has its end face in that branch's
    way: part of the face looks at the branch's side, its sidewalk ends in front of the other's
    lanes. Cut back along its own line until the whole face has passed out of the other's way
    (and a little more, for the corner between them), the two meet as clean mouths and the
    joint can pave the turn between them.
    """
    px, py = float(port['point'][0]), float(port['point'][1])
    dx, dy = (float(v) for v in port.get('into', port['direction']))
    norm = math.hypot(dx, dy) or 1.0
    dx, dy = dx / norm, dy / norm
    half = float(port['width']) * 0.5 + float(port.get('sidewalk', 0.0))
    need = 0.0
    for other in others:
        ox, oy = float(other['point'][0]), float(other['point'][1])
        ex, ey = (float(v) for v in other.get('into', other['direction']))
        length = math.hypot(ex, ey) or 1.0
        ex, ey = ex / length, ey / length
        mx, my = -ey, ex
        reach = max(0.65, float(other['width']) * 0.5 + float(other.get('sidewalk', 0.0)))
        drift = dx * mx + dy * my          # how fast a cut moves the face across the other's way
        if abs(drift) < 0.5:
            continue                       # within 30 degrees of in line: they meet end to end
        toward = 1.0 if drift > 0.0 else -1.0
        sides = [((px - dy * half * side - ox) * mx + (py + dx * half * side - oy) * my) * toward for side in (1.0, -1.0)]
        if max(sides) <= -reach or min(sides) >= reach:
            continue                       # not in its way at all
        need = max(need, max((reach + margin - value) / abs(drift) for value in sides))
    return need


def gentle(ports: Sequence[dict]) -> bool:
    """Mouths the paving between them can join in one surface: level, or no two more than a 10 % slope apart."""
    def height(port):
        return float(port.get('anchor_z', port['point'][2]))

    return all(
        abs(height(a) - height(b)) <= max(0.30, 0.10 * math.dist(a['point'][:2], b['point'][:2]))
        for i, a in enumerate(ports) for b in ports[i + 1:]
    )


def _seat_road_ends(env_data: dict, ports: list, seen_targets: set, excluded, to_local) -> None:
    """Cut each road end of a joint back to a clean mouth and take the joints that cut overlaps into this one.

    Worked out on a copy and kept only if the mouths can then be paved in one surface: a road is
    never cut back for a joint that is going to be drawn another way.
    """
    from copy import deepcopy

    from building_creator.core.bridge_road_joints import _curved, road_joint
    from building_creator.core.road_junctions import laid

    bound = {ep.get('road_id') for b in env_data.get('bridges', {}).values() for ep in b.get('road_endpoints', ())}
    for position in range(len(ports)):
        port = ports[position]
        if port['target_kind'] != 'ROAD' or port['target_end'] not in ('START', 'END') or port['target_id'] in bound:
            continue
        rid = port['target_id']
        road = env_data['roads'][rid]
        first = port['target_end'] == 'START'
        end, inner = (road['points'][0], road['points'][1]) if first else (road['points'][-1], road['points'][-2])
        run = math.hypot(inner[0] - end[0], inner[1] - end[1])
        if run <= 2.0:
            continue
        try:
            if (0 if first else len(road['points']) - 2) in _curved(road, rid):
                continue                   # a curved end is not cut along its chord
        except (KeyError, ValueError):
            pass
        along = [(inner[0] - end[0]) / run, (inner[1] - end[1]) / run]
        # No further than the bend after this stretch (half of a road that is one stretch: its
        # other end may be seated too), nor within 5 m of the road's next crossing.
        room = run - 1.0 if len(road['points']) > 2 else run * 0.5 - 0.5
        for junction in env_data.get('road_junctions', {}).values():
            if any(m.get('road_id') == rid for m in junction.get('members', ())):
                reach = (junction['center'][0] - end[0]) * along[0] + (junction['center'][1] - end[1]) * along[1]
                if reach > 0.0:
                    room = min(room, reach - 5.0)
        half_road = float(road['width']) * 0.5 + float(road.get('sidewalk', 0.0) or 0.0)
        # The port may already stand in from the road's end (a hub well above or below it).
        origin = to_local(road['frame_id'], end)
        scale = math.hypot(*(float(v) for v in port['into'])) or 1.0
        ux, uy = float(port['into'][0]) / scale, float(port['into'][1]) / scale
        lead = max(0.0, (port['point'][0] - origin[0]) * ux + (port['point'][1] - origin[1]) * uy)
        trial = deepcopy(ports)
        seat = trial[position]
        taken: set = set()
        floor, cut = 0.0, lead
        for _ in range(8):
            need = max(road_end_setback(seat, [o for o in trial if o is not seat]), floor - lead)
            cut = lead + max(0.0, min(need, room - lead))
            grown = False
            for bid, br in sorted(env_data.get('bridges', {}).items()):
                if bid in excluded or len(br.get('points', ())) != 2 or br.get('frame_id') != road.get('frame_id'):
                    continue
                for index, end_name in enumerate(('START', 'END')):
                    key = ('BRIDGE', bid, end_name)
                    found = next((o for o in trial if (o['target_kind'], o['target_id'], o['target_end']) == key), None)
                    if found is not None and found.get('merged'):
                        continue
                    joint = road_joint(env_data, br, index)
                    if joint is None or joint['road_id'] != rid:
                        continue
                    spans = [
                        ((m[0] - end[0]) * along[0] + (m[1] - end[1]) * along[1], abs((m[0] - end[0]) * -along[1] + (m[1] - end[1]) * along[0]))
                        for m in joint['mouth']
                    ]
                    # Beside this very stretch of the road, not another leg of a road that bends.
                    if any(d < -1.0 or d > run + 1.0 or off > half_road + 1.0 for d, off in spans):
                        continue
                    if min(d for d, _off in spans) > cut + 1.5:
                        continue
                    # Its whole mouth has to come inside the cut, or it keeps its joint beside the road.
                    whole = max(d for d, _off in spans) + 0.6
                    if whole > room:
                        continue
                    if found is not None:
                        found['merged'] = True
                        found['direction'] = list(found.get('into', found['direction']))
                        found.pop('joint', None)
                    else:
                        ep = to_local(br['frame_id'], br['points'][index])
                        op = to_local(br['frame_id'], br['points'][1 - index])
                        span = math.hypot(op[0] - ep[0], op[1] - ep[1]) or 1.0
                        into = [round((op[0] - ep[0]) / span, 6), round((op[1] - ep[1]) / span, 6)]
                        trial.append({
                            'port_id': stable_id('hpt', *key), 'target_kind': 'BRIDGE', 'target_id': bid, 'target_end': end_name,
                            'point': [round(ep[0], 5), round(ep[1], 5), round(ep[2], 5)], 'direction': into, 'into': into,
                            'width': round(float(br.get('width', 2.4)), 4), 'sidewalk': round(float(br.get('sidewalk', 0.0)), 4),
                            # This junction has taken the landing from the joint it had beside the road.
                            'merged': True,
                        })
                        if br.get('kind') in ('ROAD', 'VEHICLE'):
                            trial[-1]['paved'] = True
                    taken.add(key)
                    floor = max(floor, whole)
                    grown = True
            if not grown:
                break
        if cut - lead <= 0.05:
            continue
        # The height of the road as it is laid there (level through its crossings), not the
        # straight line between its recorded points.
        try:
            line = laid(env_data, rid)['points']
        except (KeyError, ValueError):
            line = road['points']
        mouth = (end[0] + along[0] * cut, end[1] + along[1] * cut)
        rise, nearest = (inner[2] - end[2]) / run * cut, None
        for a, b in zip(line, line[1:]):
            length2 = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2
            t = 0.0 if length2 <= 1e-18 else max(0.0, min(1.0, ((mouth[0] - a[0]) * (b[0] - a[0]) + (mouth[1] - a[1]) * (b[1] - a[1])) / length2))
            gap = math.hypot(mouth[0] - a[0] - (b[0] - a[0]) * t, mouth[1] - a[1] - (b[1] - a[1]) * t)
            if nearest is None or gap < nearest:
                nearest, rise = gap, a[2] + (b[2] - a[2]) * t - end[2]
        seat['point'] = [round(origin[0] + ux * cut, 5), round(origin[1] + uy * cut, 5), round(origin[2] + rise, 5)]
        # The joint meets the road at its mouth now, not at the end it was drawn to.
        seat['anchor_z'] = seat['point'][2]
        seat['trim'] = round(cut, 4)
        if not gentle(trial):
            continue                       # cannot be paved in one surface: the road keeps its end
        ports[:] = trial
        seen_targets.update(taken)


def discover_ports_around(
    env_data: dict,
    region_id: str,
    center_local: Sequence[float],
    radius: float,
    *,
    exclude_ids: Sequence[str] = (),
    search_extra: float = 2.6,
    max_dz: float = 2.6,
) -> list[dict]:
    """Scan roads & bridges near `center_local` (in region frame) and synthesize clean hub ports."""
    from building_creator.core.frames import point
    from building_creator.core.parcels import root

    region = env_data.get('regions', {}).get(region_id)
    if not region:
        return []
    frames = env_data.get('frames', {})
    frame = frames.get(region.get('frame_id'), {'origin': [0.0, 0.0, 0.0], 'yaw': 0.0})
    physical_gid = root(env_data, region['ground_id'])
    excluded = set(exclude_ids or ())

    def _to_region_local(other_frame_id: str, pt: Sequence[float]) -> list[float]:
        if other_frame_id == region.get('frame_id'):
            return [float(pt[0]), float(pt[1]), float(pt[2])]
        other_fr = frames.get(other_frame_id, {'origin': [0.0, 0.0, 0.0], 'yaw': 0.0})
        return [float(v) for v in point(frame, point(other_fr, pt), inverse=True)]

    cx, cy, cz_ref = float(center_local[0]), float(center_local[1]), float(center_local[2])
    ports: list[dict] = []
    seen_targets: set[tuple[str, str, str]] = set()

    # 1. Bridges (start or end landing near hub, respecting vertical elevation proximity)
    for bid, br in sorted(env_data.get('bridges', {}).items()):
        if bid in excluded or root(env_data, br['ground_id']) != physical_gid:
            continue
        pts = br.get('points', ())
        if len(pts) != 2:
            continue
        l0 = _to_region_local(br['frame_id'], pts[0])
        l1 = _to_region_local(br['frame_id'], pts[1])
        span = math.hypot(l1[0] - l0[0], l1[1] - l0[1])
        if span < 0.5:
            continue
        max_d = radius + search_extra
        for end_name, ep, op in (('START', l0, l1), ('END', l1, l0)):
            d = math.hypot(ep[0] - cx, ep[1] - cy)
            if d > max_d:
                continue
            if abs(ep[2] - cz_ref) > max_dz:
                continue
            # Outward direction from hub INTO the bridge deck (ep -> op)
            vx = (op[0] - ep[0]) / span
            vy = (op[1] - ep[1]) / span
            into_x, into_y = vx, vy
            if d > 0.25:
                rx, ry = (ep[0] - cx) / d, (ep[1] - cy) / d
                if rx * vx + ry * vy < -0.35:
                    vx, vy = rx, ry
            vlen = math.hypot(vx, vy)
            if vlen <= 1e-6:
                continue
            ux, uy = vx / vlen, vy / vlen
            # If the bridge landing falls INSIDE the hub circle, sample the exact 3D point on the
            # bridge's approach ramp right where the bridge emerges from the hub rim!
            raw_ep_z = ep[2]
            rel_along = (ep[0] - cx) * ux + (ep[1] - cy) * uy
            # A landing already at hub height meets the hub at its own toe. Sampling
            # further up its rising approach would ask for steps onto the ramp.
            # On a sloping road, or beside a sidewalk, "level" means flush with the road
            # surface where the toe is, not equal to the height at the hub centre.
            level_landing = abs(raw_ep_z - cz_ref) <= 0.30
            if not level_landing:
                toe_road_z = _road_surface_z_at(env_data, physical_gid, _to_region_local, ep, float(br.get('width', 2.4)) * 0.5 + 0.3)
                level_landing = toe_road_z is not None and abs(raw_ep_z - toe_road_z) <= 0.06
            if rel_along < radius + 0.35 and not level_landing:
                advance = min(span * 0.42, (radius + 0.40) - rel_along)
                if advance > 0.05:
                    br_pt_local = _sample_bridge_path_at_along(br, end_name, advance)
                    ep = _to_region_local(br['frame_id'], br_pt_local)
            key = ('BRIDGE', bid, end_name)
            if key in seen_targets:
                continue
            seen_targets.add(key)
            ports.append({
                'port_id': stable_id('hpt', *key),
                'target_kind': 'BRIDGE',
                'target_id': bid,
                'target_end': end_name,
                'point': [round(ep[0], 5), round(ep[1], 5), round(ep[2], 5)],
                'direction': [round(ux, 6), round(uy, 6)],
                # Along the bridge itself, away from this end (`direction` may be turned from the hub).
                'into': [round(into_x, 6), round(into_y, 6)],
                'width': round(float(br.get('width', 2.4)), 4),
                'sidewalk': round(float(br.get('sidewalk', 0.0)), 4),
                'anchor_z': round(float(raw_ep_z), 5),
            })
            # Whether cars use this branch is recorded on the port: the hub is drawn from its
            # own record alone, so changing a bridge never redraws a hub behind its back.
            if br.get('kind') in ('ROAD', 'VEHICLE'):
                ports[-1]['paved'] = True
            # Where the deck itself runs on to the road's edge, the hub only builds what is
            # under it: the masonry outlines and the ramp down into the gutter.
            from building_creator.core.bridge_road_joints import road_joints

            curb = road_joints(env_data, br)[0 if end_name == 'START' else 1]
            if curb is not None:
                def _local(outline):
                    return [[round(c, 5) for c in _to_region_local(br['frame_id'], v)] for v in outline]

                ports[-1]['joint'] = {'supports': [_local(o) for o in curb['supports']]}
                if curb['ramp']:
                    ports[-1]['joint']['ramp'] = _local(curb['ramp'])

    # 2. Roads (endpoint or continuous interior highway pass-through)
    for rid, r in sorted(env_data.get('roads', {}).items()):
        if rid in excluded or root(env_data, r['ground_id']) != physical_gid:
            continue
        raw_pts = r.get('points', ())
        if len(raw_pts) < 2:
            continue
        lpts = [_to_region_local(r['frame_id'], p) for p in raw_pts]
        rw = float(r.get('width', 4.0))
        rsw = float(r.get('sidewalk', 0.0))
        r_half = rw * 0.5 + rsw

        matched_endpoint = False
        end_reach = radius + search_extra
        end_dist = {
            end_name: math.hypot(ep[0] - cx, ep[1] - cy)
            for end_name, ep in (('START', lpts[0]), ('END', lpts[-1]))
        }
        # A road shorter than the hub's reach has both ends inside it. It still arrives
        # from one side only: its far end is the same road, not a second approach, and
        # counting it made a 4 m road on a hill look like a junction with a height step.
        far_end = ''
        if max(end_dist.values()) <= end_reach:
            road_len = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(lpts, lpts[1:]))
            if road_len <= 2.0 * end_reach:
                far_end = 'START' if end_dist['START'] > end_dist['END'] else 'END'
        for end_name, ep, adj in (('START', lpts[0], lpts[1]), ('END', lpts[-1], lpts[-2])):
            d = end_dist[end_name]
            if end_name == far_end or d > end_reach or abs(ep[2] - cz_ref) > max_dz:
                continue
            seg_len = math.hypot(adj[0] - ep[0], adj[1] - ep[1])
            if seg_len <= 1e-4:
                continue
            vx, vy = (adj[0] - ep[0]) / seg_len, (adj[1] - ep[1]) / seg_len
            into_x, into_y = vx, vy
            if d > 0.25:
                rx, ry = (ep[0] - cx) / d, (ep[1] - cy) / d
                if rx * vx + ry * vy < -0.35:
                    vx, vy = rx, ry
            vlen = math.hypot(vx, vy)
            if vlen <= 1e-6:
                continue
            ux, uy = vx / vlen, vy / vlen
            # If the road endpoint sits inside the hub circle, advance smoothly along the road segment to the hub rim
            raw_ep_z = ep[2]
            rel_along = (ep[0] - cx) * ux + (ep[1] - cy) * uy
            # A road end already at hub height is joined at its real end face.
            if rel_along < radius + 0.20 and abs(raw_ep_z - cz_ref) > 0.30:
                advance = min(seg_len * 0.85, (radius + 0.25) - rel_along)
                if advance > 0.05:
                    t_adv = advance / seg_len
                    ep = [
                        ep[0] + (adj[0] - ep[0]) * t_adv,
                        ep[1] + (adj[1] - ep[1]) * t_adv,
                        ep[2] + (adj[2] - ep[2]) * t_adv,
                    ]
            key = ('ROAD', rid, end_name)
            if key in seen_targets:
                continue
            seen_targets.add(key)
            matched_endpoint = True
            ports.append({
                'port_id': stable_id('hpt', *key),
                'target_kind': 'ROAD',
                'target_id': rid,
                'target_end': end_name,
                'point': [round(ep[0], 5), round(ep[1], 5), round(ep[2], 5)],
                'direction': [round(ux, 6), round(uy, 6)],
                # Along the road itself, away from this end.
                'into': [round(into_x, 6), round(into_y, 6)],
                'width': round(rw, 4),
                'sidewalk': round(rsw, 4),
                'anchor_z': round(float(raw_ep_z), 5),
            })

        if matched_endpoint:
            continue

        # Check road interior segments (e.g., mountain highway passing along/through a bridgehead hub)
        best_seg = None
        for pa, pb in zip(lpts, lpts[1:]):
            d, t, qx, qy = _project_seg_2d(cx, cy, pa, pb)
            qz = pa[2] + t * (pb[2] - pa[2])
            if d <= radius + r_half + 2.2 and abs(qz - cz_ref) <= max_dz:
                if best_seg is None or d < best_seg[0]:
                    best_seg = (d, qx, qy, qz, pa, pb)
        if best_seg is not None:
            d, qx, qy, qz, pa, pb = best_seg
            seg_len = max(1e-6, math.hypot(pb[0] - pa[0], pb[1] - pa[1]))
            tx, ty = (pb[0] - pa[0]) / seg_len, (pb[1] - pa[1]) / seg_len
            if d <= radius + r_half + 0.45:
                # Hub straddles the highway -> open BOTH opposite pass-through road gates so traffic is NEVER blocked!
                for tag, sign in (('INTERIOR_A', -1.0), ('INTERIOR_B', 1.0)):
                    key = ('ROAD', rid, tag)
                    if key in seen_targets:
                        continue
                    seen_targets.add(key)
                    ex = qx + sign * tx * (radius + 0.25)
                    ey = qy + sign * ty * (radius + 0.25)
                    ports.append({
                        'port_id': stable_id('hpt', *key),
                        'target_kind': 'ROAD',
                        'target_id': rid,
                        'target_end': tag,
                        'point': [round(ex, 5), round(ey, 5), round(qz, 5)],
                        'direction': [round(sign * tx, 6), round(sign * ty, 6)],
                        'width': round(rw, 4),
                        'sidewalk': round(rsw, 4),
                    })
            else:
                vx, vy = (qx - cx) / max(d, 1e-6), (qy - cy) / max(d, 1e-6)
                curb_dist = max(0.0, d - r_half)
                txp = cx + vx * (curb_dist + 0.25)
                typ = cy + vy * (curb_dist + 0.25)
                key = ('ROAD', rid, 'INTERIOR')
                if key not in seen_targets:
                    seen_targets.add(key)
                    port_w = min(max(3.0, radius * 1.4), max(rw, 4.2))
                    ports.append({
                        'port_id': stable_id('hpt', *key),
                        'target_kind': 'ROAD',
                        'target_id': rid,
                        'target_end': 'INTERIOR',
                        'point': [round(txp, 5), round(typ, 5), round(qz, 5)],
                        'direction': [round(vx, 6), round(vy, 6)],
                        'width': round(port_w, 4),
                        'sidewalk': 0.0,
                    })

    # Road ends that reach into the way of another branch are cut back to a clean mouth, and the
    # joints that cut overlaps become part of this junction. Not beside a through road: there the
    # road's own edge is the joint.
    if not any(p['target_end'].startswith('INTERIOR') for p in ports):
        _seat_road_ends(env_data, ports, seen_targets, excluded, _to_region_local)

    return ports


def compute_hub_center_z(ports: Sequence[dict], fallback_z: float) -> float:
    """Choose the cleanest deck elevation for a hub given its connected ports."""
    if not ports:
        return float(fallback_z)
    def _port_z(p: dict) -> float:
        return float(p.get('anchor_z', p['point'][2]))
    road_ports = [p for p in ports if p.get('target_kind') == 'ROAD']
    bridge_ports = [p for p in ports if p.get('target_kind') == 'BRIDGE']
    interior_roads = [p for p in road_ports if p.get('target_end') in ('INTERIOR', 'INTERIOR_A', 'INTERIOR_B')]
    if interior_roads:
        return round(sum(_port_z(p) for p in interior_roads) / len(interior_roads), 5)
    if road_ports and bridge_ports:
        rz = sum(_port_z(p) for p in road_ports) / len(road_ports)
        bz = sum(_port_z(p) for p in bridge_ports) / len(bridge_ports)
        if abs(rz - bz) <= 0.35:
            return round((rz + bz) * 0.5, 5)
        return round(rz, 5)
    if road_ports:
        return round(sum(_port_z(p) for p in road_ports) / len(road_ports), 5)
    return round(sum(_port_z(p) for p in bridge_ports) / len(bridge_ports), 5)


def detect_occupied_connections(
    env_data: dict,
    region_id: str,
    world_pt: Sequence[float],
    *,
    mode: str = 'ROAD_DRAW',
    radius: float = 3.6,
) -> list[dict]:
    """Detect existing hubs, already-linked bridge landings, or overlapping bridges at `world_pt`."""
    from building_creator.core.frames import point
    from building_creator.core.parcels import root

    region = env_data.get('regions', {}).get(region_id)
    if not region:
        return []
    frames = env_data.get('frames', {})
    physical_gid = root(env_data, region['ground_id'])
    wx, wy = float(world_pt[0]), float(world_pt[1])

    def _world(fid: str, pt: Sequence[float]) -> list[float]:
        fr = frames.get(fid, {'origin': [0.0, 0.0, 0.0], 'yaw': 0.0})
        return [float(v) for v in point(fr, pt)]

    # Pre-collect world endpoints of roads & bridges on this ground
    road_ends: list[tuple[str, str, list[float], float]] = []
    for rid, r in env_data.get('roads', {}).items():
        if root(env_data, r['ground_id']) != physical_gid:
            continue
        pts = r.get('points', ())
        if len(pts) < 2:
            continue
        r_half = float(r.get('width', 4.0)) * 0.5 + float(r.get('sidewalk', 0.0))
        road_ends.append((rid, 'START', _world(r['frame_id'], pts[0]), r_half))
        road_ends.append((rid, 'END', _world(r['frame_id'], pts[-1]), r_half))

    bridge_records: list[tuple[str, dict, list[float], list[float], float]] = []
    for bid, br in env_data.get('bridges', {}).items():
        if root(env_data, br['ground_id']) != physical_gid:
            continue
        pts = br.get('points', ())
        if len(pts) != 2:
            continue
        w0 = _world(br['frame_id'], pts[0])
        w1 = _world(br['frame_id'], pts[1])
        bridge_records.append((bid, br, w0, w1, float(br.get('width', 2.4))))

    hits: list[dict] = []

    # 1. Existing Connection Hub within reach
    for hid, hub in sorted(env_data.get('connection_hubs', {}).items()):
        if root(env_data, hub['ground_id']) != physical_gid:
            continue
        cw = _world(hub['frame_id'], hub['center'])
        hr = float(hub.get('radius', 2.4))
        dist = math.hypot(wx - cw[0], wy - cw[1])
        if dist <= max(radius, hr + 1.4):
            ports = hub.get('ports', [])
            if ports:
                # Pick most relevant replaceable target (prefer same kind as draw mode)
                want_kind = 'BRIDGE' if mode == 'BRIDGE_DRAW' else 'ROAD'
                _interior = ('INTERIOR', 'INTERIOR_A', 'INTERIOR_B')
                rep = next((p for p in ports if p['target_kind'] == want_kind and p['target_end'] not in _interior), None)
                if rep is None:
                    rep = next((p for p in ports if p['target_end'] not in _interior), ports[0])
                hits.append({
                    'dist': dist,
                    'kind': 'HUB',
                    'id': hid,
                    'hub_id': hid,
                    'replace_kind': rep['target_kind'],
                    'replace_id': rep['target_id'],
                    'port_count': len(ports),
                    'center_world': cw,
                    'label_ko': f'이미 {len(ports)}개의 도로·다리가 연결된 연결점 모듈이 있습니다',
                })

    # 2. Existing Bridge landing or corridor
    for bid, br, w0, w1, bw in bridge_records:
        for end_idx, ep in enumerate((w0, w1)):
            d = math.hypot(wx - ep[0], wy - ep[1])
            if d > max(radius, bw * 0.75 + 1.8):
                continue
            if mode == 'BRIDGE_DRAW':
                # Placing another bridge at an existing bridge's landing!
                hits.append({
                    'dist': d,
                    'kind': 'BRIDGE',
                    'id': bid,
                    'hub_id': '',
                    'replace_kind': 'BRIDGE',
                    'replace_id': bid,
                    'port_count': 1,
                    'center_world': ep,
                    'label_ko': f'이 위치에는 이미 다리({bid[-6:]})가 연결되어 있습니다',
                })
            else:
                # ROAD_DRAW: check if this bridge landing ALREADY has a connected road endpoint
                attached_roads = [
                    rid
                    for rid, _end, rep_pt, r_half in road_ends
                    if math.hypot(rep_pt[0] - ep[0], rep_pt[1] - ep[1]) <= max(2.8, r_half + bw * 0.5 + 0.9)
                ]
                if attached_roads:
                    hits.append({
                        'dist': d,
                        'kind': 'BRIDGE_OCCUPIED',
                        'id': attached_roads[0],
                        'hub_id': '',
                        'replace_kind': 'ROAD',
                        'replace_id': attached_roads[0],
                        'port_count': 1 + len(attached_roads),
                        'center_world': ep,
                        'label_ko': f'이 다리 끝({bid[-6:]})에는 이미 도로({attached_roads[0][-6:]})가 연결되어 있습니다',
                    })
        # A click on another bridge's span is not an occupied spot: the new bridge joins
        # that deck at its edge (or lands beside it). Asking to replace the bridge, or
        # planting a hub in mid-air under it, only got in the way.

    # Deduplicate by (kind, id) keeping closest
    hits.sort(key=lambda item: (0 if item['kind'] == 'HUB' else 1, item['dist']))
    unique: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for item in hits:
        key = (item['replace_kind'], item['replace_id'])
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return unique
