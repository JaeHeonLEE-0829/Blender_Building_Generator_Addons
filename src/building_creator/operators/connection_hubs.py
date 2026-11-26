"""Operators for 3D Modular Connection Hubs and duplicate-connection confirmation dialog."""
from __future__ import annotations

import json
import math
from typing import Sequence

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatVectorProperty, StringProperty


def _run_steps_sync(steps):
    while True:
        try:
            next(steps)
        except StopIteration as done:
            return done.value


def commit_environment_document(scene, new_env, new_city=None, *, message: str = '') -> bool:
    """Authoritatively realize `new_env` through `village_runtime.commit_steps` with full Undo safety."""
    from building_creator.blender.adapters.city import load_city
    from building_creator.blender.adapters.environment import load_environment
    from building_creator.blender.live_apply import LiveAutoApplyRuntime, enhance_viewport_shading
    from building_creator.blender.village_runtime import commit_steps
    from building_creator.core.city import CityDocument

    old_env = load_environment(scene)
    old_city = load_city(scene)
    if old_env is None or old_env.read_only:
        raise ValueError('편집 가능한 환경 문서가 필요합니다.')
    target_city = new_city or old_city
    if target_city is None:
        target_city = CityDocument().edited(lambda d: d.update(version='1.2.0'))

    s = scene.bc_environment
    if s.busy:
        raise ValueError('진행 중인 작업이 완료된 뒤 다시 시도하세요.')
    s.busy = True
    try:
        if scene.view_layers:
            scene.view_layers[0].update()
        _run_steps_sync(commit_steps(scene, old_env, new_env, old_city, target_city))
        if message:
            s.message = message
        enhance_viewport_shading()
        LiveAutoApplyRuntime.record_current_baseline(scene)
        return True
    finally:
        s.busy = False


def sync_hubs_after_commit(
    scene,
    region_id: str,
    anchor_points_world: Sequence[Sequence[float]],
    *,
    style: str | None = None,
) -> list[str]:
    """Create or update 3D Connection Hub modules at `anchor_points_world` right after a road/bridge commit."""
    from building_creator.application.commands.connection_hubs import (
        propose_sync_hub_at_point,
        prune_lonely_hubs,
        refresh_hub_ports,
    )
    from building_creator.blender.adapters.city import load_city
    from building_creator.blender.adapters.environment import load_environment

    env = load_environment(scene)
    if env is None or env.read_only or region_id not in env.data.get('regions', {}):
        return []
    city = load_city(scene)

    cur_env = env
    touched_ids: list[str] = []
    # Deduplicate anchors within 3.0m so we never create two stacked hubs
    deduped: list[tuple[float, float, float]] = []
    for pt in anchor_points_world:
        p3 = (float(pt[0]), float(pt[1]), float(pt[2]))
        if all(math.hypot(p3[0] - q[0], p3[1] - q[1]) > 3.0 for q in deduped):
            deduped.append(p3)

    for anchor in deduped:
        try:
            res = propose_sync_hub_at_point(cur_env, city, region_id, anchor, style=style)
            cur_env = res['environment']
            if not res.get('removed') and res['hub_id'] not in touched_ids:
                touched_ids.append(res['hub_id'])
        except Exception:
            continue

    # Every hub re-reads what it joins (the commit may have re-laid a branch of an older hub),
    # each end settles on its nearest hub, and hubs left with a single branch are dropped.
    refreshed = refresh_hub_ports(cur_env)
    cur_env = refreshed['environment']
    touched_ids += [hid for hid in refreshed['changed_hub_ids'] if hid not in touched_ids]
    pruned = prune_lonely_hubs(cur_env)
    cur_env = pruned['environment']
    touched_ids = [hid for hid in touched_ids if hid not in pruned['pruned_hub_ids']]

    if cur_env is not env:
        commit_environment_document(
            scene,
            cur_env,
            city,
            message=f'연결점 모듈 {len(touched_ids)}개 자동 연결 완료' if touched_ids else '빈 연결점 모듈 정리 완료',
        )
    return touched_ids


def next_bridge_request(s) -> tuple[str, float, float]:
    """Kind, deck width and sidewalk of the bridge the next two clicks place."""
    if getattr(s, 'bridge_draw_kind', 'PEDESTRIAN') == 'VEHICLE':
        return 'VEHICLE', float(s.bridge_draw_vehicle_width), float(s.bridge_draw_vehicle_sidewalk)
    return 'PEDESTRIAN', float(getattr(s, 'bridge_draw_width', 2.4)), 0.0


def apply_bridge_plan(scene, region_id: str, plan: dict, *, bridge_id: str = '', extra_hub_anchors=()) -> None:
    """Load a solved bridge plan into the bridge editor and realize it (new bridge, or `bridge_id` re-laid)."""
    from building_creator.blender import bridge_editor
    from building_creator.blender.live_apply import schedule_hub_sync

    s = scene.bc_environment
    # Bridges standing on a re-laid deck are moved by the same edit.
    bridge_editor.set_companions(scene, bridge_id, plan.get('kind', 'PEDESTRIAN'), plan.get('companions') if bridge_id else None)
    s.region_selection_id = region_id
    s.bridge_action = 'EDIT' if bridge_id else 'CREATE'
    if bridge_id:
        s.bridge_id = bridge_id
        s.bridge_reset = True
    s.bridge_kind = plan.get('kind', 'PEDESTRIAN')
    s.bridge_width = plan['width']
    s.bridge_sidewalk = plan.get('sidewalk', 0.0)
    s.bridge_start = plan['world_start']
    s.bridge_end = plan['world_end']
    s.bridge_deck_height = plan['deck_height']
    s.bridge_approach_length = plan['approach_length']
    s.bridge_pier_spacing = plan['pier_spacing']
    s.bridge_channel_clearance = plan['channel_clearance']
    # The plan was cleared against the ground with these sizes; build with the same ones.
    if 'deck_thickness' in plan:
        s.bridge_deck_thickness = plan['deck_thickness']
        s.bridge_pier_size = plan['pier_size']
    if s.bridge_kind == 'ROAD':
        s.bridge_road_a_id = plan['road_a_id']
        s.bridge_road_a_end = plan['road_a_end']
        s.bridge_road_b_id = plan['road_b_id']
        s.bridge_road_b_end = plan['road_b_end']
    bridge_editor.choices(scene, preserve=False)
    wanted_waters = set(plan['water_ids'])
    for row in s.bridge_waters:
        row.selected = row.identity in wanted_waters
    anchors = list(extra_hub_anchors) + list(plan.get('hub_anchors', ()))
    if bool(getattr(scene.bc_settings, 'live_update', True)):
        # A re-laid bridge always has its hubs re-read, even where it gains no new joint.
        schedule_hub_sync(scene, region_id, anchors, refresh=bool(bridge_id))
        bpy.ops.building_creator.live_commit(domain='BRIDGE')
    else:
        bpy.ops.building_creator.bridge_edit(action='PREVIEW')


def execute_road_or_bridge_placement(
    context,
    draw_mode: str,
    region_id: str,
    pt_a: Sequence[float],
    pt_b: Sequence[float],
    *,
    extra_hub_anchors: Sequence[Sequence[float]] = (),
) -> set[str]:
    """Run authoritative auto-merge planning + live commit + 3D Connection Hub attachment."""
    from building_creator.application.services.auto_merge import (
        solve_bridge_plan,
        solve_road_plan,
        solve_short_bridge_to_road_snap,
    )
    from building_creator.blender import bridge_editor
    from building_creator.blender.adapters.city import load_city
    from building_creator.blender.adapters.environment import load_environment
    from building_creator.blender.live_apply import schedule_hub_sync

    scene = context.scene
    s = scene.bc_environment
    env = load_environment(scene)
    if env is None or env.read_only:
        return {'CANCELLED'}
    city = load_city(scene)
    live = bool(getattr(scene.bc_settings, 'live_update', True))

    pa = (float(pt_a[0]), float(pt_a[1]), float(pt_a[2]))
    pb = (float(pt_b[0]), float(pt_b[1]), float(pt_b[2]))
    dist = math.hypot(pb[0] - pa[0], pb[1] - pa[1])

    # Short gap (<5.5m) between existing bridge end & road -> extend bridge flush + build Bridgehead Hub!
    if region_id and dist >= 0.2:
        br_ext = solve_short_bridge_to_road_snap(env, region_id, pa, pb, city=city)
        if br_ext is not None:
            s.region_selection_id = region_id
            s.bridge_action = 'EDIT'
            s.bridge_id = br_ext['bridge_id']
            s.bridge_kind = 'PEDESTRIAN'
            s.bridge_reset = True
            s.bridge_width = br_ext['width']
            s.bridge_sidewalk = 0.0
            s.bridge_start = br_ext['world_start']
            s.bridge_end = br_ext['world_end']
            s.bridge_deck_height = br_ext['deck_height']
            s.bridge_approach_length = br_ext['approach_length']
            s.bridge_pier_spacing = br_ext['pier_spacing']
            s.bridge_channel_clearance = br_ext['channel_clearance']
            bridge_editor.choices(scene, preserve=False)
            wanted_waters = set(br_ext['water_ids'])
            for row in s.bridge_waters:
                row.selected = row.identity in wanted_waters
            anchors = list(extra_hub_anchors) + [
                ((pa[0] + pb[0]) * 0.5, (pa[1] + pb[1]) * 0.5, (pa[2] + pb[2]) * 0.5)
            ]
            if live:
                schedule_hub_sync(scene, region_id, anchors)
                bpy.ops.building_creator.live_commit(domain='BRIDGE')
            else:
                bpy.ops.building_creator.bridge_edit(action='PREVIEW')
            return {'FINISHED'}

    if draw_mode == 'ROAD_DRAW':
        if dist < 2.0:
            raise ValueError('도로 끝점은 시작점에서 최소 2m 이상 떨어져야 합니다.')
        plan = solve_road_plan(
            env,
            region_id,
            pa,
            pb,
            float(s.road_edit_width),
            float(s.road_edit_sidewalk),
            city=city,
        )
        s.road_region_id = region_id
        s.road_action = plan['action']
        if plan['action'] == 'ADD':
            s.road_selection_id = plan['road_selection_id']
            s.road_insertion = plan['road_insertion']
            s.road_connection = 'NONE'
            s.road_via_points = ''
            s.road_connect_segment_b_index = 0
            s.road_position = plan['road_position']
        else:
            s.road_connection = plan['road_connection']
            s.road_connect_target_id = plan['road_connect_target_id']
            s.road_connect_segment_id = plan['road_connect_segment_id']
            s.road_connect_height = plan['road_connect_height']
            s.road_connect_segment_b_index = int(plan.get('segment_b_index', 0))
            s.road_position = plan['road_position']
            s.road_end_position = plan['road_end_position']
            s.road_via_points = (
                json.dumps([list(p) for p in plan['road_via_points']])
                if plan.get('road_via_points')
                else ''
            )
        anchors = list(extra_hub_anchors) + list(plan.get('hub_anchors', ()))
        if live:
            if anchors:
                schedule_hub_sync(scene, region_id, anchors)
            bpy.ops.building_creator.live_commit(domain='ROAD')
        else:
            bpy.ops.building_creator.road_edit(action='PREVIEW')
        return {'FINISHED'}

    if draw_mode == 'BRIDGE_DRAW':
        if dist < 4.5:
            raise ValueError('다리 끝점은 시작점에서 최소 4.5m 이상 떨어져야 합니다.')
        draw_kind, draw_width, draw_sidewalk = next_bridge_request(s)
        solved = solve_bridge_plan(
            env,
            region_id,
            pa,
            pb,
            preferred_width=draw_width,
            city=city,
            kind=draw_kind,
            sidewalk=draw_sidewalk,
        )
        apply_bridge_plan(scene, region_id, solved, extra_hub_anchors=extra_hub_anchors)
        return {'FINISHED'}

    return {'CANCELLED'}


class BC_OT_connection_hub_edit(bpy.types.Operator):
    """Create, edit, auto-sync, or remove 3D Modular Connection Hubs."""

    bl_idname = 'building_creator.connection_hub_edit'
    bl_label = '연결점 모듈 편집'
    bl_description = '교량·도로를 자연스럽게 이어주는 3D 연결점 모듈(교두보·광장·로터리)을 생성·수정·삭제합니다'
    bl_options = {'REGISTER', 'UNDO'}

    action: EnumProperty(
        name='작업',
        items=[
            ('APPLY', '스타일·크기 반영', '선택한 연결점 모듈의 스타일·반경·재질을 반영합니다'),
            ('AUTO_SEAMS', '모든 다리·도로 연결점 자동 다듬기', '다리·도로 접합부마다 3D 연결점 모듈을 자동 배치·갱신합니다'),
            ('CREATE_AT_POINT', '지정 위치에 연결점 배치', '지정한 위치에 새 연결점 모듈을 배치합니다'),
            ('REMOVE', '연결점 삭제', '선택한 연결점 모듈을 삭제합니다'),
        ],
        default='APPLY',
    )
    point_world: FloatVectorProperty(name='위치', size=3, default=(0.0, 0.0, 0.0), options={'SKIP_SAVE'})
    region_id: StringProperty(default='', options={'SKIP_SAVE'})

    def execute(self, context):
        from building_creator.application.commands.connection_hubs import (
            propose_auto_hubs_for_seams,
            propose_hub_edit,
            propose_hub_remove,
            propose_sync_hub_at_point,
        )
        from building_creator.blender.adapters.city import load_city
        from building_creator.blender.adapters.environment import load_environment

        scene = context.scene
        s = scene.bc_environment
        env = load_environment(scene)
        if env is None or env.read_only:
            self.report({'WARNING'}, '편집 가능한 환경 문서가 필요합니다.')
            return {'CANCELLED'}
        city = load_city(scene)

        try:
            if self.action == 'AUTO_SEAMS':
                res = propose_auto_hubs_for_seams(env, city, region_id=self.region_id or None)
                created = len(res['created_ids'])
                updated = len(res['updated_ids'])
                pruned = len(res.get('pruned_hub_ids', ()))
                if created == 0 and updated == 0 and pruned == 0:
                    self.report({'INFO'}, '새로 연결점 모듈을 추가할 다리·도로 접합부가 없습니다.')
                    return {'FINISHED'}
                commit_environment_document(
                    scene,
                    res['environment'],
                    city,
                    message=f'연결점 모듈 정리 완료 (신규 {created} · 갱신 {updated} · 빈 연결점 정리 {pruned})',
                )
                if res['created_ids']:
                    s.hub_selection_id = res['created_ids'][0]
                elif s.hub_selection_id in res.get('pruned_hub_ids', ()):
                    s.hub_selection_id = ''
                self.report({'INFO'}, f'연결점 모듈 {created}개 생성, {updated}개 갱신, 빈 연결점 {pruned}개 정리했습니다.')
                return {'FINISHED'}

            if self.action == 'CREATE_AT_POINT':
                rid = self.region_id or s.region_selection_id or s.road_region_id
                if rid not in env.data.get('regions', {}):
                    rid = next(iter(env.data.get('regions', {})), '')
                res = propose_sync_hub_at_point(
                    env,
                    city,
                    rid,
                    tuple(self.point_world),
                    style=s.hub_style,
                    radius=float(s.hub_radius),
                    material=s.hub_material,
                    standalone=True,
                )
                commit_environment_document(scene, res['environment'], city, message='연결점 모듈 배치 완료')
                s.hub_selection_id = res['hub_id']
                return {'FINISHED'}

            hid = s.hub_selection_id
            if not hid or hid == 'NONE' or hid not in env.data.get('connection_hubs', {}):
                self.report({'WARNING'}, '편집할 연결점 모듈을 먼저 선택하세요.')
                return {'CANCELLED'}

            if self.action == 'REMOVE':
                res = propose_hub_remove(env, city, hid)
                commit_environment_document(scene, res['environment'], city, message='연결점 모듈 삭제 완료')
                s.hub_selection_id = ''
                return {'FINISHED'}

            # APPLY edits
            z_off = float(getattr(s, 'hub_height_offset', 0.0))
            res = propose_hub_edit(
                env,
                city,
                hid,
                style=s.hub_style,
                radius=float(s.hub_radius),
                material=s.hub_material,
                z_offset=z_off,
                refresh_ports=True,
            )
            commit_environment_document(scene, res['environment'], city, message='연결점 모듈 스타일 반영 완료')
            s.hub_height_offset = 0.0
            return {'FINISHED'}
        except Exception as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}


class BC_OT_confirm_connection_action(bpy.types.Operator):
    """Ask user whether to Replace an already-connected road/bridge or Add a Branch via Connection Hub."""

    bl_idname = 'building_creator.confirm_connection_action'
    bl_label = '이미 연결된 지점 감지'
    bl_description = '이미 도로·다리가 연결된 지점을 클릭했을 때 교체 또는 연결점 모듈 갈래 추가를 선택합니다'
    bl_options = {'REGISTER', 'UNDO'}

    choice: EnumProperty(
        name='진행 방식',
        items=[
            (
                'ADD_BRANCH',
                '연결점 모듈에 새 갈래 추가 (권장)',
                '기존 연결을 유지하고 3D 연결점 모듈을 배치해 새 도로·다리를 자연스럽게 합칩니다',
            ),
            (
                'REPLACE',
                '기존 연결 제거 후 새로 교체',
                '이미 연결된 기존 도로·다리를 깔끔히 제거하고 지금 지정한 위치로 교체합니다',
            ),
            (
                'CANCEL',
                '취소',
                '장면을 변경하지 않고 돌아갑니다',
            ),
        ],
        default='ADD_BRANCH',
    )
    draw_mode: StringProperty(default='ROAD_DRAW', options={'SKIP_SAVE', 'HIDDEN'})
    region_id: StringProperty(default='', options={'SKIP_SAVE', 'HIDDEN'})
    pt_a: FloatVectorProperty(size=3, default=(0.0, 0.0, 0.0), options={'SKIP_SAVE', 'HIDDEN'})
    pt_b: FloatVectorProperty(size=3, default=(0.0, 0.0, 0.0), options={'SKIP_SAVE', 'HIDDEN'})
    occupied_label: StringProperty(default='이미 연결된 도로·다리가 있습니다.', options={'SKIP_SAVE', 'HIDDEN'})
    replace_kind: StringProperty(default='', options={'SKIP_SAVE', 'HIDDEN'})
    replace_id: StringProperty(default='', options={'SKIP_SAVE', 'HIDDEN'})
    hub_id: StringProperty(default='', options={'SKIP_SAVE', 'HIDDEN'})
    hub_center: FloatVectorProperty(size=3, default=(0.0, 0.0, 0.0), options={'SKIP_SAVE', 'HIDDEN'})

    def invoke(self, context, event):
        if bpy.app.background:
            return self.execute(context)
        return context.window_manager.invoke_props_dialog(self, width=440)

    def draw(self, context):
        layout = self.layout
        warn = layout.box()
        warn.label(text='이미 연결된 지점이 있습니다', icon='INFO')
        warn.label(text=self.occupied_label)
        layout.separator(factor=0.4)
        col = layout.column(align=True)
        col.label(text='어떻게 연결할까요?')
        col.prop(self, 'choice', expand=True)

    def execute(self, context):
        if self.choice == 'CANCEL':
            return {'CANCELLED'}

        from building_creator.application.commands.connection_hubs import (
            propose_remove_entity,
            propose_sync_hub_at_point,
        )
        from building_creator.blender.adapters.city import load_city
        from building_creator.blender.adapters.environment import load_environment

        scene = context.scene
        env = load_environment(scene)
        city = load_city(scene)
        if env is None or env.read_only:
            self.report({'WARNING'}, '편집 가능한 환경 문서가 필요합니다.')
            return {'CANCELLED'}

        hub_anchor = (float(self.hub_center[0]), float(self.hub_center[1]), float(self.hub_center[2]))
        try:
            if self.choice == 'REPLACE' and self.replace_kind and self.replace_id:
                rem = propose_remove_entity(env, city, self.replace_kind, self.replace_id)
                commit_environment_document(
                    scene,
                    rem['environment'],
                    city,
                    message=f'기존 연결({self.replace_id[-6:]}) 제거 후 교체 진행 중',
                )
            elif self.choice == 'ADD_BRANCH' and not self.hub_id:
                # Ensure a 3D Connection Hub exists first so the new branch snaps cleanly onto its rim!
                # A lone bridge landing joins nothing yet; its hub is built with the new branch.
                try:
                    pre_hub = propose_sync_hub_at_point(env, city, self.region_id, hub_anchor)
                except ValueError:
                    pre_hub = None
                if pre_hub is not None and not pre_hub.get('removed'):
                    commit_environment_document(
                        scene,
                        pre_hub['environment'],
                        city,
                        message='연결점 모듈 생성 완료 · 새 갈래 연결 중',
                    )

            return execute_road_or_bridge_placement(
                context,
                self.draw_mode,
                self.region_id,
                tuple(self.pt_a),
                tuple(self.pt_b),
                extra_hub_anchors=[hub_anchor],
            )
        except Exception as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}


# Scene pointer -> the other selected bridges still to change, after the one being changed now.
_CONVERT_QUEUE: dict[int, dict] = {}


def conversion_order(data: dict, active: str, names: Sequence[str], kind: str) -> list[str]:
    """The active bridge and every other selected one that can become `kind`, hosts first.

    A bridge standing on another's deck is laid against that deck, so the deck is changed
    before it: a roadway cannot arrive on a footbridge, and a footbridge moved along with its
    host must be changed after the host has moved it.
    """
    from building_creator.core.bridges import deck_joints

    bridges = data.get('bridges', {})
    chosen = [active] if active else []
    for name in names:
        parts = str(name).split(':')
        if len(parts) >= 2 and parts[0] == 'bridge' and parts[1] not in chosen:
            record = bridges.get(parts[1])
            if record is not None and record.get('kind') in ('PEDESTRIAN', 'VEHICLE') and record['kind'] != kind:
                chosen.append(parts[1])
    ordered: list[str] = []
    while len(ordered) < len(chosen):
        for bid in chosen:
            if bid in ordered:
                continue
            record = bridges.get(bid)
            hosts = {j['bridge_id'] for j in deck_joints(data, record) if j is not None} if record else set()
            if not any(h in chosen and h not in ordered for h in hosts):
                ordered.append(bid)
                break
        else:
            ordered.extend(b for b in chosen if b not in ordered)
    return ordered


def _convert_queue_timer():
    """Change the next selected bridge once the change before it, and its hubs, have settled."""
    from building_creator.blender import live_apply

    scenes = {sc.as_pointer(): sc for sc in bpy.data.scenes}
    for ptr, item in list(_CONVERT_QUEUE.items()):
        scene = scenes.get(ptr)
        if scene is None:
            _CONVERT_QUEUE.pop(ptr, None)
            continue
        s = scene.bc_environment
        if s.busy or ptr in live_apply._PENDING_COMMITS or ptr in live_apply._PENDING_HUB_ANCHORS:
            item['idle'] = 0
            continue
        item['idle'] += 1
        if item['idle'] < 5:
            continue
        note = s.bridge_convert_note.partition('|')[2]
        if note and note not in item['notes']:
            item['notes'].append(note)
        if not item['ids']:
            _CONVERT_QUEUE.pop(ptr, None)
            if len(item['notes']) > 1:
                s.bridge_convert_note = s.bridge_id + '|' + ' '.join(item['notes'])
            continue
        bid = item['ids'].pop(0)
        item['idle'] = 0
        try:
            window = bpy.context.window_manager.windows[0]
            area = next((a for a in window.screen.areas if a.type == 'VIEW_3D'), None)
            override = {'window': window}
            if area is not None:
                override.update(area=area, region=next((r for r in area.regions if r.type == 'WINDOW'), None))
            with bpy.context.temp_override(**override):
                bpy.ops.building_creator.bridge_convert_kind(kind=item['kind'], bridge_id=bid, queued=True)
        except Exception as exc:
            item['notes'].append(f'다리({bid[-6:]}): {exc}')
    return 0.1 if _CONVERT_QUEUE else None


class BC_OT_bridge_convert_kind(bpy.types.Operator):
    """Re-lay the selected bridge between its own two landings as a footbridge or a vehicle bridge."""

    bl_idname = 'building_creator.bridge_convert_kind'
    bl_label = '다리 종류 바꾸기'
    bl_description = '선택한 다리를 같은 두 지점 사이의 보행교 또는 차량교로 바꿉니다 (Ctrl+Z로 되돌릴 수 있음)'
    bl_options = {'REGISTER', 'UNDO'}

    kind: EnumProperty(
        name='바꿀 종류',
        items=[
            ('VEHICLE', '차량교', '차가 다니는 다리. 아스팔트 상판·차선·방호벽, 완만한 경사'),
            ('PEDESTRIAN', '보행교', '사람이 걷는 다리'),
        ],
        default='VEHICLE',
    )
    bridge_id: StringProperty(default='', options={'SKIP_SAVE'})
    queued: BoolProperty(default=False, options={'SKIP_SAVE', 'HIDDEN'})

    def execute(self, context):
        result = self._convert(context)
        scene = context.scene
        rest = getattr(self, '_rest', [])
        if rest and not self.queued:
            # Every other selected bridge follows, one change at a time.
            _CONVERT_QUEUE[scene.as_pointer()] = {'kind': self.kind, 'ids': list(rest), 'notes': [], 'idle': 0}
            if not bpy.app.timers.is_registered(_convert_queue_timer):
                bpy.app.timers.register(_convert_queue_timer, first_interval=0.1)
            return {'FINISHED'}
        return result

    def _convert(self, context):
        from building_creator.application.commands.bridges import propose as bridge_propose
        from building_creator.application.services.auto_merge import _is_veg_only_block, solve_bridge_conversion
        from building_creator.blender.adapters.city import load_city
        from building_creator.blender.adapters.environment import load_environment
        from building_creator.core.city import CityDocument
        from building_creator.core.frames import point

        scene = context.scene
        s = scene.bc_environment
        env = load_environment(scene)
        if env is None or env.read_only:
            self.report({'WARNING'}, '편집 가능한 환경 문서가 필요합니다.')
            return {'CANCELLED'}
        if s.busy:
            self.report({'WARNING'}, '진행 중인 작업이 완료된 뒤 다시 시도하세요.')
            return {'CANCELLED'}
        bid = self.bridge_id or s.bridge_id
        self._rest = []
        if not self.queued:
            chain = conversion_order(env.data, bid, [o.name for o in (getattr(context, 'selected_objects', None) or ())], self.kind)
            if chain:
                bid, self._rest = chain[0], chain[1:]
        label = '차량교' if self.kind == 'VEHICLE' else '보행교'
        if self.kind == 'VEHICLE':
            width, sidewalk = float(s.bridge_draw_vehicle_width), float(s.bridge_draw_vehicle_sidewalk)
            # If the asked width does not fit this spot, the same bridge is tried narrower:
            # without sidewalks, then one lane and a half, then a single lane.
            sizes = [(width, sidewalk)]
            for size in ((width, 0.0), (4.0, 0.0), (3.0, 0.0)):
                if size[0] + 2.0 * size[1] < sizes[-1][0] + 2.0 * sizes[-1][1] - 1e-6:
                    sizes.append(size)
        else:
            sizes = [(float(s.bridge_draw_width), 0.0)]
        bridge = env.data.get('bridges', {}).get(bid)
        city = load_city(scene)
        town = city if (city is not None and not city.read_only) else CityDocument().edited(
            lambda d: d.update(version='1.2.0')
        )

        def attempt(size):
            # A wider bridge may only fit beside its own line: a neighbour at the same curb
            # leaves room on one side. Far enough that the edge facing it stays put, then further.
            if bridge is None:
                raise ValueError('종류를 바꿀 다리를 먼저 선택하세요.')
            grow = (size[0] + 2.0 * size[1] - float(bridge['width']) - 2.0 * float(bridge['sidewalk'])) / 2.0
            shifts = [0.0] + ([side * step for step in (grow, grow + 0.75) for side in (1.0, -1.0)] if grow > 1e-6 else [])
            refusal = None
            for shift in shifts:
                try:
                    plan = attempt_at(size, shift)
                except ValueError as exc:
                    refusal = refusal or exc
                    continue
                plan['shift'] = shift
                return plan
            raise refusal

        def attempt_at(size, shift):
            plan = solve_bridge_conversion(env, bid, self.kind, width=size[0], sidewalk=size[1], _shift=shift)
            frame = env.data['frames'][bridge['frame_id']]
            # Check the change before touching the editor, so a refusal leaves nothing half-entered.
            check = bridge_propose(
                env,
                town,
                bridge['region_id'],
                'EDIT',
                bridge_id=bid,
                kind=plan['kind'],
                points=[point(frame, p, inverse=True) for p in (plan['world_start'], plan['world_end'])],
                water_ids=plan['water_ids'],
                reset=True,
                width=plan['width'],
                sidewalk=plan['sidewalk'],
                deck_thickness=plan['deck_thickness'],
                deck_height=plan['deck_height'] - float(frame['origin'][2]),
                approach_length=plan['approach_length'],
                pier_spacing=plan['pier_spacing'],
                pier_size=plan['pier_size'],
                channel_clearance=plan['channel_clearance'],
                companions=plan.get('companions') or None,
            )
            reasons = check['report']['reasons']
            if check['blocked'] and not _is_veg_only_block(reasons):
                reason = reasons[0] if reasons else '이 자리에는 놓을 수 없습니다.'
                if '종단 경사' in reason:
                    reason = (
                        '두 끝의 높이 차에 비해 다리가 짧아 '
                        + ('차가 다닐 수 있는 경사(15%)' if self.kind == 'VEHICLE' else '걸을 수 있는 경사')
                        + '가 나오지 않습니다. 더 긴 자리에 새로 놓으세요.'
                    )
                elif '영향 범위가 겹칩니다' in reason:
                    reason = '넓어진 다리가 옆의 다른 다리와 겹칩니다. 옆 다리와 간격을 두세요.'
                raise ValueError(reason)
            return plan

        plan = None
        first_refusal = ''
        for size in sizes:
            try:
                plan = attempt(size)
                break
            except ValueError as exc:
                first_refusal = first_refusal or str(exc)
                # Only a matter of room is worth retrying narrower.
                if not any(k in str(exc) for k in ('폭', '겹칩니다', '경사', '붙일 자리')):
                    break
        if plan is None:
            message = f'다리({bid[-6:]})는 {label}로 바꿀 수 없습니다: {first_refusal}'
            if len(sizes) > 1 and any(k in first_refusal for k in ('폭', '겹칩니다', '경사')):
                message += ' (더 좁은 폭으로도 놓을 자리가 없었습니다.)'
            s.message = message
            s.bridge_convert_note = bid + '|' + message
            self.report({'WARNING'}, message)
            return {'CANCELLED'}
        try:
            apply_bridge_plan(scene, bridge['region_id'], plan, bridge_id=bid)
        except ValueError as exc:
            message = f'다리({bid[-6:]})는 {label}로 바꿀 수 없습니다: {exc}'
            s.message = message
            s.bridge_convert_note = bid + '|' + message
            self.report({'WARNING'}, message)
            return {'CANCELLED'}
        note = ''
        if plan.get('matched_road'):
            note = f" 도로 끝과 일직선이라 그 도로 폭(차도 {plan['width']:g}m · 보도 {plan['sidewalk']:g}m)에 맞췄습니다."
        elif self.kind == 'VEHICLE' and (plan['width'], plan['sidewalk']) != sizes[0]:
            note = (
                f" 요청한 폭은 이 자리에 맞지 않아 차도 {plan['width']:g}m · 보도 {plan['sidewalk']:g}m로 줄여 놓았습니다."
            )
        if plan.get('shift'):
            note += f" 옆 다리·도로와 겹치지 않도록 옆으로 {abs(plan['shift']):g}m 옮겨 놓았습니다."
        if plan.get('companions'):
            note += ' 붙어 있던 다리(' + ', '.join(g[-6:] for g in sorted(plan['companions'])) + ')도 새 상판에 맞춰 다시 붙였습니다.'
        message = f'다리({bid[-6:]})를 {label}로 바꿨습니다.{note} Ctrl+Z로 되돌릴 수 있습니다.'
        s.bridge_convert_note = bid + '|' + message
        self.report({'INFO'}, message)
        return {'FINISHED'}


class BC_OT_delete_infra_entity(bpy.types.Operator):
    """Safely delete a selected or clicked road, bridge, or Connection Hub with full Undo support."""

    bl_idname = 'building_creator.delete_infra_entity'
    bl_label = '도로·교량·연결점 삭제'
    bl_description = '선택한 도로·교량·연결점 모듈을 안전하게 삭제하고 관련 교차로·지형을 깔끔히 원복합니다 (Ctrl+Z 복구 가능)'
    bl_options = {'REGISTER', 'UNDO'}

    target_kind: EnumProperty(
        name='삭제 대상 종류',
        items=[
            ('AUTO', '자동 감지', '현재 선택된 도로·교량·연결점 모듈을 감지해 삭제합니다'),
            ('ROAD', '도로', '선택한 도로를 삭제합니다'),
            ('BRIDGE', '교량', '선택한 교량을 삭제합니다'),
            ('HUB', '연결점 모듈', '선택한 연결점 모듈을 삭제합니다'),
        ],
        default='AUTO',
        options={'SKIP_SAVE'},
    )
    target_id: StringProperty(default='', options={'SKIP_SAVE'})

    def execute(self, context):
        from building_creator.application.commands.connection_hubs import propose_remove_entity
        from building_creator.blender.adapters.city import load_city
        from building_creator.blender.adapters.environment import load_environment, load_environment_plan

        scene = context.scene
        s = scene.bc_environment
        env = load_environment(scene)
        city = load_city(scene)
        if env is None or env.read_only:
            self.report({'WARNING'}, '편집 가능한 환경 문서가 필요합니다.')
            return {'CANCELLED'}

        kind = self.target_kind
        eid = self.target_id.strip()

        # Infer from active object semantic if AUTO or missing ID
        if kind == 'AUTO' or not eid:
            obj = getattr(context, 'active_object', None)
            plan = load_environment_plan(scene)
            if obj is not None and plan is not None:
                cid = obj.get('bc_environment_component')
                if cid and cid in plan.component_index:
                    sem = plan.component_index[cid].component.get('semantic', '')
                    if sem.startswith('road:') and kind in ('AUTO', 'ROAD'):
                        kind, eid = 'ROAD', sem.split(':', 1)[1]
                    elif sem.startswith('bridge:') and kind in ('AUTO', 'BRIDGE'):
                        parts = sem.split(':')
                        if len(parts) >= 2:
                            kind, eid = 'BRIDGE', parts[1]
                    elif sem.startswith('hub:') and kind in ('AUTO', 'HUB'):
                        kind, eid = 'HUB', sem.split(':', 1)[1]

        if not eid:
            if kind == 'ROAD':
                eid = s.road_selection_id
            elif kind == 'BRIDGE':
                eid = s.bridge_id
            elif kind == 'HUB':
                eid = s.hub_selection_id

        if kind == 'AUTO' or not eid or eid == 'NONE':
            self.report({'WARNING'}, '삭제할 도로·교량·연결점 모듈을 먼저 선택하세요.')
            return {'CANCELLED'}

        try:
            from building_creator.application.commands.connection_hubs import released_ends, settle_hubs

            released = released_ends(env, kind, eid) if kind in ('ROAD', 'BRIDGE') else []
            res = propose_remove_entity(env, city, kind, eid, prune_orphan_hubs=True)
            label_map = {'ROAD': '도로', 'BRIDGE': '교량', 'HUB': '연결점 모듈'}
            pruned = len(res.get('pruned_hub_ids', ()))
            extra = f' · 빈 연결점 {pruned}개 함께 정리' if pruned else ''
            msg = f'{label_map.get(kind, kind)}({eid[-6:]}) 삭제 완료{extra} (Ctrl+Z로 복구 가능)'
            final = res['environment']
            if kind in ('ROAD', 'BRIDGE'):
                # The joints it was part of read their branches again: a road cut back for it
                # runs to its drawn end again.
                try:
                    final = settle_hubs(final, city, released)
                except ValueError:
                    final = res['environment']
            commit_environment_document(scene, final, city, message=msg)
            if kind == 'ROAD' and s.road_selection_id == eid:
                s.road_selection_id = ''
            elif kind == 'BRIDGE' and s.bridge_id == eid:
                s.bridge_id = ''
            elif kind == 'HUB' and s.hub_selection_id == eid:
                s.hub_selection_id = ''
            self.report({'INFO'}, msg)
            return {'FINISHED'}
        except Exception as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}


CLASSES = (
    BC_OT_connection_hub_edit,
    BC_OT_confirm_connection_action,
    BC_OT_bridge_convert_kind,
    BC_OT_delete_infra_entity,
)
