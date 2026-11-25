"""Safe one-click remedies for Guided Hub warnings and blocked preview drafts."""
from __future__ import annotations

from copy import deepcopy
import math
import bpy
from bpy.props import StringProperty


def _dispatch_result(result: set[str]) -> set[str]:
    return {'FINISHED'} if result == {'RUNNING_MODAL'} else result


def _candidate_offsets(step: float = 1.0, max_radius: float = 48.0) -> list[tuple[float, float]]:
    """Return concentric offsets ordered strictly by distance from the current spot."""
    seen: set[tuple[int, int]] = set()
    points: list[tuple[float, float]] = []
    ring_count = max(1, int(round(max_radius / step)))
    for ring in range(1, ring_count + 1):
        r = ring * step
        samples = max(12, int(round(2 * math.pi * ring)))
        for k in range(samples):
            angle = (2 * math.pi * k) / samples
            dx = round(math.cos(angle) * r, 3)
            dy = round(math.sin(angle) * r, 3)
            key = (int(round(dx * 20)), int(round(dy * 20)))
            if key not in seen and (dx != 0.0 or dy != 0.0):
                seen.add(key)
                points.append((dx, dy))
    points.sort(key=lambda xy: (math.hypot(xy[0], xy[1]), abs(xy[1]), abs(xy[0])))
    return points


def _environment_allows_move(scene, env, world_env: dict, pid: str, candidate: dict, shape: dict) -> bool:
    """Check ground, parcel, road, and site pad constraints before invoking `city_change`."""
    from building_creator.core.city import corners, overlaps
    from building_creator.core.environment import bounds_of, contains, polygon_distance, road_strips
    from building_creator.generators.environment import raw_height

    old_site = world_env['sites'].get(candidate.get('site_id'), {})
    parcel_id = old_site.get('parcel_id')
    if parcel_id:
        try:
            from building_creator.blender.parcel_movement import proposal as move_proposal
            origin = candidate.get('_origin_xy', candidate['position'][:2])
            delta = [candidate['position'][0] - origin[0], candidate['position'][1] - origin[1]]
            if abs(delta[0]) <= 1e-7 and abs(delta[1]) <= 1e-7:
                return False
            prop = move_proposal(
                scene,
                mode='HOUSE',
                placement_id=pid,
                delta=delta,
                follow=scene.bc_city.follow_terrain,
            )
            return not prop.get('blocked', True)
        except Exception:
            return False

    plot = corners({**candidate, 'clearance': 0}, shape, extra=3.0)
    grounds = [
        (gid, g)
        for gid, g in world_env['grounds'].items()
        if all(
            polygon_distance(*v[:2], g['world_polygon']) <= 1e-6
            if 'world_polygon' in g
            else contains(g['bounds'], *v[:2])
            for v in plot
        )
    ]
    if old_site:
        grounds = [item for item in grounds if item[0] == old_site['ground_id']]
    if len(grounds) != 1:
        return False

    gid, ground = grounds[0]
    if ground['kind'] == 'EXTERNAL':
        return False

    if scene.bc_city.follow_terrain:
        local = env.data['grounds'][gid]
        if local.get('frame_id'):
            from building_creator.core.frames import point as frame_point, resolve
            frame = resolve(world_env['frames'], local['frame_id'])
            xy = frame_point(frame, candidate['position'], inverse=True)
            candidate['position'][2] = (
                raw_height(local, *xy[:2], [s for s in world_env['strokes'] if s['ground_id'] == gid])
                + frame['origin'][2]
            )
        else:
            candidate['position'][2] = raw_height(
                ground,
                *candidate['position'][:2],
                [s for s in world_env['strokes'] if s['ground_id'] == gid],
            )

    pbox = bounds_of(plot)
    for sid, site in world_env['sites'].items():
        if site.get('placement_id') == pid:
            continue
        if site['ground_id'] == gid:
            sbox = bounds_of(site['polygon'])
            if not (pbox[2] < sbox[0] or sbox[2] < pbox[0] or pbox[3] < sbox[1] or sbox[3] < pbox[1]):
                if overlaps(plot, site['polygon']):
                    return False

    for road in world_env['roads'].values():
        if road['ground_id'] == gid:
            if any(overlaps(plot, strip) for strip in road_strips(road)):
                return False

    return True


def _clamp_road_grade_settings(scene) -> bool:
    """Clamp active road creation/editing control-point Z within 9.5% grade."""
    from building_creator.blender.adapters.environment import load_environment
    from building_creator.core.frames import point
    from building_creator.core.roads import identities

    s = scene.bc_environment
    max_grade = 0.095

    if s.road_action == 'CREATE':
        dx = s.road_end_position[0] - s.road_position[0]
        dy = s.road_end_position[1] - s.road_position[1]
        horiz = math.hypot(dx, dy)
        if horiz <= 1e-6:
            return False
        dz = s.road_end_position[2] - s.road_position[2]
        limit = horiz * max_grade
        clamped_z = (
            s.road_position[2] + math.copysign(limit, dz)
            if abs(dz) > limit
            else s.road_position[2]
        )
        s.road_end_position = (
            s.road_end_position[0],
            s.road_end_position[1],
            round(clamped_z, 4),
        )
        return True

    env = load_environment(scene)
    if env is None or env.read_only:
        return False
    road = env.data.get('roads', {}).get(s.road_selection_id)
    if not road or len(road.get('points', ())) < 2:
        return False

    frame = env.data['frames'][road['frame_id']]
    world_pts = [point(frame, p) for p in road['points']]
    pts, segs = identities(road, s.road_selection_id)

    if s.road_action == 'ADD':
        if s.road_insertion == 'START':
            anchors = [world_pts[0]]
        elif s.road_insertion == 'END':
            anchors = [world_pts[-1]]
        else:
            seg_idx = segs.index(s.road_segment_id) if s.road_segment_id in segs else 0
            anchors = [world_pts[seg_idx], world_pts[min(seg_idx + 1, len(world_pts) - 1)]]
    else:
        idx = pts.index(s.road_point_id) if s.road_point_id in pts else 0
        anchors = []
        if idx > 0:
            anchors.append(world_pts[idx - 1])
        if idx + 1 < len(world_pts):
            anchors.append(world_pts[idx + 1])

    if not anchors:
        return False

    px, py, pz = float(s.road_position[0]), float(s.road_position[1]), float(s.road_position[2])
    low = -math.inf
    high = math.inf
    for ax, ay, az in anchors:
        dist = math.hypot(px - ax, py - ay)
        allow = dist * max_grade
        low = max(low, az - allow)
        high = min(high, az + allow)

    if low <= high:
        target_z = min(max(pz, low), high)
    else:
        nearest = min(anchors, key=lambda a: math.hypot(px - a[0], py - a[1]))
        dist = math.hypot(px - nearest[0], py - nearest[1])
        dz = pz - nearest[2]
        allow = dist * max_grade
        target_z = nearest[2] + (math.copysign(allow, dz) if abs(dz) > allow else dz)

    s.road_position = (px, py, round(target_z, 4))
    return True


def _collect_obstructing_veg_targets(scene, domain: str, raw_reasons: tuple[str, ...]) -> tuple[str, list[list[float]], float]:
    """Identify `(ground_id, world_centers, clear_radius)` for unlocked plants blocking `domain`."""
    from building_creator.blender.adapters.environment import load_environment, load_environment_plan
    from building_creator.core.environment import polygon_distance, road_strips
    from building_creator.core.frames import point
    from building_creator.core.parcels import root
    from building_creator.core.vegetation import plant_radius, rows as veg_rows
    from building_creator.core.water_network import strip

    env = load_environment(scene)
    if env is None or env.read_only or not env.data.get('grounds'):
        return ('', [], 0.8)

    plan = load_environment_plan(scene)
    ptr = scene.as_pointer()
    s = scene.bc_environment
    data = env.data
    frames = data.get('frames', {})

    def _to_world_poly(frame_id: str | None, poly):
        fr = frames.get(frame_id, {'origin': [0.0, 0.0, 0.0], 'yaw': 0.0}) if frame_id else {'origin': [0.0, 0.0, 0.0], 'yaw': 0.0}
        return [point(fr, [p[0], p[1], 0.0])[:2] for p in poly]

    target_polys: list[list[list[float]]] = []
    inferred_gid = ''
    soil_blend_margin = 0.5

    try:
        if domain == 'ROAD':
            from building_creator.operators import roads as road_op
            from building_creator.core.road_curves import transform as road_transform
            draft = road_op._drafts.get(ptr, {})
            after = (draft.get('report') or {}).get('after')
            if isinstance(after, dict) and after.get('points'):
                inferred_gid = root(data, after['ground_id'])
                g_rec = data['grounds'].get(inferred_gid, {})
                soil_blend_margin = float(after.get('blend', 3.0)) + float(g_rec.get('cell_size', 2.0)) * 1.65
                fr = frames.get(after.get('frame_id'), {'origin': [0.0, 0.0, 0.0], 'yaw': 0.0})
                w_road = road_transform(after, lambda p: point(fr, p))
                target_polys.extend(list(road_strips(w_road)))
            elif s.road_action == 'CREATE':
                half = float(s.road_edit_width) * 0.5 + float(s.road_edit_sidewalk)
                soil_blend_margin = 3.0 + 2.0 * 1.65
                target_polys.append(strip(list(s.road_position), list(s.road_end_position), max(0.5, half)))

        elif domain == 'BRIDGE':
            from building_creator.operators import bridges as bridge_op
            from building_creator.core.bridges import shape as bridge_shape
            entry = bridge_op._drafts.get(ptr, {})
            prop = entry.get('proposal', entry) if isinstance(entry, dict) else {}
            after = (prop.get('report') or {}).get('after')
            if isinstance(after, dict) and len(after.get('points', ())) == 2:
                inferred_gid = root(data, after['ground_id'])
                spec = bridge_shape(after)
                fid = after.get('frame_id')
                for poly in [spec['footprint']] + [p['polygon'] for p in spec['supports']]:
                    target_polys.append(_to_world_poly(fid, poly))
            else:
                half = (float(s.bridge_width) + 2.0 * float(s.bridge_sidewalk)) * 0.5 + 0.35
                target_polys.append(strip(list(s.bridge_start), list(s.bridge_end), max(0.75, half)))

        elif domain == 'WATER':
            from building_creator.operators import water_network as water_op
            from building_creator.core.water_surface import layout as water_layout
            entry = water_op._drafts.get(ptr, {})
            prop = entry.get('proposal', entry) if isinstance(entry, dict) else {}
            cand = prop.get('candidate') or prop.get('environment')
            if cand is not None:
                for wspec in water_layout(cand.data).values():
                    inferred_gid = inferred_gid or root(data, wspec['ground_id'])
                    g_rec = data['grounds'].get(inferred_gid, {})
                    soil_blend_margin = max(soil_blend_margin, float(g_rec.get('cell_size', 2.0)) * 1.65)
                    target_polys.append(_to_world_poly(wspec.get('frame_id'), wspec['outline']))

        elif domain in ('LAYOUT', 'PARCEL_LAYOUT'):
            from building_creator.operators import parcel_layout as layout_op
            draft = layout_op._drafts.get(ptr, {})
            for row in draft.get('report', ()) if isinstance(draft, dict) else ():
                site = row.get('site') if isinstance(row, dict) else None
                if isinstance(site, dict) and site.get('polygon'):
                    inferred_gid = inferred_gid or root(data, site['ground_id'])
                    fid = site.get('frame_id')
                    target_polys.append(_to_world_poly(fid, site['polygon']))
                    acc = site.get('access', ())
                    for a, b in zip(acc, acc[1:]):
                        target_polys.append(_to_world_poly(fid, strip(a, b, 1.1)))

        elif domain in ('FACILITY', 'POLE'):
            from building_creator.operators import facilities as fac_op
            from building_creator.core.facilities import areas as facility_areas
            entry = fac_op._drafts.get(ptr, {})
            prop = entry.get('proposal', entry) if isinstance(entry, dict) else {}
            after = (prop.get('report') or {}).get('after')
            if isinstance(after, dict) and after.get('ground_id'):
                inferred_gid = root(data, after['ground_id'])
                fid = after.get('frame_id')
                for poly in facility_areas(after):
                    target_polys.append(_to_world_poly(fid, poly))

        elif domain == 'FENCE':
            from building_creator.operators import fences as fence_op
            from building_creator.core.fences import layout as fence_layout
            prop = fence_op._drafts.get(ptr, {})
            after = (prop.get('report') or {}).get('after')
            cand = prop.get('environment')
            if isinstance(after, dict) and after.get('ground_id') and cand is not None:
                inferred_gid = root(data, after['ground_id'])
                fid = after.get('frame_id')
                for part in fence_layout(cand.data, after):
                    target_polys.append(_to_world_poly(fid, part.get('clearance_polygon', part['footprint'])))
    except Exception:
        pass

    if not inferred_gid:
        from building_creator.blender.property_groups.environment import target_ground
        try:
            inferred_gid = root(data, target_ground(scene, env))
        except Exception:
            inferred_gid = next(iter(data['grounds']))

    joined_reasons = ' '.join(raw_reasons)
    candidates: list[tuple[str, list[float], float, str]] = []

    veg_settings = data.get('vegetation', {}).get(inferred_gid, {})
    if 'frozen_points' in veg_settings:
        fr = frames.get(veg_settings.get('frame_id'), {'origin': [0.0, 0.0, 0.0], 'yaw': 0.0})
        for kind, row in veg_rows(veg_settings):
            wpt = list(point(fr, row[:3]))
            key = str(row[6]) if len(row) > 6 else ''
            candidates.append((kind, wpt, float(row[3]), key))
    elif plan is not None:
        for comp in plan.components:
            if comp.geometry_value('kind') != 'ENV_SCATTER':
                continue
            sem = comp.component.get('semantic', '')
            if not sem.startswith('scatter:' + inferred_gid + ':'):
                continue
            geom = comp.payload['geometry']
            fr = geom.get('frame', {'origin': [0.0, 0.0, 0.0], 'yaw': 0.0})
            for kind, rows in geom.get('groups', {}).items():
                for row in rows:
                    wpt = list(point(fr, row[:3]))
                    key = str(row[6]) if len(row) > 6 else ''
                    candidates.append((kind, wpt, float(row[3]), key))

    matched_centers: list[list[float]] = []
    seen_xy: set[tuple[int, int]] = set()
    for kind, wpt, scale, key in candidates:
        prad = plant_radius(kind, scale)
        by_id = bool(
            key
            and (
                key in joined_reasons
                or (len(key) >= 12 and key[-12:] in joined_reasons)
            )
        )
        by_poly = bool(
            target_polys
            and any(
                polygon_distance(wpt[0], wpt[1], poly) < max(prad + 0.5, soil_blend_margin)
                for poly in target_polys
            )
        )
        if by_id or by_poly:
            bucket = (int(round(wpt[0] * 20)), int(round(wpt[1] * 20)))
            if bucket not in seen_xy:
                seen_xy.add(bucket)
                matched_centers.append(wpt)

    return (inferred_gid, matched_centers, 1.2)


def _execute_clear_obstructing_trees(
    context, scene, fallback_domain: str, *, auto_retry: bool = False
) -> set[str]:
    from building_creator.blender import vegetation_runtime as vr
    from building_creator.blender.live_apply import _DOMAIN_PREVIEW_CALLS, queue_live_commit_after_busy
    from building_creator.blender.selection_intent import active_draft_status
    from building_creator.operators import vegetation as veg_op

    draft = active_draft_status(context)
    raw_domain = (fallback_domain or draft.domain or 'ROAD').strip().upper()
    domain_aliases = {
        'LAYOUT': 'PARCEL_LAYOUT',
        'MOVEMENT': 'PARCEL_MOVEMENT',
    }
    resume_domain = domain_aliases.get(raw_domain, raw_domain)

    gid, centers, clear_radius = _collect_obstructing_veg_targets(
        scene, raw_domain, draft.raw_reasons
    )
    if not gid or not centers:
        raise ValueError('자동으로 정리할 수 있는 주변 일반 식생을 찾지 못했습니다. 잠긴 식생인지 확인하세요.')

    if draft.active and draft.cancel_operator and '.' in draft.cancel_operator:
        mod_name, op_name = draft.cancel_operator.split('.', 1)
        getattr(getattr(bpy.ops, mod_name), op_name)(**draft.cancel_kwargs)

    s = scene.bc_environment
    s.veg_ground_id = gid
    s.veg_action = 'REMOVE'
    s.veg_filter = 'ALL'
    s.veg_radius = clear_radius

    veg_prop = vr.proposal(scene, centers, action='REMOVE')
    removed_cnt = len(veg_prop.get('report', {}).get('removed', ()))
    protected_cnt = len(veg_prop.get('report', {}).get('protected', ()))
    if removed_cnt == 0 and protected_cnt > 0:
        raise ValueError('걸리는 식생이 잠금 보호 상태입니다. 식생 잠금을 먼저 해제하세요.')
    if removed_cnt == 0:
        raise ValueError('자동 정리할 일반 식생이 없습니다.')

    veg_op._incoming[scene.as_pointer()] = veg_prop
    res = bpy.ops.building_creator.vegetation(action='STROKE')
    if res == {'CANCELLED'}:
        return {'CANCELLED'}

    if resume_domain in _DOMAIN_PREVIEW_CALLS:
        queue_live_commit_after_busy(scene, resume_domain, veg_cleared=auto_retry)
    return _dispatch_result(res)


def _execute_auto_fit_bridge_terrain(context, scene) -> set[str]:
    """Adjust landing contour / sculpt shallow valley pass if needed, then re-commit BRIDGE."""
    from building_creator.application.commands.bridges import PARAMETERS, propose
    from building_creator.application.commands.environment import height_strokes
    from building_creator.blender import bridge_editor
    from building_creator.blender.adapters.city import load_city
    from building_creator.blender.adapters.environment import load_environment
    from building_creator.blender.live_apply import queue_live_commit_after_busy
    from building_creator.blender.selection_intent import active_draft_status
    from building_creator.core.city import CityDocument
    from building_creator.generators.environment import raw_height
    from building_creator.operators import environment as env_op
    from building_creator.operators.viewport_pick import solve_pedestrian_bridge

    draft = active_draft_status(context)
    if draft.active and draft.cancel_operator and '.' in draft.cancel_operator:
        mod_name, op_name = draft.cancel_operator.split('.', 1)
        getattr(getattr(bpy.ops, mod_name), op_name)(**draft.cancel_kwargs)

    env = load_environment(scene)
    city = load_city(scene) or CityDocument().edited(lambda d: d.update(version='1.2.0'))
    if env is None or env.read_only:
        raise ValueError('편집 가능한 환경 문서가 없습니다.')

    s = scene.bc_environment
    rid = s.region_selection_id or s.region
    if rid not in env.data.get('regions', {}):
        rid = next(iter(env.data['regions']))
        s.region_selection_id = rid

    region = env.data['regions'][rid]
    gid = region['ground_id']
    ground = env.data['grounds'][gid]
    if ground.get('kind') != 'TERRAIN':
        raise ValueError('현재 지형 자동 맞춤은 기본 지형(TERRAIN)에서만 지원합니다.')

    ax, ay = float(s.bridge_start[0]), float(s.bridge_start[1])
    bx, by = float(s.bridge_end[0]), float(s.bridge_end[1])
    dist = math.hypot(bx - ax, by - ay)
    if dist < 5.0:
        ux, uy = (1.0, 0.0) if dist < 1e-6 else ((bx - ax) / dist, (by - ay) / dist)
        bx, by = ax + ux * 16.0, ay + uy * 16.0
        dist = 16.0

    def _apply_solved_to_settings(doc, solved_dict):
        s.region_selection_id = rid
        s.bridge_action = 'CREATE'
        s.bridge_kind = 'PEDESTRIAN'
        s.bridge_width = solved_dict['width']
        s.bridge_sidewalk = 0.0
        s.bridge_start = solved_dict['world_start']
        s.bridge_end = solved_dict['world_end']
        s.bridge_deck_height = solved_dict['deck_height']
        s.bridge_approach_length = solved_dict['approach_length']
        s.bridge_pier_spacing = solved_dict['pier_spacing']
        s.bridge_channel_clearance = solved_dict['channel_clearance']
        bridge_editor.choices(scene, preserve=False)
        wanted = set(solved_dict['water_ids'])
        for row in s.bridge_waters:
            row.selected = row.identity in wanted

    def _test_candidate(doc, cand_a, cand_b):
        try:
            solved = solve_pedestrian_bridge(
                doc, rid, cand_a, cand_b, preferred_width=max(2.0, float(s.bridge_width))
            )
            params = {
                'width': solved['width'],
                'sidewalk': 0.0,
                'deck_thickness': float(s.bridge_deck_thickness),
                'deck_height': solved['deck_height'] - float(doc.data['frames'][region['frame_id']]['origin'][2]),
                'approach_length': solved['approach_length'],
                'pier_spacing': solved['pier_spacing'],
                'pier_size': float(s.bridge_pier_size),
                'rail_height': float(s.bridge_rail_height),
                'water_clearance': float(s.bridge_water_clearance),
                'wave_allowance': float(s.bridge_wave_allowance),
                'channel_clearance': solved['channel_clearance'],
                'foundation_embed': float(s.bridge_foundation_embed),
            }
            from building_creator.core.frames import point
            fr = doc.data['frames'][region['frame_id']]
            lpts = [point(fr, p, inverse=True) for p in (solved['world_start'], solved['world_end'])]
            q = propose(
                doc, city, rid, 'CREATE', kind='PEDESTRIAN',
                points=lpts, water_ids=solved['water_ids'], **{k: params[k] for k in PARAMETERS},
            )
            if not q['blocked']:
                return solved
        except Exception:
            pass
        return None

    # 1. Try contour-matched search around Point B without modifying terrain first
    direct = _test_candidate(env, (ax, ay, 0.0), (bx, by, 0.0))
    if direct is not None:
        _apply_solved_to_settings(env, direct)
        return _dispatch_result(bpy.ops.building_creator.live_commit(domain='BRIDGE'))

    for dx, dy in _candidate_offsets(step=2.0, max_radius=12.0):
        cand = (bx + dx, by + dy, 0.0)
        if math.hypot(cand[0] - ax, cand[1] - ay) < 6.0:
            continue
        found = _test_candidate(env, (ax, ay, 0.0), cand)
        if found is not None:
            _apply_solved_to_settings(env, found)
            return _dispatch_result(bpy.ops.building_creator.live_commit(domain='BRIDGE'))

    # 2. Otherwise sculpt gentle level shoulders at A & B + shallow valley dip in the middle
    strokes_existing = [st for st in env.data['strokes'] if st['ground_id'] == gid]
    za_raw = raw_height(ground, ax, ay, strokes_existing)
    zb_raw = raw_height(ground, bx, by, strokes_existing)
    target_z = 0.5 * (za_raw + zb_raw)
    stamps: list[tuple[tuple[float, float, float], float, float]] = []
    if abs(za_raw - target_z) > 0.25:
        stamps.append(((ax, ay, za_raw), 7.5, target_z - za_raw))
    if abs(zb_raw - target_z) > 0.25:
        stamps.append(((bx, by, zb_raw), 7.5, target_z - zb_raw))
    # Carve a valley dip along the middle 50% of the span so deck & piers clear terrain cleanly
    for frac in (0.35, 0.50, 0.65):
        mx = ax + (bx - ax) * frac
        my = ay + (by - ay) * frac
        cur_Doc = height_strokes(env, gid, stamps) if stamps else env
        cur_strokes = [st for st in cur_Doc.data['strokes'] if st['ground_id'] == gid]
        mz = raw_height(ground, mx, my, cur_strokes)
        wanted_mid = min(za_raw, zb_raw, target_z) - 2.4
        if mz > wanted_mid:
            stamps.append(((mx, my, mz), max(6.5, dist * 0.24), wanted_mid - mz))

    sculpted = height_strokes(env, gid, stamps)
    solved_after = solve_pedestrian_bridge(
        sculpted, rid, (ax, ay, 0.0), (bx, by, 0.0), preferred_width=max(2.0, float(s.bridge_width))
    )
    _apply_solved_to_settings(sculpted, solved_after)
    env_op._edits[scene.as_pointer()] = (env.hash, sculpted)
    res = bpy.ops.building_creator.environment(action='BRUSH')
    if res == {'CANCELLED'}:
        return {'CANCELLED'}
    queue_live_commit_after_busy(scene, 'BRIDGE')
    return _dispatch_result(res)


class BC_OT_smart_fix(bpy.types.Operator):
    """Execute a safe one-click Guided Hub fix without bypassing authority transactions."""
    bl_idname = 'building_creator.smart_fix'
    bl_label = '자동 해결 / Smart Fix'
    bl_options = {'REGISTER', 'UNDO'}

    fix_id: StringProperty(default='', options={'SKIP_SAVE'})
    target_id: StringProperty(default='', options={'SKIP_SAVE'})

    def execute(self, context):
        from building_creator.operators.jobs import generation_running
        scene = getattr(context, 'scene', None)
        if scene is None:
            return {'CANCELLED'}

        try:
            if self.fix_id == 'CANCEL_ACTIVE_DRAFT':
                from building_creator.blender.selection_intent import active_draft_status
                draft = active_draft_status(context)
                if not draft.active or not draft.cancel_operator or '.' not in draft.cancel_operator:
                    return {'CANCELLED'}
                mod_name, op_name = draft.cancel_operator.split('.', 1)
                op_callable = getattr(getattr(bpy.ops, mod_name), op_name)
                return _dispatch_result(op_callable(**draft.cancel_kwargs))

            if self.fix_id == 'ENABLE_SCENE_LIGHT_VIEW':
                if context.area and context.area.type == 'VIEW_3D':
                    return _dispatch_result(
                        bpy.ops.building_creator.scene_look_controls(action='VIEW')
                    )
                for window in context.window_manager.windows:
                    if window.scene == scene:
                        for area in window.screen.areas:
                            if area.type == 'VIEW_3D':
                                with context.temp_override(area=area, space_data=area.spaces.active):
                                    return _dispatch_result(
                                        bpy.ops.building_creator.scene_look_controls(action='VIEW')
                                    )
                self.report({'WARNING'}, '3D 뷰포트를 찾지 못했습니다.')
                return {'CANCELLED'}

            if generation_running() or getattr(scene.bc_environment, 'busy', False):
                self.report({'WARNING'}, '진행 중인 작업을 먼저 완료하거나 취소하세요.')
                return {'CANCELLED'}

            if self.fix_id in ('AUTO_SCOPE_ONE', 'AUTO_SCOPE_ALL'):
                if self.target_id:
                    from building_creator.operators.city import select_root
                    select_root(context, self.target_id)
                scope = 'ONE' if self.fix_id == 'AUTO_SCOPE_ONE' else 'ALL'
                return _dispatch_result(bpy.ops.building_creator.city_edit(scope=scope))

            if self.fix_id == 'FLAT_ROOF_FOR_MODULES':
                from building_creator.operators.building import authoring_scene, selected_id
                bid = self.target_id or selected_id(context)
                work_scene = authoring_scene(context, bid)
                work_scene.bc_settings.slope = 0.0
                return _dispatch_result(bpy.ops.building_creator.generate(new_building=False))

            if self.fix_id == 'FIT_WINDOW_TO_BAY':
                from building_creator.operators.building import authoring_scene, selected_id
                bid = self.target_id or selected_id(context)
                work_scene = authoring_scene(context, bid)
                settings = work_scene.bc_settings
                if settings.architectural_style != 'LEGACY':
                    safe_width = max(0.4, round(settings.kit_bay_width * 0.6, 2))
                else:
                    safe_width = max(
                        0.4,
                        round((settings.width / max(1, settings.bays)) * 0.65, 2),
                    )
                settings.window_width = safe_width
                return _dispatch_result(bpy.ops.building_creator.generate(new_building=False))

            if self.fix_id == 'CLAMP_ROAD_GRADE':
                if not _clamp_road_grade_settings(scene):
                    self.report({'WARNING'}, '조정할 도로 제어점을 찾지 못했습니다.')
                    return {'CANCELLED'}
                return _dispatch_result(bpy.ops.building_creator.live_commit(domain='ROAD'))

            if self.fix_id == 'CLEAR_OBSTRUCTING_TREES':
                return _execute_clear_obstructing_trees(context, scene, self.target_id)

            if self.fix_id == 'AUTO_FIT_BRIDGE_TERRAIN':
                return _execute_auto_fit_bridge_terrain(context, scene)

            if self.fix_id == 'SWITCH_SLIDE_GATE':
                scene.bc_environment.fence_gate = 'SLIDE'
                return _dispatch_result(bpy.ops.building_creator.live_commit(domain='FENCE'))

            if self.fix_id == 'RESOLVE_CITY_OVERLAP':
                from building_creator.blender import city_catalog
                from building_creator.blender.adapters.city import frames, load_city
                from building_creator.blender.adapters.environment import load_environment
                from building_creator.core.city import collisions
                from building_creator.operators.city import selected as selected_city

                city = load_city(scene)
                if city is None or city.read_only:
                    self.report({'WARNING'}, '편집 가능한 도시 배치가 없습니다.')
                    return {'CANCELLED'}

                sel_obj = selected_city(context)
                pid = (
                    self.target_id
                    or (sel_obj.get('bc_city_placement_id', '') if sel_obj else '')
                )
                if not pid:
                    overlaps = city_catalog.overlapping_placements(scene)
                    pid = overlaps[0] if overlaps else ''
                if not pid or pid not in city.data.get('placements', {}):
                    self.report({'WARNING'}, '겹침을 해소할 건물을 선택하세요.')
                    return {'CANCELLED'}

                env = load_environment(scene)
                world_env = None
                if env is not None and not env.read_only:
                    from building_creator.core.environment import world_geometry
                    world_env = world_geometry(env)

                world = city.world_placements(frames(scene))
                shapes = city_catalog.design_shapes(scene, city)
                current = deepcopy(world[pid])
                did = current['design_id']
                if did not in shapes:
                    self.report({'WARNING'}, '건물 설계 치수가 아직 준비되지 않았습니다.')
                    return {'CANCELLED'}
                shape = shapes[did]
                others = {k: v for k, v in world.items() if k != pid and v['design_id'] in shapes}
                origin_xy = list(current['position'][:2])

                step = max(0.5, float(scene.bc_city.grid) if scene.bc_city.grid > 0 else 1.0)
                max_r = max(48.0, max(shape['width'], shape['depth']) * 3.0)
                for dx, dy in _candidate_offsets(step=step, max_radius=max_r):
                    cand = deepcopy(current)
                    cand['position'] = [
                        origin_xy[0] + dx,
                        origin_xy[1] + dy,
                        current['position'][2],
                    ]
                    cand['_origin_xy'] = origin_xy
                    if collisions(cand, shape, others, shapes, exclude=pid):
                        continue
                    if world_env is not None and not _environment_allows_move(
                        scene, env, world_env, pid, cand, shape
                    ):
                        continue
                    return _dispatch_result(
                        bpy.ops.building_creator.city_change(
                            action='MOVE',
                            placement_id=pid,
                            design_id=did,
                            position=tuple(cand['position']),
                            yaw=current['yaw'],
                            clearance=current['clearance'],
                        )
                    )

                self.report(
                    {'WARNING'},
                    '주변에서 겹치지 않는 빈 위치를 찾지 못했습니다. 뷰포트에서 직접 이동해 보세요.',
                )
                return {'CANCELLED'}

            self.report({'WARNING'}, f'알 수 없는 자동 해결 요청입니다: {self.fix_id}')
            return {'CANCELLED'}
        except Exception as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}


CLASSES = (BC_OT_smart_fix,)
