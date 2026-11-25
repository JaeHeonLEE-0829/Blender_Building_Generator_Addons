"""Single unified Guided Hub panel (`BC_PT_hub`) for Coarse-to-Fine authoring."""
from __future__ import annotations

import bpy
from building_creator.blender import display_environment as disp_env
from building_creator.ui.hub.contracts import wrap_text as wrap


def _invoke_configured_operator(layout, op_idname: str, kwargs: dict, text: str, icon: str = 'NONE'):
    op = layout.operator(op_idname, text=text, icon=icon)
    for key, value in (kwargs or {}).items():
        if hasattr(op, key):
            setattr(op, key, value)
    return op


def _draw_compact_task_bar(layout, context, ko: bool) -> bool:
    """Draw task progress only when a job is active or alerts exist; return True if running."""
    from building_creator.blender import runtime
    from building_creator.operators.jobs import generation_running
    from building_creator.ui.panels.tasks import draw_summary

    running = generation_running()
    counts = runtime.diagnostics().status['counts']
    has_alerts = (counts['WARNING'] + counts['ERROR'] + counts['CRITICAL']) > 0
    recent = runtime.monitor.recent()
    active_task = bool(recent and recent[0]['state'] in ('RUNNING', 'CANCELLING'))
    if running or active_task or has_alerts:
        draw_summary(layout, context)
    return running


def _draw_draft_banner(layout, context, draft, ko: bool, width: int) -> None:
    box = layout.box()
    title = draft.title_ko if ko else (draft.title_en or draft.title_ko)
    header = box.row(align=True)
    if draft.blocked:
        header.label(
            text=('확인 필요 · ' if ko else 'Blocked · ') + title,
            icon='ERROR',
        )
    else:
        header.label(
            text=('미리보기 준비 완료 · ' if ko else 'Preview ready · ') + title,
            icon='CHECKMARK',
        )

    reason = draft.friendly_reason_ko if ko else (draft.friendly_reason_en or draft.friendly_reason_ko)
    if reason:
        wrap(box, reason, width)
    elif not draft.blocked:
        wrap(
            box,
            '뷰포트의 주황색 미리보기를 확인한 뒤 아래 버튼으로 확정하세요.' if ko
            else 'Review the orange preview in the viewport, then confirm below.',
            width,
        )

    for fix in draft.smart_fixes:
        fix_row = box.row(align=True)
        fix_row.scale_y = 1.15
        op = fix_row.operator(
            'building_creator.smart_fix',
            text=fix.label_ko if ko else (fix.label_en or fix.label_ko),
            icon=fix.icon or 'TOOL_SETTINGS',
        )
        op.fix_id = fix.fix_id
        op.target_id = fix.target_id

    if draft.apply_operator or draft.cancel_operator:
        actions = box.row(align=True)
        actions.scale_y = 1.3
        if draft.apply_operator:
            apply_sub = actions.row(align=True)
            apply_sub.enabled = not draft.blocked
            _invoke_configured_operator(
                apply_sub,
                draft.apply_operator,
                draft.apply_kwargs,
                '변경 확정' if ko else 'Confirm',
                icon='CHECKMARK',
            )
        if draft.cancel_operator:
            _invoke_configured_operator(
                actions,
                draft.cancel_operator,
                draft.cancel_kwargs,
                '취소' if ko else 'Cancel',
                icon='X',
            )


def _draw_breadcrumbs_and_intent(layout, context, selection, draft, ko: bool, width: int) -> None:
    if selection.breadcrumbs and selection.kind != 'EMPTY_SCENE':
        crumb_row = layout.row(align=True)
        total = len(selection.breadcrumbs)
        for idx, crumb in enumerate(selection.breadcrumbs):
            label = crumb.label_ko if ko else (crumb.label_en or crumb.label_ko)
            is_last = idx == total - 1
            if crumb.target_action and not is_last:
                op = crumb_row.operator(
                    'building_creator.hub_navigate',
                    text=label,
                    icon=crumb.icon or 'NONE',
                    emboss=True,
                )
                op.action = crumb.target_action
                op.target_id = crumb.target_id
                op.stage = ''
                crumb_row.label(text='›')
            else:
                crumb_row.label(text=label, icon=crumb.icon or 'NONE')

    if selection.kind != 'EMPTY_SCENE':
        intent_box = layout.box()
        title = selection.title_ko if ko else (selection.title_en or selection.title_ko)
        subtitle = selection.subtitle_ko if ko else (selection.subtitle_en or selection.subtitle_ko)
        intent_box.label(text=title, icon=selection.icon or 'OBJECT_DATA')
        if subtitle:
            wrap(intent_box, subtitle, width)
        if not draft.active and selection.smart_fixes:
            for fix in selection.smart_fixes:
                fix_row = intent_box.row(align=True)
                op = fix_row.operator(
                    'building_creator.smart_fix',
                    text=fix.label_ko if ko else (fix.label_en or fix.label_ko),
                    icon=fix.icon or 'TOOL_SETTINGS',
                )
                op.fix_id = fix.fix_id
                op.target_id = fix.target_id


class BC_PT_hub(bpy.types.Panel):
    bl_label = 'Building Creator · 배경 스튜디오'
    bl_idname = 'BC_PT_hub'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Building Creator'
    bl_order = -100

    @classmethod
    def poll(cls, context):
        return context.region is not None and context.region.type == 'UI'

    def draw_header_preset(self, context):
        scene = getattr(context, 'scene', None)
        settings = getattr(scene, 'bc_settings', None) if scene is not None else None
        if settings is None:
            return
        row = self.layout.row(align=True)
        if hasattr(settings, 'live_update'):
            row.prop(
                settings,
                'live_update',
                text='',
                icon='AUTO' if settings.live_update else 'PAUSE',
            )
        if getattr(bpy.types, 'BC_PT_hub_expert', None) is not None:
            row.popover(panel='BC_PT_hub_expert', text='', icon='PREFERENCES')

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        settings = scene.bc_settings
        ko = settings.language == 'KO'
        width = context.region.width if context.region else 280

        if settings.ui_mode == 'CLASSIC':
            banner = layout.box()
            banner.label(
                text='전문가 전체 패널 모드 사용 중' if ko else 'Classic multi-panel mode active',
                icon='PREFERENCES',
            )
            wrap(
                banner,
                '아래에 기존 24개 세부 패널이 모두 펼쳐져 있습니다. 단계별 클릭 가이드로 돌아가려면 아래 버튼을 누르세요.'
                if ko else 'All 24 detailed panels are shown below. Switch back to Guided Hub anytime.',
                width,
            )
            banner.prop(settings, 'ui_mode', expand=True)
            return

        if _draw_compact_task_bar(layout, context, ko):
            return

        if scene.get('bc_preview'):
            preview_box = layout.box()
            preview_box.label(
                text='임시 미리보기 장면 (읽기 전용)' if ko else 'Temporary preview scene (read-only)',
                icon='SCENE_DATA',
            )
            ret = preview_box.row()
            ret.scale_y = 1.25
            ret.operator(
                'building_creator.action',
                text='편집 장면으로 돌아가기' if ko else 'Return to authoring scene',
                icon='LOOP_BACK',
            ).action = 'RETURN_SOURCE'
            return

        env_state = disp_env.state(scene)
        if env_state.status == 'PENDING':
            layout.label(
                text='환경 데이터 준비 중…' if ko else 'Loading environment view…',
                icon='TIME',
            )
            return
        if env_state.status == 'ERROR':
            err_box = layout.box()
            err_box.label(
                text='환경 문서 오류 · 편집 보호됨' if ko else 'Environment document error',
                icon='ERROR',
            )
            if env_state.error:
                wrap(err_box, env_state.error, width)
            return

        token = disp_env._scope.set((scene.as_pointer(), env_state.view))
        try:
            from building_creator.blender.selection_intent import active_draft_status, classify_selection
            from building_creator.ui.hub.building_cards import draw_building_card
            from building_creator.ui.hub.look_cards import draw_look_export_card
            from building_creator.ui.hub.start_deck import draw_start_deck
            from building_creator.ui.hub.world_cards import draw_world_card

            selection = classify_selection(context)
            draft = active_draft_status(context)

            top = layout.row(align=True)
            top.scale_y = 1.15
            top.prop(settings, 'hub_stage', expand=True)

            from building_creator.blender.live_apply import is_preview_suppressed
            if draft.active and (draft.blocked or not is_preview_suppressed(scene)):
                _draw_draft_banner(layout, context, draft, ko, width)

            if selection.kind == 'EMPTY_SCENE' or settings.hub_stage == 'BIG_PICTURE':
                draw_start_deck(layout, context, selection, draft)
                return

            if settings.hub_stage == 'LOOK_EXPORT':
                draw_look_export_card(layout, context, selection, draft)
                return

            _draw_breadcrumbs_and_intent(layout, context, selection, draft, ko, width)

            if selection.kind in ('CITY_BUILDING', 'STANDALONE_BUILDING', 'BUILDING_PART'):
                draw_building_card(layout, context, selection, draft)
            else:
                draw_world_card(layout, context, selection, draft)
        finally:
            disp_env._scope.reset(token)


CLASSES = (BC_PT_hub,)
