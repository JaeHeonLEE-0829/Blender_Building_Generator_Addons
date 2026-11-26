"""Instant real-3D execution (`BC_OT_live_commit`) and 0.25s debounced auto-apply.

Eliminates the two-step wireframe PREVIEW -> APPLY ceremony in Guided mode:
1. Validates via the authoritative domain proposal.
2. If valid (`not blocked`), suppresses transient wireframe overlays and commits
   real 3D meshes and materials immediately in one seamless flow.
3. If blocked by spatial/safety rules, surfaces the friendly diagnostic and
   one-click Smart Fix options without mutating existing scene geometry.
"""
from __future__ import annotations

import time
import bpy
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, StringProperty

_SUPPRESS_PREVIEW_PTRS: set[int] = set()
_PENDING_COMMITS: dict[int, dict] = {}
_PENDING_HUB_ANCHORS: dict[int, tuple[str, list[tuple[float, float, float]]]] = {}


def schedule_hub_sync(scene, region_id: str, anchors, *, refresh: bool = False) -> None:
    """Attach 3D Connection Hubs automatically as soon as the current `live_commit` finishes.

    `refresh` asks for the sync even without a new joint: an existing road or bridge was
    re-laid, so the hubs that already join it must re-read where it now meets them.
    """
    if scene is None or not region_id or not (anchors or refresh):
        return
    pts = [(float(p[0]), float(p[1]), float(p[2])) for p in anchors]
    if pts or refresh:
        _PENDING_HUB_ANCHORS[scene.as_pointer()] = (str(region_id), pts)


def _flush_pending_hub_sync(scene) -> None:
    if scene is None:
        return
    item = _PENDING_HUB_ANCHORS.pop(scene.as_pointer(), None)
    if not item:
        return
    region_id, anchors = item
    try:
        from building_creator.operators.connection_hubs import sync_hubs_after_commit
        sync_hubs_after_commit(scene, region_id, anchors)
    except Exception:
        pass


def is_preview_suppressed(scene) -> bool:
    if scene is None:
        return False
    return scene.as_pointer() in _SUPPRESS_PREVIEW_PTRS


def enhance_viewport_shading(context=None) -> None:
    """Configure Solid viewport with Material colors + Cavity so real meshes pop at 60fps."""
    if bpy.app.background:
        return
    wm = getattr(bpy.context, 'window_manager', None)
    if wm is None:
        return
    for window in wm.windows:
        for area in window.screen.areas:
            if area.type != 'VIEW_3D':
                continue
            space = area.spaces.active
            shading = getattr(space, 'shading', None)
            if shading is None:
                continue
            if shading.type == 'SOLID':
                try:
                    shading.color_type = 'MATERIAL'
                    shading.show_cavity = True
                    shading.cavity_type = 'BOTH'
                    shading.cavity_ridge_factor = 0.85
                    shading.cavity_valley_factor = 0.85
                    shading.show_object_outline = True
                except Exception:
                    pass
            area.tag_redraw()


def reset_managed_world(scene) -> None:
    """Cleanly remove managed environment/city/building entities to switch themes in 1 click.

    Preserves any user-authored objects and detached components (`bc_detached`).
    """
    from building_creator.operators import environment as env_op
    from building_creator.blender import display_environment as disp_env

    env_op.cancel_all()
    disp_env.clear()

    managed_bids: set[str] = set()
    to_remove = []
    for obj in list(scene.objects):
        if obj.get('bc_detached'):
            continue
        if (
            obj.get('bc_environment_id')
            or obj.get('bc_city_placement_id')
            or obj.get('bc_city_preview')
            or obj.get('bc_building_id')
        ):
            if obj.get('bc_building_id'):
                managed_bids.add(str(obj.get('bc_building_id')))
            to_remove.append(obj)

    for obj in to_remove:
        data = obj.data
        bpy.data.objects.remove(obj, do_unlink=True)
        if data is not None and getattr(data, 'users', 1) == 0:
            if isinstance(data, bpy.types.Mesh) and (data.get('bc_environment_owned') or data.get('bc_owned')):
                bpy.data.meshes.remove(data)
            elif isinstance(data, bpy.types.Curve):
                bpy.data.curves.remove(data)
            elif isinstance(data, bpy.types.Light):
                bpy.data.lights.remove(data)

    # Clean up city design source collections/scenes that are now unused
    for col in list(bpy.data.collections):
        if col.name.startswith('BC City Design ') and len(col.objects) == 0 and col.users <= 1:
            bpy.data.collections.remove(col)
    for sc in list(bpy.data.scenes):
        if sc != scene and sc.get('bc_city_design_id') and len(sc.objects) == 0:
            bpy.data.scenes.remove(sc)

    for text in list(bpy.data.texts):
        if text.get('bc_role') in ('blueprint', 'plan') and text.get('bc_building_id') in managed_bids:
            bpy.data.texts.remove(text)

    for key in (
        'bc_environment_document',
        'bc_environment_plan',
        'bc_city_document',
        'bc_city_design_bindings',
        'bc_external_ground_manifest',
        'bc_external_grounds',
    ):
        if key in scene:
            del scene[key]

    if hasattr(scene, 'bc_settings'):
        scene.bc_settings.building_id = ''
    if hasattr(scene, 'bc_city'):
        scene.bc_city.editing_placement = ''
        scene.bc_city.message = ''
    if hasattr(scene, 'bc_environment'):
        scene.bc_environment.message = ''
        scene.bc_environment.ground_requested = scene.bc_environment.ground is not None

    disp_env.clear()
    LiveAutoApplyRuntime.reset_baselines()


_DOMAIN_PREVIEW_CALLS: dict[str, tuple[str, dict]] = {
    'ENVIRONMENT': ('environment', {'action': 'PREVIEW'}),
    'ROAD': ('road_edit', {'action': 'PREVIEW'}),
    'JUNCTION': ('road_junction', {'action': 'PREVIEW'}),
    'CROSSING': ('road_crossing_edit', {'action': 'PREVIEW'}),
    'BRIDGE': ('bridge_edit', {'action': 'PREVIEW'}),
    'PARCEL': ('parcel_boundary', {'action': 'PREVIEW'}),
    'PARCEL_LAYOUT': ('parcel_layout', {'action': 'PREVIEW'}),
    'PARCEL_MOVEMENT': ('parcel_movement', {'action': 'PREVIEW'}),
    'YARD': ('yard_edit', {'action': 'PREVIEW'}),
    'CULTIVATION': ('cultivation_edit', {'action': 'PREVIEW'}),
    'FENCE': ('fence', {'action': 'PREVIEW'}),
    'FACILITY': ('facility_edit', {'action': 'PREVIEW'}),
    'POLE': ('facility_edit', {'action': 'PREVIEW'}),
    'UTILITY': ('utility_connection_edit', {'action': 'PREVIEW'}),
    'WIRE': ('utility_connection_edit', {'action': 'PREVIEW'}),
    'WATER': ('water_network_edit', {'action': 'PREVIEW'}),
    'COAST': ('coast_edit', {'action': 'PREVIEW'}),
    'REGION': ('region_boundary', {'action': 'PREVIEW'}),
    'LOOK': ('scene_look_controls', {'action': 'PREVIEW'}),
    'VEGETATION_STROKE': ('vegetation', {'action': 'PREVIEW'}),
}


def _invoke_op_by_idname(op_idname: str, kwargs: dict):
    mod_name, fn_name = op_idname.split('.', 1)
    op_fn = getattr(getattr(bpy.ops, mod_name), fn_name)
    return op_fn(**(kwargs or {}))


def _is_any_modal_brush_active() -> bool:
    try:
        from building_creator.operators import environment_brush, vegetation_brush, viewport_pick
        return bool(
            environment_brush._brushes
            or vegetation_brush._brushes
            or viewport_pick._active
        )
    except Exception:
        return False


def _is_any_worker_busy(scene) -> bool:
    from building_creator.operators.jobs import generation_running
    if generation_running() or scene.bc_environment.busy:
        return True
    from building_creator.operators import (
        bridges as bridge_op,
        coasts as coast_op,
        cultivation as cult_op,
        environment as env_op,
        facilities as fac_op,
        fences as fence_op,
        parcel_layout as layout_op,
        parcel_movement as move_op,
        parcels as parcel_op,
        regions as region_op,
        road_crossings as cross_op,
        road_junctions as junc_op,
        roads as road_op,
        utility_connections as util_op,
        vegetation as veg_op,
        water_network as water_op,
        yards as yard_op,
    )
    return bool(
        env_op._active
        or road_op._active
        or junc_op._active
        or cross_op._active
        or bridge_op._active
        or veg_op._active
        or water_op._active
        or coast_op._active
        or cult_op._active
        or fence_op._active
        or fac_op._active
        or util_op._active
        or yard_op._active
        or parcel_op._active
        or layout_op._active
        or move_op._active
        or region_op._active
    )


_AUTO_VEG_CLEAR_DOMAINS = frozenset(
    {'ROAD', 'BRIDGE', 'WATER', 'PARCEL_LAYOUT', 'FACILITY', 'POLE', 'FENCE'}
)


def _is_pure_veg_obstruction(raw_reasons: tuple[str, ...]) -> bool:
    """Return True when every blocking reason is an unlocked procedural plant obstruction."""
    if not raw_reasons:
        return False
    for r in raw_reasons:
        if any(k in r for k in ('잠금·수동 수정 식생', '저장된 식생의 접지 높이')):
            return False
        is_veg_collision = '식생' in r and any(
            k in r for k in ('충돌', '침범', '보존할 수 없습니다')
        )
        is_scatter_delta = 'scatter:' in r and '형상이 달라집니다' in r
        if not (is_veg_collision or is_scatter_delta):
            return False
    return True


def _try_auto_clear_obstructing_veg(context, scene, dom: str, draft) -> bool:
    """In Guided mode, automatically clear unlocked obstructing plants once and re-commit."""
    if getattr(getattr(scene, 'bc_settings', None), 'ui_mode', 'GUIDED') != 'GUIDED':
        return False
    if dom not in _AUTO_VEG_CLEAR_DOMAINS:
        return False
    if not _is_pure_veg_obstruction(draft.raw_reasons):
        return False
    try:
        from building_creator.operators.smart_fix import _execute_clear_obstructing_trees
        res = _execute_clear_obstructing_trees(context, scene, dom, auto_retry=True)
        return res != {'CANCELLED'}
    except Exception:
        return False


def _try_regenerate_stale_scene(context, scene, dom: str, draft) -> bool:
    """Rebuild a scene made by an older add-on once, then retry the edit that it blocked.

    An edit of one bridge may only change that bridge. When this add-on builds other,
    untouched parts differently from the version that made the scene, every such edit
    is refused for changing them. Bringing the whole scene up to date first is what the
    user would otherwise have to work out alone. The retry is queued as `regenerated`,
    so an edit that is still refused after the rebuild is reported, not rebuilt again.
    """
    if dom != 'BRIDGE' or not draft.raw_reasons:
        return False
    if not all('영향 밖의 형상이 변경됩니다' in reason for reason in draft.raw_reasons):
        return False
    try:
        from building_creator.blender.adapters.city import load_city
        from building_creator.blender.adapters.environment import load_environment
        from building_creator.operators.connection_hubs import commit_environment_document

        env = load_environment(scene)
        if env is None or env.read_only:
            return False
        if draft.cancel_operator:
            _invoke_op_by_idname(draft.cancel_operator, draft.cancel_kwargs)
        commit_environment_document(
            scene,
            env.edited(lambda d: d.update(revision=int(d.get('revision', 0)) + 1)),
            load_city(scene),
            message='장면을 현재 버전의 형상으로 다시 맞춘 뒤 이어서 적용합니다',
        )
        queue_live_commit_after_busy(scene, dom, regenerated=True)
        return True
    except Exception:
        return False


def queue_live_commit_after_busy(scene, domain: str, *, veg_cleared: bool = False, regenerated: bool = False) -> None:
    """Schedule `live_commit(domain)` to fire automatically as soon as active workers finish."""
    if scene is None:
        return
    dom = domain.strip().upper()
    if dom not in _DOMAIN_PREVIEW_CALLS:
        return
    ptr = scene.as_pointer()
    if bpy.app.background and not _is_any_worker_busy(scene):
        bpy.ops.building_creator.live_commit(domain=dom, veg_cleared=veg_cleared, regenerated=regenerated)
        return
    _PENDING_COMMITS[ptr] = {
        'stage': 'START_PREVIEW',
        'domain': dom,
        'veg_cleared': bool(veg_cleared),
        'regenerated': bool(regenerated),
    }
    if not bpy.app.timers.is_registered(_commit_timer):
        bpy.app.timers.register(_commit_timer, first_interval=0.02)


def _commit_timer():
    """Poll active live-commit transitions until preview finishes, then auto-APPLY."""
    if not _PENDING_COMMITS:
        return None
    live_scenes = {s.as_pointer(): s for s in bpy.data.scenes}
    for ptr, entry in list(_PENDING_COMMITS.items()):
        scene = live_scenes.get(ptr)
        if scene is None:
            _PENDING_COMMITS.pop(ptr, None)
            _SUPPRESS_PREVIEW_PTRS.discard(ptr)
            continue
        if _is_any_worker_busy(scene):
            continue
        stage = entry['stage']
        if stage == 'START_PREVIEW':
            dom = entry.get('domain', 'ROAD')
            spec = _DOMAIN_PREVIEW_CALLS.get(dom)
            if spec is None:
                _PENDING_COMMITS.pop(ptr, None)
                _SUPPRESS_PREVIEW_PTRS.discard(ptr)
                continue
            _SUPPRESS_PREVIEW_PTRS.add(ptr)
            entry['stage'] = 'WAIT_PREVIEW'
            op_name, kwargs = spec
            try:
                if scene.view_layers:
                    scene.view_layers[0].update()
                res = getattr(bpy.ops.building_creator, op_name)(**kwargs)
            except Exception:
                _PENDING_COMMITS.pop(ptr, None)
                _SUPPRESS_PREVIEW_PTRS.discard(ptr)
                continue
            if res == {'CANCELLED'}:
                _PENDING_COMMITS.pop(ptr, None)
                _SUPPRESS_PREVIEW_PTRS.discard(ptr)
                continue
            if _is_any_worker_busy(scene):
                continue
            stage = 'WAIT_PREVIEW'
        if stage == 'WAIT_PREVIEW':
            from types import SimpleNamespace
            from building_creator.blender.selection_intent import active_draft_status
            vl = scene.view_layers[0] if scene.view_layers else None
            ctx = SimpleNamespace(
                scene=scene,
                view_layer=vl,
                active_object=vl.objects.active if vl else None,
                area=None,
                space_data=None,
            )
            draft = active_draft_status(ctx)
            if not draft.active:
                _PENDING_COMMITS.pop(ptr, None)
                _SUPPRESS_PREVIEW_PTRS.discard(ptr)
                LiveAutoApplyRuntime.record_current_baseline(scene)
                continue
            if draft.blocked or not draft.apply_operator:
                dom = entry.get('domain', 'ROAD')
                if not entry.get('veg_cleared') and _try_auto_clear_obstructing_veg(ctx, scene, dom, draft):
                    continue
                if not entry.get('regenerated') and _try_regenerate_stale_scene(ctx, scene, dom, draft):
                    continue
                # Blocked! Reveal diagnostic & Smart Fix options without mutating scene
                _PENDING_COMMITS.pop(ptr, None)
                _PENDING_HUB_ANCHORS.pop(ptr, None)
                _SUPPRESS_PREVIEW_PTRS.discard(ptr)
                enhance_viewport_shading()
                continue
            # Valid preview ready -> immediately chain into APPLY!
            entry['stage'] = 'WAIT_APPLY'
            try:
                if scene.view_layers:
                    scene.view_layers[0].update()
                _invoke_op_by_idname(draft.apply_operator, draft.apply_kwargs)
            except Exception:
                _PENDING_COMMITS.pop(ptr, None)
                _PENDING_HUB_ANCHORS.pop(ptr, None)
                _SUPPRESS_PREVIEW_PTRS.discard(ptr)
                continue
            if not _is_any_worker_busy(scene):
                _PENDING_COMMITS.pop(ptr, None)
                _SUPPRESS_PREVIEW_PTRS.discard(ptr)
                _flush_pending_hub_sync(scene)
                enhance_viewport_shading()
                LiveAutoApplyRuntime.record_current_baseline(scene)
        elif stage == 'WAIT_APPLY':
            _PENDING_COMMITS.pop(ptr, None)
            _SUPPRESS_PREVIEW_PTRS.discard(ptr)
            _flush_pending_hub_sync(scene)
            enhance_viewport_shading()
            LiveAutoApplyRuntime.record_current_baseline(scene)
    return 0.02 if _PENDING_COMMITS else None


class BC_OT_live_commit(bpy.types.Operator):
    """Validate and immediately realize real 3D geometry without wireframe confirmation."""

    bl_idname = 'building_creator.live_commit'
    bl_label = '실시간 바로 적용 / Apply Directly'
    bl_description = '검증 통과 시 미리보기 확인 절차 없이 곧바로 실제 3D 모델로 생성·반영합니다'
    bl_options = {'REGISTER', 'UNDO'}

    domain: StringProperty(default='ROAD', options={'SKIP_SAVE'})
    veg_cleared: BoolProperty(default=False, options={'SKIP_SAVE', 'HIDDEN'})
    regenerated: BoolProperty(default=False, options={'SKIP_SAVE', 'HIDDEN'})

    def execute(self, context):
        scene = context.scene
        if _is_any_worker_busy(scene):
            return {'CANCELLED'}
        dom = self.domain.strip().upper()
        spec = _DOMAIN_PREVIEW_CALLS.get(dom)
        if spec is None:
            self.report({'WARNING'}, f'지원하지 않는 즉시 적용 도메인입니다: {dom}')
            return {'CANCELLED'}

        ptr = scene.as_pointer()
        # Cancel any stale draft from a different domain first so operators never complain
        from building_creator.blender.selection_intent import active_draft_status
        existing = active_draft_status(context)
        if existing.active and existing.domain != dom and existing.cancel_operator:
            try:
                _invoke_op_by_idname(existing.cancel_operator, existing.cancel_kwargs)
            except Exception:
                pass

        _SUPPRESS_PREVIEW_PTRS.add(ptr)
        if dom == 'BRIDGE' and ptr not in _PENDING_HUB_ANCHORS:
            # An edited bridge may stand elsewhere afterwards: the hubs that join it read it again.
            env_settings = scene.bc_environment
            if env_settings.bridge_action == 'EDIT' and env_settings.region:
                schedule_hub_sync(scene, env_settings.region, [], refresh=True)
        op_name, kwargs = spec
        try:
            if scene.view_layers:
                scene.view_layers[0].update()
            res = getattr(bpy.ops.building_creator, op_name)(**kwargs)
        except Exception as exc:
            _SUPPRESS_PREVIEW_PTRS.discard(ptr)
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}

        if res == {'CANCELLED'}:
            _SUPPRESS_PREVIEW_PTRS.discard(ptr)
            return {'CANCELLED'}

        if bpy.app.background or not _is_any_worker_busy(scene):
            draft = active_draft_status(context)
            if not draft.active:
                _SUPPRESS_PREVIEW_PTRS.discard(ptr)
                return {'FINISHED'}
            if draft.blocked or not draft.apply_operator:
                if not self.veg_cleared and _try_auto_clear_obstructing_veg(context, scene, dom, draft):
                    if bpy.app.background or not _is_any_worker_busy(scene):
                        _SUPPRESS_PREVIEW_PTRS.discard(ptr)
                        enhance_viewport_shading(context)
                        LiveAutoApplyRuntime.record_current_baseline(scene)
                    return {'FINISHED'}
                if not self.regenerated and _try_regenerate_stale_scene(context, scene, dom, draft):
                    return {'FINISHED'}
                _PENDING_HUB_ANCHORS.pop(ptr, None)
                _SUPPRESS_PREVIEW_PTRS.discard(ptr)
                return {'FINISHED'}
            try:
                if scene.view_layers:
                    scene.view_layers[0].update()
                apply_res = _invoke_op_by_idname(draft.apply_operator, draft.apply_kwargs)
            except Exception as exc:
                _PENDING_HUB_ANCHORS.pop(ptr, None)
                _SUPPRESS_PREVIEW_PTRS.discard(ptr)
                self.report({'WARNING'}, str(exc))
                return {'CANCELLED'}
            if bpy.app.background or not _is_any_worker_busy(scene):
                _SUPPRESS_PREVIEW_PTRS.discard(ptr)
                if apply_res != {'CANCELLED'}:
                    _flush_pending_hub_sync(scene)
                else:
                    _PENDING_HUB_ANCHORS.pop(ptr, None)
                enhance_viewport_shading(context)
                LiveAutoApplyRuntime.record_current_baseline(scene)
                return {'FINISHED'} if apply_res != {'CANCELLED'} else {'CANCELLED'}
            _PENDING_COMMITS[ptr] = {'stage': 'WAIT_APPLY', 'domain': dom, 'veg_cleared': bool(self.veg_cleared), 'regenerated': bool(self.regenerated)}
        else:
            _PENDING_COMMITS[ptr] = {'stage': 'WAIT_PREVIEW', 'domain': dom, 'veg_cleared': bool(self.veg_cleared), 'regenerated': bool(self.regenerated)}

        if not bpy.app.timers.is_registered(_commit_timer):
            bpy.app.timers.register(_commit_timer, first_interval=0.02)
        return {'FINISHED'}


def _domain_slider_signature(scene, kind: str):
    """Return a hashable snapshot of interactive slider values for an active world card."""
    s = scene.bc_environment
    if kind == 'ROAD' and s.road_selection_id and s.road_action in ('DIMENSIONS', 'LANES'):
        return (
            'ROAD',
            s.road_selection_id,
            s.road_action,
            round(s.road_edit_width, 4),
            round(s.road_edit_sidewalk, 4),
            int(s.road_lane_count),
            int(s.road_lane_forward),
            s.road_lane_side,
        )
    if kind == 'FENCE' and s.fence_parcel_id and s.fence_action == 'EDIT' and not s.fence_shared:
        return (
            'FENCE',
            s.fence_parcel_id,
            s.fence_kit,
            s.fence_material,
            round(s.fence_height, 4),
            round(s.fence_inset, 4),
            s.fence_mode,
            s.fence_gate,
            round(s.fence_gate_width, 4),
            round(s.fence_gate_position, 4),
            bool(s.fence_opened),
        )
    if kind == 'YARD' and s.yard_parcel_id and s.yard_selection_id and s.yard_action == 'STYLE':
        return ('YARD', s.yard_parcel_id, s.yard_selection_id, s.yard_material)
    if kind == 'CULTIVATION' and s.cultivation_selection != 'NONE' and s.cultivation_operation == 'EDIT':
        from building_creator.application.commands.cultivation import FIELDS as CULT_FIELDS
        return (
            'CULTIVATION',
            s.cultivation_selection,
            tuple(
                round(getattr(s, 'cultivation_' + f), 4)
                if isinstance(getattr(s, 'cultivation_' + f), float)
                else getattr(s, 'cultivation_' + f)
                for f in CULT_FIELDS
            ),
        )
    if kind in ('FACILITY', 'POLE') and s.facility_selection_id and s.facility_action == 'MOVE':
        return (
            kind,
            s.facility_selection_id,
            round(s.facility_position[0], 4),
            round(s.facility_position[1], 4),
            round(s.facility_yaw, 4),
            bool(s.facility_light_enabled),
            round(s.facility_light_energy, 3),
            tuple(round(c, 3) for c in s.facility_light_color),
        )
    if kind == 'WIRE' and s.utility_selection_id and s.utility_action not in ('CREATE', 'REMOVE', 'RETIRE', 'RESTORE'):
        return (
            'WIRE',
            s.utility_selection_id,
            round(s.utility_sag, 4),
            round(s.utility_ground_clearance, 4),
            round(s.utility_road_clearance, 4),
        )
    if kind == 'COAST' and s.coast_id:
        from building_creator.application.commands.coasts import FIELDS as COAST_FIELDS
        return (
            'COAST',
            s.coast_id,
            tuple(round(getattr(s, 'coast_' + f), 4) for f in COAST_FIELDS),
        )
    if kind == 'WATER' and s.water_mode == 'EDGE' and s.water_edge_id and s.water_edge_action == 'EDIT':
        return (
            'WATER',
            s.water_edge_id,
            s.water_kind,
            round(s.water_width, 4),
            round(s.water_depth, 4),
            round(s.water_bank_width, 4),
            round(s.water_wet_width, 4),
            round(s.water_flow_speed, 4),
        )
    return None


class LiveAutoApplyRuntime:
    """Debounced (0.25s) real-time slider watcher for Guided mode."""

    DEBOUNCE_SECONDS = 0.25
    _domain_baselines: dict[int, tuple] = {}
    _pending_bldg: tuple | None = None
    _pending_bldg_since: float = 0.0
    _attempted_bldg: tuple | None = None
    _pending_dom: tuple | None = None
    _pending_dom_since: float = 0.0
    _attempted_dom: tuple | None = None

    @classmethod
    def reset_baselines(cls) -> None:
        cls._domain_baselines.clear()
        cls._pending_bldg = None
        cls._attempted_bldg = None
        cls._pending_dom = None
        cls._attempted_dom = None

    @classmethod
    def record_current_baseline(cls, scene) -> None:
        if scene is None or not hasattr(scene, 'bc_settings'):
            return
        try:
            from types import SimpleNamespace
            from building_creator.blender.selection_intent import classify_selection
            vl = scene.view_layers[0] if scene.view_layers else None
            ctx = SimpleNamespace(
                scene=scene,
                view_layer=vl,
                active_object=vl.objects.active if vl else None,
                selected_objects=[],
            )
            sel = classify_selection(ctx)
            sig = _domain_slider_signature(scene, sel.kind)
            ptr = scene.as_pointer()
            if sig is not None:
                cls._domain_baselines[ptr] = sig
            else:
                cls._domain_baselines.pop(ptr, None)
            cls._pending_dom = None
            cls._attempted_dom = sig
        except Exception:
            pass

    @classmethod
    def _poll_timer(cls):
        if bpy.app.background:
            return None
        try:
            ctx = bpy.context
            scene = getattr(ctx, 'scene', None)
            if scene is None or not hasattr(scene, 'bc_settings'):
                return 0.12
            settings = scene.bc_settings
            if (
                settings.ui_mode != 'GUIDED'
                or settings.hub_stage != 'REFINE'
                or not getattr(settings, 'live_update', True)
                or scene.get('bc_preview')
                or _PENDING_COMMITS
                or _is_any_modal_brush_active()
                or _is_any_worker_busy(scene)
                or getattr(getattr(scene, 'bc_city', None), 'active', False)
            ):
                return 0.14

            from building_creator.blender.selection_intent import active_draft_status, classify_selection
            draft = active_draft_status(ctx)
            if draft.active and not draft.blocked:
                return 0.12

            sel = classify_selection(ctx)
            now = time.monotonic()

            # 1. Building slider auto-apply
            if (
                settings.hub_stage == 'REFINE'
                and sel.kind in ('STANDALONE_BUILDING', 'CITY_BUILDING', 'BUILDING_PART')
                and sel.scope_ready
            ):
                bid = sel.ids.get('design_id') or sel.ids.get('building_id') or settings.building_id
                if bid and settings.building_id == bid:
                    from building_creator.blender.adapters.execution import load_blueprint
                    from building_creator.blender.property_groups.settings import parameter_values
                    bp = load_blueprint(bid)
                    if bp is not None and not bp.read_only:
                        base_params = bp.to_dict()['parameters']
                        cand = parameter_values(settings, base_params)
                        diff = tuple(
                            sorted(
                                (k, tuple(v) if isinstance(v, list) else v)
                                for k, v in cand.items()
                                if k not in base_params or v != base_params[k]
                            )
                        )
                        if diff:
                            sig = (bid, bp.hash, diff)
                            if sig != cls._attempted_bldg:
                                if sig != cls._pending_bldg:
                                    cls._pending_bldg = sig
                                    cls._pending_bldg_since = now
                                elif now - cls._pending_bldg_since >= cls.DEBOUNCE_SECONDS:
                                    cls._attempted_bldg = sig
                                    cls._pending_bldg = None
                                    bpy.ops.building_creator.generate(new_building=False)
                                    return 0.12
                        else:
                            cls._pending_bldg = None
                            cls._attempted_bldg = None

            # 2. World / infrastructure slider auto-apply
            if settings.hub_stage == 'REFINE':
                ptr = scene.as_pointer()
                dom_sig = _domain_slider_signature(scene, sel.kind)
                if dom_sig is not None:
                    if ptr not in cls._domain_baselines or cls._domain_baselines[ptr][:2] != dom_sig[:2]:
                        cls._domain_baselines[ptr] = dom_sig
                        cls._pending_dom = None
                    elif dom_sig != cls._domain_baselines[ptr] and dom_sig != cls._attempted_dom:
                        if dom_sig != cls._pending_dom:
                            cls._pending_dom = dom_sig
                            cls._pending_dom_since = now
                        elif now - cls._pending_dom_since >= cls.DEBOUNCE_SECONDS:
                            cls._attempted_dom = dom_sig
                            cls._pending_dom = None
                            bpy.ops.building_creator.live_commit(domain=dom_sig[0])
                            return 0.12
        except Exception:
            pass
        return 0.10

    @classmethod
    def register(cls) -> None:
        cls.reset_baselines()
        if not bpy.app.background and not bpy.app.timers.is_registered(cls._poll_timer):
            bpy.app.timers.register(cls._poll_timer, first_interval=0.15, persistent=True)
        for hname in ('load_pre', 'load_post', 'undo_post', 'redo_post'):
            hlist = getattr(bpy.app.handlers, hname, None)
            if hlist is not None and _on_reset not in hlist:
                hlist.append(_on_reset)

    @classmethod
    def unregister(cls) -> None:
        cls.reset_baselines()
        _PENDING_COMMITS.clear()
        _PENDING_HUB_ANCHORS.clear()
        _SUPPRESS_PREVIEW_PTRS.clear()
        if bpy.app.timers.is_registered(_commit_timer):
            bpy.app.timers.unregister(_commit_timer)
        if bpy.app.timers.is_registered(cls._poll_timer):
            bpy.app.timers.unregister(cls._poll_timer)
        for hname in ('load_pre', 'load_post', 'undo_post', 'redo_post'):
            hlist = getattr(bpy.app.handlers, hname, None)
            if hlist is not None and _on_reset in hlist:
                hlist.remove(_on_reset)


@persistent
def _on_reset(*_unused):
    LiveAutoApplyRuntime.reset_baselines()
    _PENDING_COMMITS.clear()
    _PENDING_HUB_ANCHORS.clear()
    _SUPPRESS_PREVIEW_PTRS.clear()
    try:
        from building_creator.operators.jobs import generation_running
        running = bool(generation_running())
    except Exception:
        running = False
    if not running:
        for sc in getattr(bpy.data, 'scenes', ()):
            env_s = getattr(sc, 'bc_environment', None)
            if env_s is not None and getattr(env_s, 'busy', False):
                env_s.busy = False
            city_s = getattr(sc, 'bc_city', None)
            if city_s is not None and getattr(city_s, 'active', False):
                city_s.active = False


register = LiveAutoApplyRuntime.register
unregister = LiveAutoApplyRuntime.unregister
CLASSES = (BC_OT_live_commit,)
