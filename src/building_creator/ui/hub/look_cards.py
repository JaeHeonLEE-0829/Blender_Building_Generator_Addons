"""Stage 3 finishing studio (lighting, compositing, export) and Expert popover.

Consumes immutable `SelectionContext` and `DraftStatus` contracts without
mutating authoritative scene or Blueprint documents during `draw()`.
"""
from __future__ import annotations

import bpy
from building_creator.ui.hub.contracts import DraftStatus, SelectionContext


def _viewport_shows_scene_lighting(context) -> tuple[bool, bool]:
    """Return `(has_shading_view, uses_scene_world_and_lights)`."""
    space = getattr(context, 'space_data', None)
    if space is None and getattr(context, 'area', None) and context.area.type == 'VIEW_3D':
        space = context.area.spaces.active
    shading = getattr(space, 'shading', None)
    if shading is None:
        return False, True
    kind = shading.type
    if kind == 'RENDERED':
        world_on = bool(getattr(shading, 'use_scene_world_render', True))
        lights_on = bool(getattr(shading, 'use_scene_lights_render', True))
        return True, (world_on and lights_on)
    if kind == 'MATERIAL':
        return True, bool(shading.use_scene_world and shading.use_scene_lights)
    return True, False


def _draw_lighting_box(layout, context, settings, ko: bool) -> None:
    from building_creator.blender.adapters.scene_look import load_look
    from building_creator.blender.look_runtime import _drafts as look_drafts
    from building_creator.operators.jobs import generation_running

    scene = context.scene
    env_s = scene.bc_environment
    other_busy = generation_running(exclude_look=True)
    any_busy = generation_running()
    active_draft = look_drafts.get(scene.as_pointer())
    doc = load_look(scene)
    compositing_locked = bool(doc and not doc.read_only and doc.data.get('compositing', {}).get('enabled'))

    box = layout.box()
    box.label(
        text='시간대와 하늘 조명 (원클릭 무드)' if ko else 'Time of Day & Sky Lighting',
        icon='LIGHT_SUN',
    )

    mood_row = box.row(align=True)
    mood_row.scale_y = 1.3
    mood_row.enabled = not any_busy and not compositing_locked
    mood_row.operator('building_creator.scene_look', text='낮' if ko else 'Day', icon='LIGHT_SUN').preset = 'DAY'
    mood_row.operator('building_creator.scene_look', text='밤' if ko else 'Night', icon='WORLD').preset = 'NIGHT'
    mood_row.operator('building_creator.scene_look', text='HDRI' if ko else 'HDRI', icon='IMAGE_DATA').preset = 'HDRI'

    sub_row = box.row(align=True)
    sub_row.enabled = not other_busy
    sub_row.operator(
        'building_creator.preset_browser',
        text='조명 프리셋' if ko else 'Light Presets',
        icon='ASSET_MANAGER',
    ).mode = 'LIGHT'
    restore_sub = sub_row.row(align=True)
    restore_sub.enabled = not any_busy and not compositing_locked
    restore_sub.operator(
        'building_creator.scene_look',
        text='이전 조명 복원' if ko else 'Restore',
        icon='LOOP_BACK',
    ).preset = 'RESTORE'

    if compositing_locked:
        box.label(
            text='합성이 적용된 상태입니다. 조명을 바꾸려면 아래에서 원래 컴포지터를 먼저 복원하세요.'
            if ko else 'Restore original compositor below before switching lighting.',
            icon='INFO',
        )

    has_view, uses_scene_light = _viewport_shows_scene_lighting(context)
    if has_view and not uses_scene_light:
        vbox = box.box()
        vbox.label(
            text='현재 뷰포트가 기본 스튜디오 조명으로 표시 중입니다.'
            if ko else 'Viewport is currently showing Studio lighting.',
            icon='INFO',
        )
        vrow = vbox.row()
        vrow.scale_y = 1.2
        vrow.enabled = not other_busy
        vrow.operator(
            'building_creator.scene_look_controls',
            text='뷰포트에서 실제 조명 바로 켜기' if ko else 'Turn on real scene lighting in viewport',
            icon='HIDE_OFF',
        ).action = 'VIEW'

    if active_draft:
        dbox = box.box()
        dbox.label(
            text='조명 미리보기 활성 중 · 마음에 들면 확정하세요' if ko else 'Lighting preview active · Confirm to save',
            icon='WORLD',
        )
        drow = dbox.row(align=True)
        drow.scale_y = 1.2
        drow.enabled = not other_busy
        drow.operator('building_creator.scene_look_confirm', text='조명 확정' if ko else 'Confirm', icon='CHECKMARK')
        drow.operator('building_creator.scene_look_controls', text='취소' if ko else 'Cancel', icon='X').action = 'CANCEL'

    tune_toggle = box.row()
    tune_open = bool(settings.show_detail_props or active_draft or env_s.look_preset_path)
    tune_toggle.prop(
        settings,
        'show_detail_props',
        text=('태양 각도 · 하늘 밝기 미세 조절 접기' if settings.show_detail_props else '태양 각도 · 하늘 밝기 미세 조절 펼치기')
        if ko else ('Hide fine lighting controls' if settings.show_detail_props else 'Fine-tune sun & sky lighting'),
        icon='DISCLOSURE_TRI_DOWN' if tune_open else 'DISCLOSURE_TRI_RIGHT',
        emboss=False,
    )
    if tune_open:
        tcol = box.column(align=True)
        tcol.enabled = not other_busy
        read_row = tcol.row(align=True)
        read_row.operator('building_creator.scene_look_controls', text='현재 값 읽기' if ko else 'Read current').action = 'LOAD'
        read_row.operator('building_creator.scene_look_controls', text='모드 기본값 읽기' if ko else 'Read mode preset').action = 'PRESET'

        pgrid = tcol.column(align=True)
        pgrid.use_property_split = True
        pgrid.use_property_decorate = False
        pgrid.prop(env_s, 'look_mode')
        if env_s.look_mode != 'RESTORE':
            if env_s.look_mode == 'HDRI':
                pgrid.prop(env_s, 'look_hdri')
                pgrid.prop(env_s, 'look_accept_source')
                pgrid.prop(env_s, 'look_rotation')
            elif env_s.look_mode == 'COLOR':
                pgrid.prop(env_s, 'look_color')
            pgrid.prop(env_s, 'look_strength')
            pgrid.prop(env_s, 'look_sun_enabled')
            sun_col = pgrid.column(align=True)
            sun_col.enabled = env_s.look_sun_enabled
            sun_col.prop(env_s, 'look_sun_energy')
            sun_col.prop(env_s, 'look_sun_angle')
            sun_col.prop(env_s, 'look_sun_rotation')

        act_row = tcol.row(align=True)
        act_row.operator(
            'building_creator.live_commit',
            text='조명 설정 바로 적용' if ko else 'Apply lighting',
            icon='WORLD',
        ).domain = 'LOOK'
        rest_row = act_row.row(align=True)
        rest_row.enabled = not any_busy and not compositing_locked
        rest_row.operator(
            'building_creator.scene_look',
            text='이전 조명 복원' if ko else 'Restore previous',
            icon='LOOP_BACK',
        ).preset = 'RESTORE'

        save_row = tcol.row(align=True)
        save_row.prop(env_s, 'look_preset_name', text='')
        save_btn = save_row.row(align=True)
        save_btn.enabled = not active_draft and bool(doc and not doc.read_only and doc.data.get('active', True))
        save_btn.operator('building_creator.lighting_preset_save', text='내 조명으로 저장' if ko else 'Save preset', icon='PRESET')


def _draw_compositing_box(layout, context, settings, ko: bool) -> None:
    from building_creator.blender import compositor_runtime as flow
    from building_creator.blender.adapters.scene_look import load_look
    from building_creator.blender.property_groups.compositing import settings as compositor_settings

    scene = context.scene
    capture_entry = flow._captures.get(scene.as_pointer())
    running = bool(capture_entry and capture_entry.get('refs') is None)
    comp_draft = flow._drafts.get(scene.as_pointer())
    doc = load_look(scene)
    comp_saved_active = bool(doc and not doc.read_only and doc.data.get('compositing', {}).get('enabled'))

    box = layout.box()
    box.label(
        text='분위기 합성 · 외곽선 · 안개 (선택 사항)' if ko else 'Mood Compositing · Outline · Fog (Optional)',
        icon='RENDER_STILL',
    )

    try:
        comp_s = compositor_settings(scene)
    except AttributeError:
        comp_s = None

    body = box.column()
    body.enabled = not running

    cap_mode = comp_s.capture_mode if comp_s is not None else 'FRAME'
    cap_row = body.row()
    cap_row.scale_y = 1.25
    cap_row.operator(
        'building_creator.compositor_capture',
        text=(
            '프레임 범위 분리 캡처' if cap_mode == 'RANGE'
            else ('현재 카메라 화면 캡처해 효과 입히기' if ko else 'Capture camera view & apply effects')
        ),
        icon='RENDER_ANIMATION' if cap_mode == 'RANGE' else 'RENDER_STILL',
    )

    if comp_s is None:
        init_row = body.row(align=True)
        init_row.operator('building_creator.compositor_controls', text='프리셋 읽기' if ko else 'Load preset', icon='IMPORT').action = 'PRESET'
        init_row.operator('building_creator.compositor_controls', text='저장된 효과 읽기' if ko else 'Load saved', icon='LOOP_BACK').action = 'LOAD'
        return

    preset_row = body.row(align=True)
    preset_row.prop(comp_s, 'preset', text='')
    preset_row.operator(
        'building_creator.compositor_controls',
        text='프리셋 읽기' if ko else 'Load preset',
        icon='IMPORT',
    ).action = 'PRESET'
    preset_row.operator(
        'building_creator.compositor_controls',
        text='',
        icon='LOOP_BACK',
    ).action = 'LOAD'

    scope_row = body.row(align=True)
    scope_row.prop_enum(comp_s, 'scope', 'GLOBAL', text='전체 화면' if ko else 'Whole screen')
    scope_row.prop_enum(comp_s, 'scope', 'BACKGROUND', text='배경만' if ko else 'Background')
    scope_row.prop_enum(comp_s, 'scope', 'VFX', text='VFX 발광' if ko else 'VFX glow')

    if comp_s.scope != 'VFX':
        eff_grid = body.grid_flow(row_major=True, columns=5, even_columns=True, align=True)
        for key, ko_lbl, en_lbl in (
            ('color', '색감', 'Color'),
            ('fog', '안개', 'Fog'),
            ('outline', '만화 외곽선', 'Outline'),
            ('paint', '회화 터치', 'Paint'),
            ('glow', '빛 번짐', 'Glow'),
        ):
            eff_grid.prop_enum(comp_s, 'effect', key, text=ko_lbl if ko else en_lbl)

    target_fx = comp_s.vfx if comp_s.scope == 'VFX' else comp_s.background if comp_s.scope == 'BACKGROUND' else comp_s.whole
    effect_key = 'glow' if comp_s.scope == 'VFX' else comp_s.effect
    fx_box = body.box()
    fx_col = fx_box.column(align=True)
    fx_col.use_property_split = True
    fx_col.use_property_decorate = False

    if effect_key == 'color':
        for field in ('ev', 'temperature', 'contrast', 'saturation'):
            fx_col.prop(target_fx, field)
        if settings.show_detail_props:
            for field in ('tint', 'shadows', 'highlights'):
                fx_col.prop(target_fx, field)
    else:
        fx_col.prop(target_fx, effect_key + '_enabled')
        if getattr(target_fx, effect_key + '_enabled'):
            primary_keys = {
                'fog': ('start', 'end', 'density', 'color', 'sky'),
                'outline': ('thickness', 'strength', 'color', 'depth', 'normal'),
                'paint': ('radius', 'sharpness', 'mix'),
                'glow': ('threshold', 'size', 'strength', 'color'),
            }[effect_key]
            detail_keys = {
                'fog': (),
                'outline': ('depth_scale', 'normal_scale', 'fade_start', 'fade_end'),
                'paint': ('anisotropic', 'uniformity', 'eccentricity'),
                'glow': ('smoothness',),
            }[effect_key]
            for suffix in primary_keys:
                fx_col.prop(target_fx, effect_key + '_' + suffix)
            if settings.show_detail_props:
                for suffix in detail_keys:
                    fx_col.prop(target_fx, effect_key + '_' + suffix)

    external = flow.external_glow(scene)
    if external and (comp_s.vfx.glow_enabled or comp_s.background.glow_enabled or comp_s.whole.glow_enabled):
        body.label(
            text='기존·추가 발광 동시 적용 · 중복 번짐 확인' if ko else 'External and added glow are both enabled.',
            icon='ERROR',
        )

    act_row = body.row(align=True)
    act_row.operator(
        'building_creator.compositor_controls',
        text='변경 미리보기' if ko else 'Preview changes',
        icon='HIDE_OFF',
    ).action = 'PREVIEW'

    has_controls_draft = bool(capture_entry or (comp_draft and comp_draft.get('kind') == 'CONTROLS'))
    confirm_sub = act_row.row(align=True)
    confirm_sub.enabled = has_controls_draft
    confirm_sub.operator(
        'building_creator.compositor_publish',
        text='확정' if ko else 'Confirm',
        icon='CHECKMARK',
    ).action = 'CONFIRM'

    if has_controls_draft or (comp_draft and comp_draft.get('kind') == 'FRAME'):
        act_row.operator(
            'building_creator.compositor_controls',
            text='취소' if ko else 'Cancel',
            icon='X',
        ).action = 'CANCEL'

    if comp_saved_active or scene.get('bc_compositor_original_set'):
        restore_row = body.row(align=True)
        restore_row.operator(
            'building_creator.compositor_publish',
            text='원래 컴포지터 복원' if ko else 'Restore original compositor',
            icon='LOOP_BACK',
        ).action = 'RESTORE'
        if scene.as_pointer() in flow._drafts or scene.get('bc_compositor_original_set'):
            restore_row.operator(
                'building_creator.compositor_controls',
                text='출력 PNG 확인' if ko else 'View output PNG',
                icon='IMAGE_DATA',
            ).action = 'PNG_VIEW'

    adv_row = body.row()
    adv_row.prop(
        settings,
        'show_detail_props',
        text=(
            '고급 캡처 설정 접기 (VFX 분리·프레임 범위·EV 응답)'
            if settings.show_detail_props else
            '고급 캡처 설정 펼치기 (VFX 분리·프레임 범위·EV 응답)'
        ) if ko else (
            'Hide advanced capture & EV settings' if settings.show_detail_props else 'Advanced capture, frame range & EV response'
        ),
        icon='DISCLOSURE_TRI_DOWN' if settings.show_detail_props else 'DISCLOSURE_TRI_RIGHT',
        emboss=False,
    )
    if settings.show_detail_props:
        adv_box = body.box()
        adv_col = adv_box.column(align=True)
        adv_col.use_property_split = True
        adv_col.use_property_decorate = False
        adv_col.prop(comp_s, 'vfx_collection')
        adv_col.prop_search(comp_s, 'layer', scene, 'view_layers')
        adv_col.prop(scene.render, 'engine', text='원본 렌더 엔진' if ko else 'Render engine')
        ev_row = adv_box.row(align=True)
        ev_row.prop(scene.view_settings, 'exposure', text='원본 출력 EV' if ko else 'Exposure EV')
        ev_row.prop(scene.view_settings, 'gamma', text='감마' if ko else 'Gamma')
        adv_col2 = adv_box.column(align=True)
        adv_col2.use_property_split = True
        adv_col2.use_property_decorate = False
        adv_col2.prop(comp_s, 'isolated_output')
        adv_col2.prop(comp_s, 'capture_mode')
        if comp_s.capture_mode == 'RANGE':
            rrow = adv_box.row(align=True)
            rrow.prop(comp_s, 'frame_start')
            rrow.prop(comp_s, 'frame_end')
            rrow.prop(comp_s, 'frame_step')
        adv_box.prop(comp_s, 'background_response')
        if comp_s.background_response:
            adv_box.prop(comp_s, 'background_response_ev')
            if comp_s.capture_mode == 'RANGE':
                adv_box.label(text='배경 응답을 끄거나 현재 프레임을 선택하세요.', icon='ERROR')
            if scene.render.engine != 'BLENDER_EEVEE':
                adv_box.label(text='배경 응답 측정은 EEVEE 엔진에서만 지원됩니다.', icon='ERROR')
            if comp_s.background_response_ev == 0.0:
                adv_box.label(text='측정할 배경 EV는 0 이외의 값으로 지정하세요.', icon='ERROR')
        if scene.as_pointer() in flow._drafts or scene.get('bc_compositor_original_set'):
            adv_box.prop(comp_s, 'preview_scale', slider=True)
            adv_box.operator(
                'building_creator.compositor_export',
                text='현재 합성 해상도 미리보기' if ko else 'Render scaled preview',
            ).scaled_preview = True
        if comp_saved_active and not capture_entry:
            from building_creator.core.compositor_sequence import is_sequence
            if is_sequence(doc.data['compositing']):
                adv_box.prop(comp_s, 'preview_frame')
                adv_box.operator(
                    'building_creator.compositor_controls',
                    text='캡처한 결과 프레임 미리보기' if ko else 'Preview sequence frame',
                ).action = 'FRAME'
                adv_box.prop(comp_s, 'output_directory')
                adv_box.operator('building_creator.compositor_export', icon='RENDER_ANIMATION')

    if comp_s.message:
        for line in comp_s.message.splitlines()[:2]:
            box.label(text=line[:110], icon='INFO')


def _draw_export_box(layout, context, selection: SelectionContext | None, ko: bool) -> None:
    from building_creator.blender.adapters.execution import load_blueprint
    from building_creator.blender.display_environment import load_environment
    from building_creator.operators.building import selected_id
    from building_creator.operators.jobs import generation_running

    scene = context.scene
    busy = generation_running()
    bid = ''
    if selection is not None:
        bid = selection.ids.get('building_id') or selection.ids.get('design_id') or ''
    bid = bid or selected_id(context) or ''
    has_building = bool(bid and load_blueprint(bid) is not None)

    env_doc = load_environment(scene)
    villages = env_doc.data.get('villages', {}) if (env_doc and not env_doc.read_only) else {}
    env_s = scene.bc_environment

    box = layout.box()
    box.label(
        text='저장 및 내보내기' if ko else 'Save & Export',
        icon='EXPORT',
    )

    if has_building:
        b_row = box.row()
        b_row.scale_y = 1.25
        b_row.enabled = not busy
        b_row.operator(
            'building_creator.export',
            text='GLB / FBX / Blend 파일로 내보내기' if ko else 'Export as GLB / FBX / Blend',
            icon='EXPORT',
        )
    else:
        box.label(
            text='뷰포트에서 건물을 선택하면 GLB / FBX / Blend 내보내기가 열립니다.'
            if ko else 'Select a building in the viewport to export GLB / FBX / Blend.',
            icon='INFO',
        )

    if villages:
        if len(villages) > 1 or env_s.village not in villages:
            box.prop(env_s, 'village', text='저장할 마을' if ko else 'Target village')
        target_vid = env_s.village if env_s.village in villages else (next(iter(villages)) if len(villages) == 1 else '')
        v_row = box.row()
        v_row.scale_y = 1.2
        v_row.enabled = not busy and bool(target_vid)
        v_op = v_row.operator(
            'building_creator.village',
            text='마을 설계 파일로 저장' if ko else 'Save village design file',
            icon='FILE_FOLDER',
        )
        v_op.action = 'SAVE'
        if target_vid:
            v_op.village_id = target_vid

    perf_row = box.row()
    perf_row.enabled = has_building
    perf_row.operator(
        'building_creator.inspect',
        text='메시·성능 예산 확인' if ko else 'Check mesh & performance budget',
        icon='VIEWZOOM',
    ).kind = 'PERFORMANCE'


def draw_look_export_card(
    layout,
    context,
    selection: SelectionContext | None = None,
    draft: DraftStatus | None = None,
) -> None:
    """Render the 3-box Stage 3 finishing studio (`3 · 조명·완성`)."""
    scene = context.scene
    settings = scene.bc_settings
    ko = settings.language == 'KO'

    if scene.get('bc_preview'):
        banner = layout.box()
        banner.label(
            text='미리보기 장면 (읽기 전용) · 편집 장면으로 돌아간 뒤 조명을 설정하세요.'
            if ko else 'Preview scene (read-only) · return to authoring scene first.',
            icon='INFO',
        )
        banner.operator(
            'building_creator.action',
            text='편집 장면으로 돌아가기' if ko else 'Return to authoring scene',
            icon='LOOP_BACK',
        ).action = 'RETURN_SOURCE'
        return

    _draw_lighting_box(layout, context, settings, ko)
    _draw_compositing_box(layout, context, settings, ko)
    _draw_export_box(layout, context, selection, ko)


class BC_PT_hub_expert(bpy.types.Panel):
    """Header/popover utility menu for switching UI mode, diagnostics, and packs."""
    bl_idname = 'BC_PT_hub_expert'
    bl_label = '전문가 및 에셋 도구'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'HEADER'
    bl_ui_units_x = 18

    def draw(self, context):
        from building_creator.blender import runtime

        layout = self.layout
        scene = context.scene
        settings = scene.bc_settings
        ko = settings.language == 'KO'

        mode_box = layout.box()
        mode_box.label(
            text='화면 구성 및 언어 설정' if ko else 'Layout Mode & Language',
            icon='PREFERENCES',
        )
        mode_col = mode_box.column(align=True)
        mode_col.prop(settings, 'ui_mode', expand=True)
        lang_row = mode_box.row(align=True)
        lang_row.prop(settings, 'language', expand=True)

        util_box = layout.box()
        util_box.label(
            text='장면 도구 및 작업 기록' if ko else 'Scene Tools & History',
            icon='TOOL_SETTINGS',
        )
        util_box.prop(
            settings,
            'overlay',
            text='의미 정보 오버레이 표시 (Semantic Overlays)' if ko else 'Semantic overlays',
        )

        diag = runtime.diagnostics()
        status = diag.status
        counts = status['counts']
        warnings = counts['WARNING']
        errors = counts['ERROR'] + counts['CRITICAL']

        hist_label = '작업 기록 열기' if ko else 'Task History'
        if warnings or errors:
            hist_label += f' · {warnings} / ! {errors}'
        hist_op = util_box.operator('building_creator.task_history', text=hist_label, icon='TEXT')
        hist_op.alerts_only = bool(warnings or errors)

        util_box.operator(
            'building_creator.clear_scene',
            text='현재 장면 관리 건물 초기화' if ko else 'Clear generated buildings in scene',
            icon='TRASH',
        )

        diag_box = layout.box()
        diag_box.label(
            text=(
                f"진단 상태: {status['health']} · 경고 {warnings} / 오류 {errors}"
                if ko else f"Health: {status['health']} · Warnings {warnings} / Errors {errors}"
            ),
            icon='CHECKMARK' if status['health'] == 'OK' else 'ERROR',
        )
        drow = diag_box.row(align=True)
        drow.operator(
            'building_creator.action',
            text='무결성 검사' if ko else 'Health check',
            icon='CHECKMARK',
        ).action = 'HEALTH'
        drow.operator(
            'building_creator.action',
            text='리포트 복사' if ko else 'Copy report',
            icon='COPYDOWN',
        ).action = 'REPORT'
        diag_box.operator(
            'building_creator.export_bundle',
            text='진단 번들(.zip) 내보내기' if ko else 'Export diagnostic bundle (.zip)',
            icon='EXPORT',
        )

        pack_box = layout.box()
        pack_box.label(
            text='선언형 데이터 팩 (Data Pack)' if ko else 'Declarative Data Pack',
            icon='FILE_FOLDER',
        )
        pack_box.prop(settings, 'pack_directory', text='')
        prow = pack_box.row(align=True)
        prow.operator(
            'building_creator.action',
            text='데이터 팩 로드' if ko else 'Load data pack',
            icon='IMPORT',
        ).action = 'LOAD_PACK'
        if settings.pack_id:
            prow.operator(
                'building_creator.action',
                text='해제' if ko else 'Unload',
                icon='X',
            ).action = 'UNLOAD_PACK'
            pack_box.label(text=f"ID: {settings.pack_id}")

        asset_box = layout.box()
        asset_box.label(
            text='사용자 에셋 · 공간 계약 검사' if ko else 'Custom Asset Spatial Inspection',
            icon='ASSET_MANAGER',
        )
        asset_box.label(
            text='소품·대문·전신주의 앵커·포트·여유 정밀 검사는'
            if ko else 'For full anchor/port/clearance spatial inspection,',
        )
        asset_box.label(
            text='[전문가 전체 패널]의 "사용자 에셋 · 공간 검사"에서 진행하세요.'
            if ko else 'switch to Classic panels and open Asset Spatial Inspection.',
        )
        if settings.ui_mode != 'CLASSIC':
            asset_box.prop_enum(
                settings,
                'ui_mode',
                'CLASSIC',
                text='전문가 전체 패널 (24개 펼치기)로 전환' if ko else 'Switch to Classic Expert Panels',
                icon='PREFERENCES',
            )


CLASSES = (BC_PT_hub_expert,)
