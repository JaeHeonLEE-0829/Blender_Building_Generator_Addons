"""Interactive 3D viewport click-pick modals for guided road, parcel, pole, and facility authoring.

All scene mutations happen only when the user confirms the final click and delegates
to the authoritative preview operators. Draw callbacks remain strictly read-only.
"""
import math
from typing import Sequence

try:
    import bpy
    from bpy.props import EnumProperty
    from mathutils import Vector
except ImportError:  # Pure-Python unit test environment outside Blender
    bpy = None  # type: ignore[assignment]
    EnumProperty = None  # type: ignore[assignment]
    Vector = None  # type: ignore[assignment]


_active: set = set()


def _project_point_to_edges(
    verts: list[tuple[float, float]],
    pt: Sequence[float],
) -> list[tuple[float, float, int, float]]:
    """Rank all polygon edges by distance to `pt`, clamping parameter `t` to [0.05, 0.95].

    Returns sorted tuples `(rounded_seg_dist, clamped_dist, edge_1based, clamped_t)`.
    """
    px, py = float(pt[0]), float(pt[1])
    n = len(verts)
    ranked: list[tuple[float, float, int, float]] = []
    for idx in range(n):
        x0, y0 = verts[idx]
        x1, y1 = verts[(idx + 1) % n]
        dx = x1 - x0
        dy = y1 - y0
        len_sq = dx * dx + dy * dy
        if len_sq <= 1e-12:
            raw_t = 0.5
        else:
            raw_t = ((px - x0) * dx + (py - y0) * dy) / len_sq
        seg_t = min(1.0, max(0.0, raw_t))
        clamped_t = min(0.95, max(0.05, raw_t))
        seg_dist = math.hypot(px - (x0 + seg_t * dx), py - (y0 + seg_t * dy))
        clamped_dist = math.hypot(px - (x0 + clamped_t * dx), py - (y0 + clamped_t * dy))
        ranked.append((round(seg_dist, 9), clamped_dist, idx + 1, clamped_t))
    ranked.sort()
    return ranked


def project_cut_onto_polygon(
    polygon_xy: Sequence[Sequence[float]],
    pt_a: Sequence[float],
    pt_b: Sequence[float],
) -> tuple[int, float, int, float]:
    """Project two 2D points onto distinct 1-based edges of `polygon_xy`.

    Edge `i` (`1..N`) runs from `polygon_xy[i - 1]` to `polygon_xy[i % N]`.
    Each edge parameter `t` is clamped to `[0.05, 0.95]` so cuts stay strictly
    inside edges rather than hitting corner vertices. When both points project to
    the same nearest edge, `pt_b` uses its second-nearest distinct edge so that
    `edge_a != edge_b`.
    """
    verts = [(float(v[0]), float(v[1])) for v in polygon_xy]
    if len(verts) < 3:
        raise ValueError('분할 다각형은 최소 3개 이상의 정점이 필요합니다.')
    if len(pt_a) < 2 or len(pt_b) < 2:
        raise ValueError('분할 기준점은 2차원 좌표 (x, y)여야 합니다.')

    ranked_a = _project_point_to_edges(verts, pt_a)
    ranked_b = _project_point_to_edges(verts, pt_b)

    edge_a = ranked_a[0][2]
    t_a = ranked_a[0][3]

    chosen_b = next(item for item in ranked_b if item[2] != edge_a)
    edge_b = chosen_b[2]
    t_b = chosen_b[3]

    return (int(edge_a), round(float(t_a), 4), int(edge_b), round(float(t_b), 4))


def _edge_point_3d(ring_3d: list[tuple[float, float, float]], edge_1based: int, t: float) -> tuple[float, float, float]:
    """Interpolate a 3D point along 1-based polygon edge `edge_1based` at ratio `t`."""
    n = len(ring_3d)
    a = ring_3d[(edge_1based - 1) % n]
    b = ring_3d[edge_1based % n]
    return (
        a[0] + (b[0] - a[0]) * t,
        a[1] + (b[1] - a[1]) * t,
        a[2] + (b[2] - a[2]) * t,
    )


def _ray_segment_distance(
    ray_origin: Sequence[float],
    ray_dir: Sequence[float],
    seg_a: Sequence[float],
    seg_b: Sequence[float],
) -> float:
    """Closest 3D distance between forward ray `origin + s * dir (s >= 0)` and `[seg_a, seg_b]`."""
    ox, oy, oz = float(ray_origin[0]), float(ray_origin[1]), float(ray_origin[2])
    ux, uy, uz = float(ray_dir[0]), float(ray_dir[1]), float(ray_dir[2])
    ax, ay, az = float(seg_a[0]), float(seg_a[1]), float(seg_a[2])
    bx, by, bz = float(seg_b[0]), float(seg_b[1]), float(seg_b[2])
    vx, vy, vz = bx - ax, by - ay, bz - az
    wx, wy, wz = ox - ax, oy - ay, oz - az

    aa = ux * ux + uy * uy + uz * uz
    bb = ux * vx + uy * vy + uz * vz
    cc = vx * vx + vy * vy + vz * vz
    dd = ux * wx + uy * wy + uz * wz
    ee = vx * wx + vy * wy + vz * wz

    if aa <= 1e-16:
        return math.inf
    if cc <= 1e-12:
        s = max(0.0, -dd / aa)
        return math.sqrt((wx + s * ux) ** 2 + (wy + s * uy) ** 2 + (wz + s * uz) ** 2)

    denom = aa * cc - bb * bb
    if denom <= 1e-12:
        s = 0.0
        t = min(1.0, max(0.0, ee / cc))
    else:
        s = (bb * ee - cc * dd) / denom
        t = (aa * ee - bb * dd) / denom
        if s < 0.0:
            s = 0.0
            t = min(1.0, max(0.0, ee / cc))
        elif t < 0.0:
            t = 0.0
            s = max(0.0, -dd / aa)
        elif t > 1.0:
            t = 1.0
            s = max(0.0, (bb - dd) / aa)

    dx = wx + s * ux - t * vx
    dy = wy + s * uy - t * vy
    dz = wz + s * uz - t * vz
    return math.sqrt(dx * dx + dy * dy + dz * dz)


def _infer_region_id(env, world_xy: Sequence[float], preferred_id: str = '', match_entity: dict | None = None) -> str:
    """Find the owning `region_id` containing `world_xy` (or best fallback)."""
    from building_creator.core.environment import polygon_distance
    from building_creator.core.frames import point
    from building_creator.core.regions import area, polygon

    regions = env.data.get('regions', {})
    if not regions:
        return ''
    frames = env.data.get('frames', {})

    def _matches_entity(region: dict) -> bool:
        if match_entity is None:
            return True
        return all(
            region.get(k) == match_entity.get(k)
            for k in ('ground_id', 'owner_id', 'frame_id')
            if k in match_entity
        )

    def _signed_dist(rid: str, region: dict) -> tuple[float, float]:
        fid = region.get('frame_id')
        if fid and fid in frames:
            local_xy = point(frames[fid], [float(world_xy[0]), float(world_xy[1]), 0.0], inverse=True)[:2]
        else:
            local_xy = [float(world_xy[0]), float(world_xy[1])]
        poly = polygon(region)
        return polygon_distance(local_xy[0], local_xy[1], poly), abs(area(poly))

    candidates = [
        (rid, r)
        for rid, r in regions.items()
        if _matches_entity(r) and not r.get('locked') and not r.get('detached')
    ]
    if not candidates:
        candidates = [(rid, r) for rid, r in regions.items() if _matches_entity(r)]
    if not candidates:
        candidates = list(regions.items())

    if preferred_id and preferred_id != 'NONE':
        for rid, r in candidates:
            if rid == preferred_id:
                dist, _ = _signed_dist(rid, r)
                if dist <= 1e-6:
                    return rid

    inside = []
    nearest = []
    for rid, r in candidates:
        dist, poly_area = _signed_dist(rid, r)
        nearest.append((dist, poly_area, rid))
        if dist <= 1e-6:
            inside.append((poly_area, rid))

    if inside:
        inside.sort()
        return inside[0][1]

    if preferred_id and preferred_id != 'NONE' and preferred_id in dict(candidates):
        return preferred_id

    nearest.sort()
    return nearest[0][2]


from building_creator.application.services.auto_merge import (
    build_snap_cache,
    preview_hover_snap,
    solve_bridge_plan,
    solve_freehand_road_endpoints,
    solve_pedestrian_bridge,
    solve_road_plan,
    solve_short_bridge_to_road_snap,
)


def _tag_all_view3d(scene=None) -> None:
    if bpy is None or getattr(bpy, 'context', None) is None:
        return
    wm = getattr(bpy.context, 'window_manager', None)
    if wm is None:
        return
    for window in wm.windows:
        if scene is not None and window.scene != scene:
            continue
        for area in window.screen.areas:
            if area.type == 'VIEW_3D':
                try:
                    area.tag_redraw()
                except ReferenceError:
                    pass


def cancel_all() -> None:
    """Cancel any active viewport pick modals cleanly."""
    if bpy is None:
        _active.clear()
        return
    for op in tuple(_active):
        try:
            op.cancel(bpy.context)
        except Exception:
            _active.discard(op)


if bpy is not None:
    _MODE_ITEMS = [
        ('ROAD_DRAW', '도로 그리기', '두 지점을 클릭해 새 도로를 놓습니다'),
        ('BRIDGE_DRAW', '다리(교량) 놓기', '두 지점을 클릭해 계곡·하천·능선 사이 다리를 놓습니다'),
        ('INFRA_ERASE', '도로·다리 클릭 지우개', '도로·교량·연결점 모듈을 클릭해 즉시 삭제합니다'),
        ('ROAD_EXTEND', '도로 이어 그리기', '선택한 도로 끝에서 다음 지점을 클릭해 연장합니다'),
        ('ROAD_MOVE_POINT', '도로 점 이동', '선택한 도로 제어점을 클릭해 새 위치로 옮깁니다'),
        ('PARCEL_SPLIT', '필지 가위 분할', '선택한 필지의 두 경계선을 클릭해 분할합니다'),
        ('POLE_CONNECT', '전신주 전선 연결', '두 전신주를 차례로 클릭해 전선을 연결합니다'),
        ('FACILITY_PLACE', '생활시설 클릭 배치', '지면을 클릭해 선택한 생활시설을 배치합니다'),
    ]

    _MODE_OWNER = {
        'ROAD_DRAW': 'ROAD',
        'BRIDGE_DRAW': 'BRIDGE',
        'INFRA_ERASE': '',
        'ROAD_EXTEND': 'ROAD',
        'ROAD_MOVE_POINT': 'ROAD',
        'PARCEL_SPLIT': 'PARCEL',
        'POLE_CONNECT': 'UTILITY',
        'FACILITY_PLACE': 'FACILITY',
    }

    class BC_OT_viewport_pick(bpy.types.Operator):
        """Click directly in the 3D Viewport to author roads, parcel splits, wires, and facilities."""

        bl_idname = 'building_creator.viewport_pick'
        bl_label = '뷰포트 클릭 지정'
        bl_options = {'REGISTER'}

        mode: EnumProperty(name='클릭 도구', items=_MODE_ITEMS, default='ROAD_DRAW')

        @classmethod
        def poll(cls, context):
            return bool(
                context
                and context.area
                and context.area.type == 'VIEW_3D'
                and context.scene is not None
            )

        def invoke(self, context, event):
            from building_creator.blender.adapters.environment import load_environment, load_environment_plan
            from building_creator.operators import city as city_ops
            from building_creator.operators import environment as env_ops
            from building_creator.operators.jobs import generation_running

            s = context.scene.bc_environment
            if generation_running() or getattr(s, 'busy', False):
                self.report({'WARNING'}, '진행 중인 작업이 완료된 뒤 다시 시도하세요.')
                return {'CANCELLED'}

            env = load_environment(context.scene)
            if env is None or env.read_only:
                self.report({'WARNING'}, '먼저 편집 가능한 배경·마을 환경을 준비하세요.')
                return {'CANCELLED'}

            preview_entry = env_ops._previews.get(context.scene.as_pointer())
            expected_owner = _MODE_OWNER.get(self.mode, '')
            if preview_entry and preview_entry.get('owner') not in (None, expected_owner):
                from building_creator.blender.selection_intent import active_draft_status
                stale = active_draft_status(context)
                if stale.active and stale.blocked and stale.cancel_operator and '.' in stale.cancel_operator:
                    mod_n, op_n = stale.cancel_operator.split('.', 1)
                    try:
                        getattr(getattr(bpy.ops, mod_n), op_n)(**stale.cancel_kwargs)
                    except Exception:
                        pass
                preview_entry = env_ops._previews.get(context.scene.as_pointer())
                if preview_entry and preview_entry.get('owner') not in (None, expected_owner):
                    self.report({'WARNING'}, '다른 미리보기를 먼저 확정하거나 취소하세요.')
                    return {'CANCELLED'}

            if _active:
                cancel_all()
            if city_ops._placing:
                city_ops.cancel_all()

            region = next((r for r in context.area.regions if r.type == 'WINDOW'), None)
            rv3d = getattr(context.area.spaces.active, 'region_3d', None) if context.area.spaces.active else None
            if region is None or rv3d is None:
                return {'CANCELLED'}

            self._scene = context.scene
            self.scene = context.scene
            self._area = context.area
            self._region = region
            self._rv3d = rv3d
            self._alive = True
            self._handler = None
            self._hover = None
            self._pt_a = None
            self._pt_a_xy = None
            self._fallback_z = 0.0
            self._road_id = ''
            self._road_region_id = ''
            self._road_width = float(getattr(s, 'road_edit_width', 4.0))
            self._road_sidewalk = float(getattr(s, 'road_edit_sidewalk', 1.0))
            self._road_world_pts = []
            self._control_points = []
            self._picked_point_id = ''
            self._picked_index = -1
            self._hovered_point_id = ''
            self._parcel_id = ''
            self._world_poly = []
            self._parcel_ring_3d = []
            self._poles = {}
            self._pole_a = ''
            self._hovered_pole = ''
            self._component_to_pole = {}
            self._skip_components = set()
            self._ground_ray_objects = []
            self._snap_cache = build_snap_cache(env) if self.mode in ('ROAD_DRAW', 'BRIDGE_DRAW') else {}
            self._hover_snap = {'kind': '', 'label': '', 'point': None}
            self._erase_targets = {}
            self._erase_comp_map = {}
            self._hovered_erase = None
            self.hud_prompt = '클릭 조작 중 · 좌클릭: 지점 선택  |  우클릭·Esc: 취소'

            plan = load_environment_plan(context.scene)
            if plan is not None:
                for entry in plan.components:
                    sem = entry.component.get('semantic', '')
                    if sem.startswith(('scatter:', 'wire:', 'fence:', 'facility:')):
                        self._skip_components.add(entry.component_id)
                    if sem.startswith('facility:'):
                        self._component_to_pole[entry.component_id] = sem.split(':', 1)[1]

            for obj in context.scene.objects:
                if obj.type != 'MESH' or obj.hide_viewport:
                    continue
                parent = obj.parent
                if (
                    obj.get('bc_city_placement_id')
                    or obj.get('bc_city_preview')
                    or (parent and parent.get('bc_city_placement_id'))
                    or obj.get('bc_environment_component') in self._skip_components
                    or any(m.type == 'NODES' for m in obj.modifiers)
                ):
                    continue
                self._ground_ray_objects.append(obj)

            if not self._setup_mode(context, env, plan):
                return {'CANCELLED'}

            self._handler = bpy.types.SpaceView3D.draw_handler_add(
                self._draw, (), 'WINDOW', 'POST_VIEW'
            )
            _active.add(self)
            context.window_manager.modal_handler_add(self)
            self._update_prompt()
            self._update_hover(context, event)
            _tag_all_view3d(self._scene)
            return {'RUNNING_MODAL'}

        def _active_semantic(self, context, plan, prefix: str) -> str:
            obj = getattr(context, 'active_object', None)
            if obj is None or plan is None:
                return ''
            cid = obj.get('bc_environment_component')
            if not cid or cid not in plan.component_index:
                return ''
            sem = plan.component_index[cid].component.get('semantic', '')
            if sem.startswith(prefix):
                return sem[len(prefix):]
            return ''

        def _setup_mode(self, context, env, plan) -> bool:
            from building_creator.core.frames import point
            from building_creator.core.parcels import world_polygon
            from building_creator.core.roads import identities

            s = self._scene.bc_environment
            frames = env.data.get('frames', {})

            if self.mode in ('ROAD_DRAW', 'BRIDGE_DRAW'):
                if not env.data.get('regions'):
                    self.report({'WARNING'}, '배치할 소유 구역이 없습니다.')
                    return False
                return True

            if self.mode == 'INFRA_ERASE':
                self._refresh_erase_targets(env, plan)
                if not self._erase_targets:
                    self.report({'WARNING'}, '지울 수 있는 도로·교량·연결점 모듈이 없습니다.')
                    return False
                return True

            if self.mode in ('ROAD_EXTEND', 'ROAD_MOVE_POINT'):
                rid = s.road_selection_id
                if rid not in env.data.get('roads', {}):
                    inferred = self._active_semantic(context, plan, 'road:')
                    if inferred in env.data.get('roads', {}):
                        rid = inferred
                        s.road_selection_id = rid
                road = env.data.get('roads', {}).get(rid)
                if not road:
                    self.report({'WARNING'}, '편집할 기존 도로를 먼저 선택하세요.')
                    return False
                frame = frames.get(road.get('frame_id'), {'origin': [0.0, 0.0, 0.0], 'yaw': 0.0})
                self._road_id = rid
                self._road_width = float(road.get('width', 4.0))
                self._road_sidewalk = float(road.get('sidewalk', 0.0))
                self._road_world_pts = [Vector(point(frame, p)) for p in road['points']]
                anchor = self._road_world_pts[-1]
                self._road_region_id = road.get('region_id') or _infer_region_id(
                    env, (anchor.x, anchor.y), preferred_id=s.road_region_id, match_entity=road
                )
                if not self._road_region_id:
                    self.report({'WARNING'}, '선택한 도로의 소유 구역을 찾을 수 없습니다.')
                    return False
                if self.mode == 'ROAD_EXTEND':
                    self._pt_a = anchor.copy()
                    self._fallback_z = float(anchor.z)
                else:
                    pts, _segs = identities(road, rid)
                    self._control_points = list(zip(pts, self._road_world_pts))
                    self._fallback_z = float(self._road_world_pts[0].z)
                return True

            if self.mode == 'PARCEL_SPLIT':
                pid = s.parcel_selection_id
                if pid not in env.data.get('parcels', {}):
                    inferred = self._active_semantic(context, plan, 'parcel:')
                    if inferred in env.data.get('parcels', {}):
                        pid = inferred
                        s.parcel_selection_id = pid
                parcel = env.data.get('parcels', {}).get(pid)
                if not parcel:
                    self.report({'WARNING'}, '분할할 필지를 먼저 선택하세요.')
                    return False
                self._parcel_id = pid
                self._world_poly = [(float(p[0]), float(p[1])) for p in world_polygon(env.data, parcel)]
                frame = frames.get(parcel.get('frame_id'), {'origin': [0.0, 0.0, 0.0], 'yaw': 0.0})
                base_z = float(frame['origin'][2])
                ring_3d: list[tuple[float, float, float]] = []
                if plan is not None:
                    entry = next(
                        (e for e in plan.components if e.component.get('semantic') == 'parcel:' + pid),
                        None,
                    )
                    if entry is not None:
                        geom = entry.payload.get('geometry', {})
                        gframe = geom.get('frame', {'origin': [0.0, 0.0, 0.0], 'yaw': 0.0})
                        gverts = geom.get('vertices', [])
                        if len(gverts) == len(self._world_poly) * 4:
                            for idx in range(0, len(gverts), 4):
                                wp = point(gframe, gverts[idx])
                                ring_3d.append((float(wp[0]), float(wp[1]), float(wp[2]) + 0.08))
                if len(ring_3d) != len(self._world_poly):
                    ring_3d = [(x, y, base_z + 0.16) for x, y in self._world_poly]
                self._parcel_ring_3d = ring_3d
                self._fallback_z = sum(v[2] for v in ring_3d) / max(1, len(ring_3d))
                return True

            if self.mode == 'POLE_CONNECT':
                for fid, item in sorted(env.data.get('facilities', {}).items()):
                    if not isinstance(item, dict):
                        continue
                    kind = str(item.get('asset_kind', ''))
                    if not kind.startswith('POLE_'):
                        continue
                    frame = frames.get(item.get('frame_id'), {'origin': [0.0, 0.0, 0.0], 'yaw': 0.0})
                    base = Vector(point(frame, item['position']))
                    self._poles[fid] = {
                        'owner_id': item.get('owner_id', ''),
                        'base': base,
                        'top': Vector((base.x, base.y, base.z + 6.8)),
                        'kind': kind,
                    }
                if len(self._poles) < 2:
                    self.report({'WARNING'}, '전선을 연결하려면 최소 2개의 전신주가 필요합니다.')
                    return False
                if s.facility_selection_id in self._poles:
                    self._pole_a = s.facility_selection_id
                first_base = next(iter(self._poles.values()))['base']
                self._fallback_z = float(first_base.z)
                return True

            if self.mode == 'FACILITY_PLACE':
                if not env.data.get('regions'):
                    self.report({'WARNING'}, '생활시설을 배치할 구역이 없습니다.')
                    return False
                return True

            return False

        def _ray(self, event):
            from bpy_extras import view3d_utils

            coord = (event.mouse_x - self._region.x, event.mouse_y - self._region.y)
            origin = view3d_utils.region_2d_to_origin_3d(self._region, self._rv3d, coord)
            direction = view3d_utils.region_2d_to_vector_3d(self._region, self._rv3d, coord).normalized()
            if not self._rv3d.is_perspective and self._rv3d.view_perspective == 'CAMERA':
                eye = self._rv3d.view_matrix.inverted().translation
                origin = origin + direction * (eye - origin).dot(direction)
            return origin, direction

        def _raycast_ground(self, context, event, fallback_z: float = 0.0):
            origin, direction = self._ray(event)
            closest = None
            for obj in self._ground_ray_objects:
                try:
                    inv = obj.matrix_world.inverted()
                    local_orig = inv @ origin
                    local_dir = inv.to_3x3() @ direction
                    hit, loc, _normal, _idx = obj.ray_cast(local_orig, local_dir)
                except (ReferenceError, RuntimeError, ValueError):
                    continue
                if hit:
                    world_loc = obj.matrix_world @ loc
                    dist = (world_loc - origin).dot(direction)
                    if dist >= 0.0 and (closest is None or dist < closest[0]):
                        closest = (dist, world_loc)

            if closest is not None:
                return closest[1]

            if abs(direction.z) > 1e-8:
                t = (fallback_z - origin.z) / direction.z
                if t >= 0.0:
                    return origin + direction * t
            return None

        def _refresh_erase_targets(self, env, plan) -> None:
            """Index all deletable roads, bridges, and Connection Hubs for instant red-outline hover."""
            from building_creator.core.frames import point

            self._erase_targets = {}
            self._erase_comp_map = {}
            if env is None or env.read_only:
                return
            frames = env.data.get('frames', {})

            for rid, r in env.data.get('roads', {}).items():
                if any(r.get(k) for k in ('locked', 'detached', 'user_modified', 'overrides')):
                    continue
                fr = frames.get(r.get('frame_id'), {'origin': [0.0, 0.0, 0.0], 'yaw': 0.0})
                wpts = [tuple(float(v) for v in point(fr, p)) for p in r.get('points', ())]
                if len(wpts) < 2:
                    continue
                self._erase_targets[('ROAD', rid)] = {
                    'kind': 'ROAD',
                    'id': rid,
                    'label': f'도로 ({rid[-6:]})',
                    'points': wpts,
                    'width': float(r.get('width', 4.0)),
                    'sidewalk': float(r.get('sidewalk', 0.0)),
                }

            for bid, br in env.data.get('bridges', {}).items():
                if any(br.get(k) for k in ('locked', 'detached', 'user_modified', 'overrides')):
                    continue
                fr = frames.get(br.get('frame_id'), {'origin': [0.0, 0.0, 0.0], 'yaw': 0.0})
                wpts = [tuple(float(v) for v in point(fr, p)) for p in br.get('points', ())]
                if len(wpts) != 2:
                    continue
                b_lbl = '도로교' if br.get('kind') == 'ROAD' else '보행교'
                self._erase_targets[('BRIDGE', bid)] = {
                    'kind': 'BRIDGE',
                    'id': bid,
                    'label': f'{b_lbl} ({bid[-6:]})',
                    'points': wpts,
                    'width': float(br.get('width', 2.4)),
                    'sidewalk': float(br.get('sidewalk', 0.0)),
                }

            for hid, hub in env.data.get('connection_hubs', {}).items():
                if any(hub.get(k) for k in ('locked', 'detached', 'user_modified', 'overrides')):
                    continue
                fr = frames.get(hub.get('frame_id'), {'origin': [0.0, 0.0, 0.0], 'yaw': 0.0})
                cw = tuple(float(v) for v in point(fr, hub['center']))
                self._erase_targets[('HUB', hid)] = {
                    'kind': 'HUB',
                    'id': hid,
                    'label': f'연결점 모듈 ({hid[-6:]})',
                    'center': cw,
                    'radius': float(hub.get('radius', 2.4)),
                }

            if plan is not None:
                for entry in plan.components:
                    sem = entry.component.get('semantic', '')
                    if sem.startswith('road:'):
                        key = ('ROAD', sem.split(':', 1)[1])
                    elif sem.startswith('bridge:'):
                        parts = sem.split(':')
                        key = ('BRIDGE', parts[1]) if len(parts) >= 2 else None
                    elif sem.startswith('hub:'):
                        key = ('HUB', sem.split(':', 1)[1])
                    else:
                        key = None
                    if key in self._erase_targets:
                        self._erase_comp_map[entry.component_id] = key

        def _pick_erase_target(self, context, event):
            """Pick the exact road, bridge, or Connection Hub under the mouse cursor."""
            if not self._erase_targets:
                return None
            origin, direction = self._ray(event)
            depsgraph = context.evaluated_depsgraph_get()
            hit, loc, _normal, _idx, obj, _mat = self._scene.ray_cast(depsgraph, origin, direction)
            if hit and obj is not None:
                cid = obj.get('bc_environment_component')
                if cid in self._erase_comp_map:
                    return self._erase_targets.get(self._erase_comp_map[cid])

            # Fallback: nearest 2D proximity to hit point so thin rails/curbs are effortless to click
            probe = loc if hit else self._hover
            if probe is None:
                return None
            px, py = float(probe.x), float(probe.y)
            best = None
            for info in self._erase_targets.values():
                if info['kind'] == 'HUB':
                    c = info['center']
                    d = math.hypot(px - c[0], py - c[1])
                    if d <= max(2.2, info['radius'] + 0.8) and (best is None or d < best[0]):
                        best = (d, info)
                else:
                    pts = info['points']
                    half = max(1.2, info['width'] * 0.5 + info['sidewalk'] + 0.6)
                    for a, b in zip(pts, pts[1:]):
                        dx, dy = b[0] - a[0], b[1] - a[1]
                        l2 = dx * dx + dy * dy
                        t = max(0.0, min(1.0, ((px - a[0]) * dx + (py - a[1]) * dy) / max(1e-12, l2)))
                        d = math.hypot(px - (a[0] + t * dx), py - (a[1] + t * dy))
                        if d <= half and (best is None or d < best[0]):
                            best = (d, info)
            return best[1] if best is not None else None

        def _pick_pole(self, context, event, exclude_id: str = '') -> str:
            if not self._poles:
                return ''
            origin, direction = self._ray(event)
            depsgraph = context.evaluated_depsgraph_get()
            hit, loc, _normal, _idx, obj, _mat = self._scene.ray_cast(depsgraph, origin, direction)
            if hit and obj is not None:
                cid = obj.get('bc_environment_component') or (
                    obj.parent.get('bc_environment_component') if obj.parent else None
                )
                if cid in self._component_to_pole:
                    fid = self._component_to_pole[cid]
                    if fid in self._poles:
                        return fid

            ground_pt = loc.copy() if hit else None
            if ground_pt is None and abs(direction.z) > 1e-8:
                t = (self._fallback_z - origin.z) / direction.z
                if t >= 0.0:
                    ground_pt = origin + direction * t

            scored = []
            for fid, info in self._poles.items():
                ray_d = _ray_segment_distance(origin, direction, info['base'], info['top'])
                ground_d = (
                    math.hypot(ground_pt.x - info['base'].x, ground_pt.y - info['base'].y)
                    if ground_pt is not None
                    else ray_d
                )
                score = min(ray_d, ground_d)
                scored.append((score, fid))
            scored.sort()

            if not scored:
                return ''
            if exclude_id and scored[0][1] == exclude_id:
                if scored[0][0] < 0.9:
                    return exclude_id
                for _score, fid in scored[1:]:
                    if fid != exclude_id:
                        return fid
            return scored[0][1]

        def _pick_road_point(self, event) -> tuple[str, int]:
            if not self._control_points:
                return ('', -1)
            origin, direction = self._ray(event)
            best_key = None
            best_result = ('', -1)
            for idx, (pid, wp) in enumerate(self._control_points):
                perp = (wp - origin).cross(direction).length
                depth = (wp - origin).dot(direction)
                key = (perp, depth, idx)
                if best_key is None or key < best_key:
                    best_key = key
                    best_result = (pid, idx)
            return best_result

        def _update_prompt(self) -> None:
            snap_lbl = str(self._hover_snap.get('label', '')) if hasattr(self, '_hover_snap') else ''
            snap_tag = f'  ★ [{snap_lbl}]' if snap_lbl else ''
            if self.mode == 'ROAD_DRAW':
                if self._pt_a is None:
                    text = f'도로 그리기 · [1/2] 좌클릭: 도로 시작점 지정{snap_tag}  |  우클릭·Esc: 취소'
                else:
                    dist = (
                        math.hypot(self._hover.x - self._pt_a.x, self._hover.y - self._pt_a.y)
                        if self._hover is not None
                        else 0.0
                    )
                    text = (
                        f'도로 그리기 · [2/2] 좌클릭: 도로 끝점 지정 (현재 {dist:.1f}m, 최소 2.0m){snap_tag}  |  우클릭·Esc: 취소'
                    )
            elif self.mode == 'BRIDGE_DRAW':
                if self._pt_a is None:
                    text = f'다리(교량) 놓기 · [1/2] 좌클릭: 골짜기·하천 한쪽 시작 지점 클릭{snap_tag}  |  우클릭·Esc: 취소'
                else:
                    dist = (
                        math.hypot(self._hover.x - self._pt_a.x, self._hover.y - self._pt_a.y)
                        if self._hover is not None
                        else 0.0
                    )
                    text = (
                        f'다리(교량) 놓기 · [2/2] 좌클릭: 반대편 지점 클릭 (현재 {dist:.1f}m, 최소 4.5m){snap_tag}  |  우클릭·Esc: 취소'
                    )
            elif self.mode == 'INFRA_ERASE':
                if self._hovered_erase is not None:
                    text = f'도로·다리 지우개 · 좌클릭: [{self._hovered_erase["label"]}] 즉시 삭제  |  우클릭·Esc: 종료'
                else:
                    text = '도로·다리 지우개 · 지울 도로·다리·연결점 모듈에 마우스를 올리고 좌클릭  |  우클릭·Esc: 종료'
            elif self.mode == 'ROAD_EXTEND':
                text = '도로 이어 그리기 · 좌클릭: 연장할 다음 지점 지정  |  우클릭·Esc: 취소'
            elif self.mode == 'ROAD_MOVE_POINT':
                if not self._picked_point_id:
                    text = '도로 점 이동 · [1/2] 좌클릭: 이동할 도로 제어점 선택  |  우클릭·Esc: 취소'
                else:
                    text = '도로 점 이동 · [2/2] 좌클릭: 새 지면 위치 지정  |  우클릭·Esc: 취소'
            elif self.mode == 'PARCEL_SPLIT':
                if self._pt_a_xy is None:
                    text = '필지 가위 분할 · [1/2] 좌클릭: 자르기 시작 경계선 지정  |  우클릭·Esc: 취소'
                else:
                    text = '필지 가위 분할 · [2/2] 좌클릭: 반대쪽 경계선 지정해 분할 미리보기  |  우클릭·Esc: 취소'
            elif self.mode == 'POLE_CONNECT':
                if not self._pole_a:
                    text = '전신주 전선 연결 · [1/2] 좌클릭: 시작 전신주 선택  |  우클릭·Esc: 취소'
                else:
                    text = '전신주 전선 연결 · [2/2] 좌클릭: 연결할 대상 전신주 선택  |  우클릭·Esc: 취소'
            else:
                text = '생활시설 클릭 배치 · 좌클릭: 지면 배치 위치 지정  |  R/Q/E: 회전  |  우클릭·Esc: 취소'

            self.hud_prompt = '클릭 조작 중 · ' + text
            try:
                self._area.header_text_set(text)
            except ReferenceError:
                pass

        def _update_hover(self, context, event) -> None:
            fb_z = self._pt_a.z if self._pt_a is not None else self._fallback_z
            self._hover = self._raycast_ground(context, event, fallback_z=fb_z)
            if self.mode in ('ROAD_DRAW', 'BRIDGE_DRAW'):
                s = self._scene.bc_environment
                if self.mode == 'ROAD_DRAW':
                    w, sw = float(getattr(s, 'road_edit_width', 4.0)), float(getattr(s, 'road_edit_sidewalk', 0.0))
                else:
                    from building_creator.operators.connection_hubs import next_bridge_request
                    _kind, w, sw = next_bridge_request(s)
                self._hover_snap = preview_hover_snap(
                    self._snap_cache,
                    self.mode,
                    (float(self._pt_a.x), float(self._pt_a.y), float(self._pt_a.z)) if self._pt_a is not None else None,
                    (float(self._hover.x), float(self._hover.y), float(self._hover.z)) if self._hover is not None else None,
                    w,
                    sw,
                )
            elif self.mode == 'INFRA_ERASE':
                self._hovered_erase = self._pick_erase_target(context, event)
            elif self.mode == 'ROAD_MOVE_POINT' and not self._picked_point_id:
                pid, _idx = self._pick_road_point(event)
                self._hovered_point_id = pid
            elif self.mode == 'POLE_CONNECT':
                self._hovered_pole = self._pick_pole(context, event, exclude_id=self._pole_a)
            self._update_prompt()

        def modal(self, context, event):
            if not self._alive:
                return {'CANCELLED'}
            if context.scene != self._scene:
                self._finish(context)
                return {'CANCELLED'}

            if event.type in ('ESC', 'RIGHTMOUSE') and event.value == 'PRESS':
                self._finish(context)
                return {'CANCELLED'}

            from building_creator.ui.preset_browser import captures_event

            if event.type != 'TIMER' and captures_event(context, event, area=self._area):
                return {'PASS_THROUGH'}

            if event.ctrl and event.type in ('Z', 'Y') and event.value == 'PRESS':
                self._finish(context)
                return {'PASS_THROUGH'}

            inside = (
                self._region.x <= event.mouse_x < self._region.x + self._region.width
                and self._region.y <= event.mouse_y < self._region.y + self._region.height
            )
            if any(
                r.type in ('UI', 'TOOLS', 'HEADER', 'TOOL_HEADER', 'ASSET_SHELF', 'HUD')
                and r.width > 1
                and r.height > 1
                and r.x <= event.mouse_x < r.x + r.width
                and r.y <= event.mouse_y < r.y + r.height
                for r in self._area.regions
            ):
                inside = False
            if not inside:
                return {'PASS_THROUGH'}

            if (
                event.type
                in (
                    'MIDDLEMOUSE',
                    'WHEELUPMOUSE',
                    'WHEELDOWNMOUSE',
                    'NDOF_MOTION',
                    'TRACKPADPAN',
                    'TRACKPADZOOM',
                )
                or event.alt
            ):
                return {'PASS_THROUGH'}

            if self.mode == 'FACILITY_PLACE' and event.type in ('R', 'Q', 'E') and event.value == 'PRESS':
                step = math.radians(90.0 if event.shift else 15.0) * (-1.0 if event.type == 'Q' else 1.0)
                self._scene.bc_environment.facility_yaw += step
                self._area.tag_redraw()
                return {'RUNNING_MODAL'}

            if event.type in ('MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'):
                self._update_hover(context, event)
                self._area.tag_redraw()
                return {'PASS_THROUGH'}

            if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
                self._update_hover(context, event)
                return self._on_click(context, event)

            return {'PASS_THROUGH'}

        def _invoke_preview(self, context, op_callable) -> set[str]:
            domain = _MODE_OWNER.get(self.mode, '')
            live = bool(getattr(self._scene.bc_settings, 'live_update', True))
            self._finish(context)
            try:
                if live and domain:
                    bpy.ops.building_creator.live_commit(domain=domain)
                else:
                    op_callable()
            except Exception as exc:
                self.report({'WARNING'}, str(exc))
                return {'CANCELLED'}
            return {'FINISHED'}

        def _on_click(self, context, event) -> set[str]:
            from building_creator.blender.adapters.environment import load_environment

            s = self._scene.bc_environment
            env = load_environment(self._scene)
            if env is None or env.read_only:
                self._finish(context)
                return {'CANCELLED'}

            if self.mode in ('ROAD_DRAW', 'BRIDGE_DRAW'):
                hit = self._hover
                if hit is None:
                    return {'RUNNING_MODAL'}
                if self._pt_a is None:
                    self._pt_a = hit.copy()
                    self._fallback_z = float(hit.z)
                    self._update_prompt()
                    self._area.tag_redraw()
                    return {'RUNNING_MODAL'}
                pa = (float(self._pt_a.x), float(self._pt_a.y), float(self._pt_a.z))
                pb = (float(hit.x), float(hit.y), float(hit.z))
                dist = math.hypot(pb[0] - pa[0], pb[1] - pa[1])
                preferred = (
                    (s.road_region_id or s.region_selection_id)
                    if self.mode == 'ROAD_DRAW'
                    else (s.region_selection_id or s.road_region_id)
                )
                rid = _infer_region_id(env, (pa[0], pa[1]), preferred_id=preferred)
                if not rid:
                    self.report({'WARNING'}, '배치할 소유 구역을 찾을 수 없습니다.')
                    self._finish(context)
                    return {'CANCELLED'}

                # Check if either click landed on an already-connected spot -> ask Replace vs Hub Branch!
                from building_creator.core.connection_hubs import detect_occupied_connections
                min_dist = 2.0 if self.mode == 'ROAD_DRAW' else 4.5
                is_short_snap = dist >= 0.2 and self._hover_snap.get('kind') == 'BRIDGE_EXTEND_TO_ROAD'
                if dist < min_dist and not is_short_snap:
                    msg = (
                        '도로 끝점은 시작점에서 최소 2m 이상 떨어져야 합니다.'
                        if self.mode == 'ROAD_DRAW'
                        else '다리 끝점은 시작점에서 최소 4.5m 이상 떨어져야 합니다.'
                    )
                    self.report({'WARNING'}, msg)
                    return {'RUNNING_MODAL'}

                occupied = detect_occupied_connections(env.data, rid, pa, mode=self.mode)
                if not occupied:
                    occupied = detect_occupied_connections(env.data, rid, pb, mode=self.mode)
                if occupied and not is_short_snap:
                    top = occupied[0]
                    mode_now = self.mode
                    self._finish(context)
                    bpy.ops.building_creator.confirm_connection_action(
                        'INVOKE_DEFAULT',
                        draw_mode=mode_now,
                        region_id=rid,
                        pt_a=pa,
                        pt_b=pb,
                        occupied_label=top['label_ko'],
                        replace_kind=top['replace_kind'],
                        replace_id=top['replace_id'],
                        hub_id=top.get('hub_id', ''),
                        hub_center=tuple(top['center_world']),
                    )
                    return {'FINISHED'}

                from building_creator.operators.connection_hubs import execute_road_or_bridge_placement
                mode_now = self.mode
                self._finish(context)
                try:
                    return execute_road_or_bridge_placement(context, mode_now, rid, pa, pb)
                except ValueError as exc:
                    self.report({'WARNING'}, str(exc))
                    return {'CANCELLED'}
                except Exception as exc:
                    self.report({'WARNING'}, str(exc))
                    return {'CANCELLED'}

            if self.mode == 'INFRA_ERASE':
                target = self._hovered_erase
                if target is None:
                    return {'RUNNING_MODAL'}
                try:
                    res = bpy.ops.building_creator.delete_infra_entity(
                        target_kind=target['kind'],
                        target_id=target['id'],
                    )
                except Exception as exc:
                    self.report({'WARNING'}, str(exc))
                    return {'RUNNING_MODAL'}
                if res == {'FINISHED'}:
                    from building_creator.blender.adapters.environment import load_environment_plan
                    env_now = load_environment(self._scene)
                    plan_now = load_environment_plan(self._scene)
                    self._refresh_erase_targets(env_now, plan_now)
                    self._hovered_erase = self._pick_erase_target(context, event)
                    self._update_prompt()
                    self._area.tag_redraw()
                    if not self._erase_targets:
                        self._finish(context)
                        return {'FINISHED'}
                return {'RUNNING_MODAL'}

            if self.mode == 'ROAD_EXTEND':
                hit = self._hover
                if hit is None or self._pt_a is None:
                    return {'RUNNING_MODAL'}
                if math.hypot(hit.x - self._pt_a.x, hit.y - self._pt_a.y) < 0.25:
                    self.report({'WARNING'}, '도로 끝점에서 조금 더 떨어진 지점을 클릭하세요.')
                    return {'RUNNING_MODAL'}
                s.road_selection_id = self._road_id
                s.road_action = 'ADD'
                s.road_insertion = 'END'
                s.road_region_id = self._road_region_id
                s.road_position = (float(hit.x), float(hit.y), float(hit.z))
                return self._invoke_preview(
                    context, lambda: bpy.ops.building_creator.road_edit(action='PREVIEW')
                )

            if self.mode == 'ROAD_MOVE_POINT':
                if not self._picked_point_id:
                    pid, idx = self._pick_road_point(event)
                    if not pid or idx < 0:
                        return {'RUNNING_MODAL'}
                    self._picked_point_id = pid
                    self._picked_index = idx
                    self._pt_a = self._control_points[idx][1].copy()
                    self._fallback_z = float(self._pt_a.z)
                    s.road_selection_id = self._road_id
                    s.road_point_id = pid
                    self._update_prompt()
                    self._area.tag_redraw()
                    return {'RUNNING_MODAL'}
                hit = self._hover
                if hit is None:
                    return {'RUNNING_MODAL'}
                s.road_selection_id = self._road_id
                s.road_point_id = self._picked_point_id
                s.road_action = 'MOVE'
                s.road_region_id = self._road_region_id
                s.road_position = (float(hit.x), float(hit.y), float(hit.z))
                return self._invoke_preview(
                    context, lambda: bpy.ops.building_creator.road_edit(action='PREVIEW')
                )

            if self.mode == 'PARCEL_SPLIT':
                hit = self._hover
                if hit is None:
                    return {'RUNNING_MODAL'}
                xy = (float(hit.x), float(hit.y))
                if self._pt_a_xy is None:
                    self._pt_a_xy = xy
                    self._update_prompt()
                    self._area.tag_redraw()
                    return {'RUNNING_MODAL'}
                edge_a, t_a, edge_b, t_b = project_cut_onto_polygon(
                    self._world_poly, self._pt_a_xy, xy
                )
                s.parcel_selection_id = self._parcel_id
                s.parcel_operation = 'SPLIT'
                s.parcel_cut_edge_a = edge_a
                s.parcel_cut_t_a = t_a
                s.parcel_cut_edge_b = edge_b
                s.parcel_cut_t_b = t_b
                return self._invoke_preview(
                    context, lambda: bpy.ops.building_creator.parcel_boundary(action='PREVIEW')
                )

            if self.mode == 'POLE_CONNECT':
                picked = self._pick_pole(context, event, exclude_id=self._pole_a)
                if not picked:
                    return {'RUNNING_MODAL'}
                if not self._pole_a:
                    self._pole_a = picked
                    s.facility_selection_id = picked
                    self._hovered_pole = self._pick_pole(context, event, exclude_id=self._pole_a)
                    self._update_prompt()
                    self._area.tag_redraw()
                    return {'RUNNING_MODAL'}
                if picked == self._pole_a:
                    self.report({'WARNING'}, '시작 전신주와 다른 대상 전신주를 클릭하세요.')
                    return {'RUNNING_MODAL'}
                owner_a = self._poles[self._pole_a]['owner_id']
                owner_b = self._poles[picked]['owner_id']
                s.utility_action = 'CREATE'
                s.utility_source_id = self._pole_a
                s.utility_target_id = picked
                s.utility_cross_village = bool(owner_a != owner_b)
                return self._invoke_preview(
                    context,
                    lambda: bpy.ops.building_creator.utility_connection_edit(action='PREVIEW'),
                )

            if self.mode == 'FACILITY_PLACE':
                hit = self._hover
                if hit is None:
                    return {'RUNNING_MODAL'}
                rid = _infer_region_id(
                    env,
                    (hit.x, hit.y),
                    preferred_id=s.facility_region_id or s.region_selection_id,
                )
                if not rid:
                    self.report({'WARNING'}, '생활시설을 배치할 구역을 찾을 수 없습니다.')
                    self._finish(context)
                    return {'CANCELLED'}
                s.facility_action = 'CREATE'
                s.facility_region_id = rid
                s.facility_mount_mode = 'GROUND'
                s.facility_position = (float(hit.x), float(hit.y))
                return self._invoke_preview(
                    context, lambda: bpy.ops.building_creator.facility_edit(action='PREVIEW')
                )

            self._finish(context)
            return {'CANCELLED'}

        @staticmethod
        def _append_crosshair(lines: list, center: Sequence[float], radius: float = 0.65, z_lift: float = 0.14) -> None:
            cx, cy, cz = float(center[0]), float(center[1]), float(center[2]) + z_lift
            lines.extend(
                (
                    (cx - radius, cy, cz),
                    (cx + radius, cy, cz),
                    (cx, cy - radius, cz),
                    (cx, cy + radius, cz),
                )
            )
            steps = 20
            ring_r = radius * 0.72
            for i in range(steps):
                a0 = i * math.tau / steps
                a1 = (i + 1) * math.tau / steps
                lines.extend(
                    (
                        (cx + math.cos(a0) * ring_r, cy + math.sin(a0) * ring_r, cz),
                        (cx + math.cos(a1) * ring_r, cy + math.sin(a1) * ring_r, cz),
                    )
                )

        @staticmethod
        def _append_road_strip(
            lines: list,
            pt_a: Sequence[float],
            pt_b: Sequence[float],
            road_width: float,
            sidewalk_width: float,
            z_lift: float = 0.16,
        ) -> None:
            ax, ay, az = float(pt_a[0]), float(pt_a[1]), float(pt_a[2]) + z_lift
            bx, by, bz = float(pt_b[0]), float(pt_b[1]), float(pt_b[2]) + z_lift
            lines.extend(((ax, ay, az), (bx, by, bz)))
            length = math.hypot(bx - ax, by - ay)
            if length <= 1e-4:
                return
            nx = -(by - ay) / length
            ny = (bx - ax) / length
            half = max(0.05, road_width * 0.5)
            for offset in (half, -half):
                lines.extend(
                    (
                        (ax + nx * offset, ay + ny * offset, az),
                        (bx + nx * offset, by + ny * offset, bz),
                    )
                )
            lines.extend(
                (
                    (ax - nx * half, ay - ny * half, az),
                    (ax + nx * half, ay + ny * half, az),
                    (bx - nx * half, by - ny * half, bz),
                    (bx + nx * half, by + ny * half, bz),
                )
            )
            if sidewalk_width > 1e-3:
                outer = half + sidewalk_width
                for offset in (outer, -outer):
                    lines.extend(
                        (
                            (ax + nx * offset, ay + ny * offset, az),
                            (bx + nx * offset, by + ny * offset, bz),
                        )
                    )

        def _draw(self) -> None:
            if not self._alive or bpy.context.area != self._area:
                return
            import gpu
            from gpu_extras.batch import batch_for_shader

            cyan_lines: list = []
            amber_lines: list = []
            warn_lines: list = []

            if self.mode == 'ROAD_DRAW':
                snap_pt = self._hover_snap.get('point') if hasattr(self, '_hover_snap') else None
                snap_kind = self._hover_snap.get('kind', '') if hasattr(self, '_hover_snap') else ''
                if snap_pt is not None:
                    snap_target = warn_lines if snap_kind == 'OCCUPIED' else amber_lines
                    self._append_crosshair(snap_target, snap_pt, radius=1.15, z_lift=0.24)
                    if snap_kind in ('OCCUPIED', 'HUB_PORT'):
                        self._append_crosshair(snap_target, snap_pt, radius=1.85, z_lift=0.24)
                if self._pt_a is None:
                    if self._hover is not None:
                        h_target = warn_lines if snap_kind == 'OCCUPIED' else (amber_lines if snap_pt is not None else cyan_lines)
                        self._append_crosshair(h_target, self._hover, radius=0.8)
                else:
                    self._append_crosshair(amber_lines, self._pt_a, radius=0.55)
                    if self._hover is not None:
                        dist = math.hypot(self._hover.x - self._pt_a.x, self._hover.y - self._pt_a.y)
                        is_short_ext = snap_kind == 'BRIDGE_EXTEND_TO_ROAD' and dist >= 0.2
                        target = (
                            warn_lines
                            if snap_kind == 'OCCUPIED'
                            else (amber_lines if (snap_pt is not None or is_short_ext) else cyan_lines)
                        ) if (dist >= 2.0 or is_short_ext) else warn_lines
                        self._append_road_strip(
                            target,
                            self._pt_a,
                            self._hover,
                            float(getattr(self._scene.bc_environment, 'road_edit_width', self._road_width)),
                            float(getattr(self._scene.bc_environment, 'road_edit_sidewalk', self._road_sidewalk)),
                        )
                        self._append_crosshair(target, self._hover, radius=0.65)

            elif self.mode == 'BRIDGE_DRAW':
                snap_pt = self._hover_snap.get('point') if hasattr(self, '_hover_snap') else None
                snap_kind = self._hover_snap.get('kind', '') if hasattr(self, '_hover_snap') else ''
                if snap_pt is not None:
                    snap_target = warn_lines if snap_kind == 'OCCUPIED' else amber_lines
                    self._append_crosshair(snap_target, snap_pt, radius=1.15, z_lift=0.24)
                    if snap_kind in ('OCCUPIED', 'HUB_PORT'):
                        self._append_crosshair(snap_target, snap_pt, radius=1.85, z_lift=0.24)
                if self._pt_a is None:
                    if self._hover is not None:
                        h_target = warn_lines if snap_kind == 'OCCUPIED' else (amber_lines if snap_pt is not None else cyan_lines)
                        self._append_crosshair(h_target, self._hover, radius=0.85)
                else:
                    self._append_crosshair(amber_lines, self._pt_a, radius=0.6)
                    if self._hover is not None:
                        dist = math.hypot(self._hover.x - self._pt_a.x, self._hover.y - self._pt_a.y)
                        is_short_ext = snap_kind == 'BRIDGE_EXTEND_TO_ROAD' and dist >= 0.2
                        target = (
                            warn_lines
                            if snap_kind == 'OCCUPIED'
                            else amber_lines
                        ) if (dist >= 4.5 or is_short_ext) else warn_lines
                        from building_creator.operators.connection_hubs import next_bridge_request
                        _kind, bw, bsw = next_bridge_request(self._scene.bc_environment)
                        bw += 2.0 * bsw
                        ramp_r = min(0.25, max(0.12, 2.0 / max(dist, 0.1)))
                        deck_z = max(float(self._pt_a.z), float(self._hover.z)) + min(1.8, max(0.6, dist * 0.03))
                        p0 = (float(self._pt_a.x), float(self._pt_a.y), float(self._pt_a.z))
                        p3 = (float(self._hover.x), float(self._hover.y), float(self._hover.z))
                        p1 = (p0[0] + (p3[0] - p0[0]) * ramp_r, p0[1] + (p3[1] - p0[1]) * ramp_r, deck_z)
                        p2 = (p0[0] + (p3[0] - p0[0]) * (1.0 - ramp_r), p0[1] + (p3[1] - p0[1]) * (1.0 - ramp_r), deck_z)
                        for sa, sb in ((p0, p1), (p1, p2), (p2, p3)):
                            self._append_road_strip(target, sa, sb, bw, 0.0, z_lift=0.14)
                        mid = ((p1[0] + p2[0]) * 0.5, (p1[1] + p2[1]) * 0.5, deck_z + 0.14)
                        ground_mid_z = min(p0[2], p3[2])
                        cyan_lines.extend(
                            (
                                (p1[0], p1[1], p1[2] + 0.14),
                                (p1[0], p1[1], ground_mid_z),
                                mid,
                                (mid[0], mid[1], ground_mid_z),
                                (p2[0], p2[1], p2[2] + 0.14),
                                (p2[0], p2[1], ground_mid_z),
                            )
                        )
                        self._append_crosshair(target, self._hover, radius=0.7)

            elif self.mode == 'INFRA_ERASE':
                target = self._hovered_erase
                if target is not None:
                    if target['kind'] == 'HUB':
                        c = target['center']
                        r = float(target.get('radius', 2.4))
                        self._append_crosshair(warn_lines, c, radius=r * 1.15, z_lift=0.25)
                        self._append_crosshair(warn_lines, c, radius=r * 0.72, z_lift=0.25)
                    else:
                        pts = target['points']
                        w = float(target.get('width', 2.4))
                        sw = float(target.get('sidewalk', 0.0))
                        for sa, sb in zip(pts, pts[1:]):
                            self._append_road_strip(warn_lines, sa, sb, w, sw, z_lift=0.26)
                        self._append_crosshair(warn_lines, pts[0], radius=0.85, z_lift=0.28)
                        self._append_crosshair(warn_lines, pts[-1], radius=0.85, z_lift=0.28)
                elif self._hover is not None:
                    self._append_crosshair(cyan_lines, self._hover, radius=0.65, z_lift=0.16)

            elif self.mode == 'ROAD_EXTEND':
                for a, b in zip(self._road_world_pts, self._road_world_pts[1:]):
                    cyan_lines.extend(
                        ((a.x, a.y, a.z + 0.14), (b.x, b.y, b.z + 0.14))
                    )
                if self._pt_a is not None:
                    self._append_crosshair(amber_lines, self._pt_a, radius=0.55)
                    if self._hover is not None:
                        self._append_road_strip(
                            amber_lines,
                            self._pt_a,
                            self._hover,
                            self._road_width,
                            self._road_sidewalk,
                        )
                        self._append_crosshair(cyan_lines, self._hover, radius=0.65)

            elif self.mode == 'ROAD_MOVE_POINT':
                for a, b in zip(self._road_world_pts, self._road_world_pts[1:]):
                    cyan_lines.extend(
                        ((a.x, a.y, a.z + 0.14), (b.x, b.y, b.z + 0.14))
                    )
                for pid, wp in self._control_points:
                    is_focus = pid in (self._picked_point_id, self._hovered_point_id)
                    self._append_crosshair(
                        amber_lines if is_focus else cyan_lines,
                        wp,
                        radius=0.72 if is_focus else 0.42,
                        z_lift=0.22,
                    )
                if self._picked_point_id and self._hover is not None and 0 <= self._picked_index < len(self._road_world_pts):
                    hx, hy, hz = float(self._hover.x), float(self._hover.y), float(self._hover.z) + 0.2
                    if self._picked_index > 0:
                        prev_pt = self._road_world_pts[self._picked_index - 1]
                        amber_lines.extend(((prev_pt.x, prev_pt.y, prev_pt.z + 0.2), (hx, hy, hz)))
                    if self._picked_index + 1 < len(self._road_world_pts):
                        next_pt = self._road_world_pts[self._picked_index + 1]
                        amber_lines.extend(((hx, hy, hz), (next_pt.x, next_pt.y, next_pt.z + 0.2)))
                    self._append_crosshair(amber_lines, self._hover, radius=0.72, z_lift=0.2)

            elif self.mode == 'PARCEL_SPLIT' and len(self._parcel_ring_3d) >= 3:
                ring = self._parcel_ring_3d
                for a, b in zip(ring, ring[1:] + ring[:1]):
                    cyan_lines.extend((a, b))
                verts_2d = [(v[0], v[1]) for v in ring]
                if self._pt_a_xy is None:
                    if self._hover is not None:
                        ranked = _project_point_to_edges(verts_2d, (self._hover.x, self._hover.y))
                        snap_pt = _edge_point_3d(ring, ranked[0][2], ranked[0][3])
                        self._append_crosshair(amber_lines, snap_pt, radius=0.5, z_lift=0.06)
                else:
                    if self._hover is not None:
                        ea, ta, eb, tb = project_cut_onto_polygon(
                            self._world_poly, self._pt_a_xy, (self._hover.x, self._hover.y)
                        )
                        pa = _edge_point_3d(ring, ea, ta)
                        pb = _edge_point_3d(ring, eb, tb)
                        amber_lines.extend(
                            (
                                (pa[0], pa[1], pa[2] + 0.08),
                                (pb[0], pb[1], pb[2] + 0.08),
                            )
                        )
                        self._append_crosshair(amber_lines, pa, radius=0.45, z_lift=0.08)
                        self._append_crosshair(amber_lines, pb, radius=0.45, z_lift=0.08)
                    else:
                        ranked_a = _project_point_to_edges(verts_2d, self._pt_a_xy)
                        pa = _edge_point_3d(ring, ranked_a[0][2], ranked_a[0][3])
                        self._append_crosshair(amber_lines, pa, radius=0.45, z_lift=0.08)

            elif self.mode == 'POLE_CONNECT':
                for fid, info in self._poles.items():
                    base = info['base']
                    top = info['top']
                    target = amber_lines if fid in (self._pole_a, self._hovered_pole) else cyan_lines
                    target.extend(((base.x, base.y, base.z + 0.08), (top.x, top.y, top.z)))
                    self._append_crosshair(
                        target,
                        base,
                        radius=0.75 if fid in (self._pole_a, self._hovered_pole) else 0.42,
                        z_lift=0.1,
                    )
                if self._pole_a and self._pole_a in self._poles:
                    start_top = self._poles[self._pole_a]['top']
                    end_top = None
                    if self._hovered_pole and self._hovered_pole != self._pole_a and self._hovered_pole in self._poles:
                        end_top = self._poles[self._hovered_pole]['top']
                    elif self._hover is not None:
                        end_top = Vector((self._hover.x, self._hover.y, self._hover.z + 6.8))
                    if end_top is not None:
                        sag = float(getattr(self._scene.bc_environment, 'utility_sag', 0.6))
                        steps = 28
                        prev = (start_top.x, start_top.y, start_top.z)
                        for idx in range(1, steps + 1):
                            t = idx / steps
                            cur = (
                                start_top.x + (end_top.x - start_top.x) * t,
                                start_top.y + (end_top.y - start_top.y) * t,
                                start_top.z + (end_top.z - start_top.z) * t - 4.0 * sag * t * (1.0 - t),
                            )
                            amber_lines.extend((prev, cur))
                            prev = cur

            elif self.mode == 'FACILITY_PLACE' and self._hover is not None:
                self._append_crosshair(cyan_lines, self._hover, radius=0.72, z_lift=0.12)
                yaw = float(getattr(self._scene.bc_environment, 'facility_yaw', 0.0))
                fx = math.sin(yaw)
                fy = -math.cos(yaw)
                sx = math.cos(yaw)
                sy = math.sin(yaw)
                cx, cy, cz = float(self._hover.x), float(self._hover.y), float(self._hover.z) + 0.16
                tip = (cx + fx * 1.15, cy + fy * 1.15, cz)
                amber_lines.extend(
                    (
                        (cx, cy, cz),
                        tip,
                        tip,
                        (tip[0] - fx * 0.32 + sx * 0.22, tip[1] - fy * 0.32 + sy * 0.22, cz),
                        tip,
                        (tip[0] - fx * 0.32 - sx * 0.22, tip[1] - fy * 0.32 - sy * 0.22, cz),
                    )
                )

            if not cyan_lines and not amber_lines and not warn_lines:
                return

            old_blend = gpu.state.blend_get()
            old_depth = gpu.state.depth_test_get()
            old_width = gpu.state.line_width_get()
            shader = gpu.shader.from_builtin('UNIFORM_COLOR')
            try:
                gpu.state.blend_set('ALPHA')
                gpu.state.depth_test_set('NONE')
                gpu.state.line_width_set(2.0)
                shader.bind()
                if cyan_lines:
                    shader.uniform_float('color', (0.15, 0.88, 1.0, 0.94))
                    batch_for_shader(shader, 'LINES', {'pos': cyan_lines}).draw(shader)
                if amber_lines:
                    gpu.state.line_width_set(2.5)
                    shader.uniform_float('color', (1.0, 0.82, 0.16, 0.98))
                    batch_for_shader(shader, 'LINES', {'pos': amber_lines}).draw(shader)
                if warn_lines:
                    gpu.state.line_width_set(2.2)
                    shader.uniform_float('color', (1.0, 0.36, 0.2, 0.96))
                    batch_for_shader(shader, 'LINES', {'pos': warn_lines}).draw(shader)
            finally:
                gpu.state.line_width_set(old_width)
                gpu.state.depth_test_set(old_depth)
                gpu.state.blend_set(old_blend)

        def _finish(self, context) -> None:
            if not self._alive:
                return
            self._alive = False
            _active.discard(self)
            if self._handler is not None:
                try:
                    bpy.types.SpaceView3D.draw_handler_remove(self._handler, 'WINDOW')
                except Exception:
                    pass
                self._handler = None
            try:
                self._area.header_text_set(None)
                self._area.tag_redraw()
            except ReferenceError:
                pass
            _tag_all_view3d(self._scene)

        def cancel(self, context) -> None:
            self._finish(context)

    CLASSES = (BC_OT_viewport_pick,)
else:
    CLASSES = ()
