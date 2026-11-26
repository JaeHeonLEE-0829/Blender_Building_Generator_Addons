"""Stage 2 ('2 · 클릭 편집') context-aware cards for all non-building world domains.

Every card surfaces intuitive visual actions and primary sliders first, keeping
secondary numeric parameters tucked inside `bc_settings.show_detail_props`.
No Blender properties or authoritative documents are mutated during draw().
"""
from __future__ import annotations

from building_creator.blender.display_environment import load_environment
from building_creator.ui.hub.contracts import DraftStatus, SelectionContext, wrap_text


def _draw_detail_toggle(layout, settings, ko: bool) -> bool:
    open_flag = bool(settings.show_detail_props)
    label = (
        ('▾ 세부 수치 닫기' if open_flag else '▸ 세부 수치 조절')
        if ko else ('▾ Hide Detailed Controls' if open_flag else '▸ Detailed Controls')
    )
    row = layout.row(align=True)
    row.prop(
        settings,
        'show_detail_props',
        text=label,
        toggle=True,
        icon='TRIA_DOWN' if open_flag else 'TRIA_RIGHT',
    )
    return open_flag


def _draw_bridge_kind_choice(layout, s, ko: bool) -> None:
    """Which bridge the next two clicks place: a footbridge or a road-carrying bridge."""
    layout.label(text='새로 놓을 다리 종류' if ko else 'Next bridge to place', icon='ADD')
    row = layout.row(align=True)
    row.prop(s, 'bridge_draw_kind', expand=True)
    size = layout.row(align=True)
    if s.bridge_draw_kind == 'VEHICLE':
        size.prop(s, 'bridge_draw_vehicle_width', text='차도 폭 (m)' if ko else 'Roadway (m)')
        size.prop(s, 'bridge_draw_vehicle_sidewalk', text='보도 폭 (m)' if ko else 'Sidewalk (m)')
    else:
        size.prop(s, 'bridge_draw_width', text='다리 폭 (m)' if ko else 'Width (m)')


def _draw_bridge_convert(layout, env, s, ko: bool, width: int = 280) -> None:
    """One-click change of the selected bridge's kind, labelled with what it is now."""
    bridge = env.data.get('bridges', {}).get(s.bridge_id) if env is not None else None
    if bridge is None:
        return
    names = {'PEDESTRIAN': ('보행교', 'footbridge'), 'VEHICLE': ('차량교', 'vehicle bridge'), 'ROAD': ('도로교', 'road bridge')}
    now_ko, now_en = names.get(bridge.get('kind'), names['PEDESTRIAN'])
    box = layout.box()
    box.label(
        text=f'선택한 다리: {now_ko} · {s.bridge_id[-6:]}' if ko else f'Selected bridge: {now_en}',
        icon='MOD_BUILD',
    )
    if bridge.get('kind') == 'ROAD':
        box.label(
            text='두 도로 끝에 결합된 도로교는 종류를 바꿀 수 없습니다.' if ko else 'A bound road bridge cannot change kind.',
            icon='INFO',
        )
        return
    target = 'PEDESTRIAN' if bridge.get('kind') == 'VEHICLE' else 'VEHICLE'
    row = box.row(align=True)
    row.scale_y = 1.35
    op = row.operator(
        'building_creator.bridge_convert_kind',
        text=('이 다리를 차량교로 바꾸기' if target == 'VEHICLE' else '이 다리를 보행교로 바꾸기')
        if ko else ('Convert to Vehicle Bridge' if target == 'VEHICLE' else 'Convert to Footbridge'),
        icon='FILE_REFRESH',
    )
    op.kind = target
    op.bridge_id = s.bridge_id
    size = box.row(align=True)
    if target == 'VEHICLE':
        size.prop(s, 'bridge_draw_vehicle_width', text='바꿀 차도 폭 (m)' if ko else 'Roadway (m)')
        size.prop(s, 'bridge_draw_vehicle_sidewalk', text='보도 폭 (m)' if ko else 'Sidewalk (m)')
    else:
        size.prop(s, 'bridge_draw_width', text='바꿀 다리 폭 (m)' if ko else 'Width (m)')
    # What the last change of this bridge did, or why it could not be done.
    noted, _sep, note = s.bridge_convert_note.partition('|')
    if note and noted == s.bridge_id:
        wrap_text(box, note, width)


def _draw_smart_fixes(layout, selection: SelectionContext | None, ko: bool) -> None:
    if selection is None or not selection.smart_fixes:
        return
    fix_box = layout.box()
    fix_box.label(
        text='원클릭 추천 해결' if ko else 'Quick Smart Fixes',
        icon='TOOL_SETTINGS',
    )
    for item in selection.smart_fixes:
        op = fix_box.operator(
            'building_creator.smart_fix',
            text=item.label_ko if ko else item.label_en,
            icon=item.icon or 'TOOL_SETTINGS',
        )
        op.fix_id = item.fix_id
        op.target_id = item.target_id


def _draw_overview_or_terrain(layout, context, env, s, settings, ko: bool) -> None:
    banner = layout.box()
    banner.label(
        text='뷰포트에서 도로·땅(필지)·건물·담장을 직접 클릭하면 그 부분 전용 편집창이 열립니다!'
        if ko else 'Click any road, parcel, building, or fence in View3D to open its editor!',
    )

    brush_box = layout.box()
    brush_box.label(
        text='빠른 브러시 · 배치 도구' if ko else 'Quick Creative Brushes & Placement',
        icon='BRUSH_DATA',
    )

    terrain_col = brush_box.column(align=True)
    terrain_row = terrain_col.row(align=True)
    terrain_row.scale_y = 1.3
    terrain_row.operator(
        'building_creator.environment_brush',
        text='지형 높낮이 브러시 (Shift: 낮추기)' if ko else 'Terrain Height Brush (Shift: Lower)',
        icon='BRUSH_DATA',
    )
    sliders = terrain_col.row(align=True)
    sliders.prop(s, 'radius', text='반경 (m)' if ko else 'Radius (m)')
    sliders.prop(s, 'amount', text='높이 변화 (m)' if ko else 'Height Delta (m)')

    veg_col = brush_box.column(align=True)
    veg_row = veg_col.row(align=True)
    veg_row.scale_y = 1.3
    erase_op = veg_row.operator(
        'building_creator.quick_veg_brush',
        text='나무·조경 지우개' if ko else 'Erase Trees & Plants',
        icon='TRASH',
    )
    erase_op.mode = 'ERASE'
    plant_op = veg_row.operator(
        'building_creator.quick_veg_brush',
        text='나무·풀 심기' if ko else 'Plant Trees & Grass',
        icon='BRUSH_DATA',
    )
    plant_op.mode = 'PLANT'
    veg_opts = veg_col.row(align=True)
    veg_opts.prop(s, 'veg_radius', text='조경 반경 (m)' if ko else 'Brush Radius (m)')
    veg_opts.prop(s, 'veg_kind', text='')

    place_row = brush_box.row(align=True)
    place_row.scale_y = 1.3
    road_pick = place_row.operator(
        'building_creator.viewport_pick',
        text='두 점 클릭해 도로 놓기'
        if ko else 'Click 2 Points: Road',
        icon='CURVE_DATA',
    )
    road_pick.mode = 'ROAD_DRAW'
    bridge_pick = place_row.operator(
        'building_creator.viewport_pick',
        text='두 점 클릭해 다리 놓기'
        if ko else 'Click 2 Points: Bridge',
        icon='MOD_BUILD',
    )
    bridge_pick.mode = 'BRIDGE_DRAW'
    _draw_bridge_kind_choice(brush_box, s, ko)

    infra_clean_row = brush_box.row(align=True)
    infra_clean_row.scale_y = 1.2
    erase_infra = infra_clean_row.operator(
        'building_creator.viewport_pick',
        text='도로·다리 클릭 지우개' if ko else 'Erase Road / Bridge',
        icon='TRASH',
    )
    erase_infra.mode = 'INFRA_ERASE'
    infra_clean_row.operator(
        'building_creator.connection_hub_edit',
        text='연결점 자동 다듬기' if ko else 'Auto-Build Hubs',
        icon='PIVOT_ACTIVE',
    ).action = 'AUTO_SEAMS'

    bldg_row = brush_box.row(align=True)
    bldg_row.scale_y = 1.3
    city_browser = bldg_row.operator(
        'building_creator.preset_browser',
        text='이미지 카드로 건물 골라 배치'
        if ko else 'Browse & Place Building Cards',
        icon='ASSET_MANAGER',
    )
    city_browser.mode = 'CITY'

    if env is not None and not env.read_only:
        villages = env.data.get('villages', {})
        village_box = layout.box()
        village_box.label(
            text='마을 · 전체 표현 스타일' if ko else 'Village & Visual Style',
            icon='OUTLINER_COLLECTION',
        )
        if villages:
            village_box.prop(s, 'village', text='선택 범위' if ko else 'Scope')
            v_actions = village_box.row(align=True)
            v_actions.operator(
                'building_creator.village',
                text='범위 오브젝트 선택' if ko else 'Select Scope Objects',
                icon='RESTRICT_SELECT_OFF',
            ).action = 'SELECT'
            move_sub = v_actions.row(align=True)
            move_sub.enabled = s.village in villages
            move_sub.operator(
                'building_creator.village',
                text='마을 이동·회전' if ko else 'Move / Rotate Village',
                icon='OBJECT_DATA',
            ).action = 'MOVE'

        expr_row = village_box.row(align=True)
        expr_row.prop(s, 'expression', expand=True)
        village_box.operator(
            'building_creator.environment',
            text='선택한 표현 스타일 적용' if ko else 'Apply Visual Expression',
            icon='CHECKMARK',
        ).action = 'EXPRESSION'

    if _draw_detail_toggle(layout, settings, ko):
        detail_box = layout.box()
        detail_box.prop(context.scene.bc_city, 'follow_terrain')
        detail_box.operator(
            'building_creator.environment',
            text='3D 커서 위치에 높이 한 획 적용'
            if ko else 'Apply Single Height Stroke at 3D Cursor',
        ).action = 'HEIGHT'
        road_w_row = detail_box.row(align=True)
        road_w_row.prop(s, 'road_width')
        road_w_row.operator(
            'building_creator.environment',
            text='폭 적용' if ko else 'Apply Width',
        ).action = 'ROAD'
        dens_row = detail_box.row(align=True)
        dens_row.prop(s, 'density')
        dens_row.operator(
            'building_creator.environment',
            text='밀도 적용' if ko else 'Apply Density',
        ).action = 'DENSITY'
        if env is not None and not env.read_only:
            villages = env.data.get('villages', {})
            if villages:
                v_detail = detail_box.row(align=True)
                v_detail.enabled = s.village in villages
                v_detail.operator(
                    'building_creator.village',
                    text='마을 프리셋으로 저장' if ko else 'Save Village Preset',
                ).action = 'SAVE'
                v_detail.operator(
                    'building_creator.village',
                    text='선택 마을 삭제' if ko else 'Delete Village',
                ).action = 'DELETE'
            else:
                detail_box.operator(
                    'building_creator.village',
                    text='현재 환경을 마을 단위로 묶기'
                    if ko else 'Group Environment into Village',
                ).action = 'GROUP'
            add_v = detail_box.operator(
                'building_creator.preset_browser',
                text='마을 이미지 브라우저로 추가'
                if ko else 'Add Another Village from Browser',
                icon='IMAGE_DATA',
            )
            add_v.mode = 'VILLAGE'

    footer = layout.row(align=True)
    footer.scale_y = 1.35
    next_op = footer.operator(
        'building_creator.hub_navigate',
        text='다음 단계: 3 · 조명·완성 연출 →'
        if ko else 'Next Step: 3 · Lighting & Finish →',
        icon='LIGHT_SUN',
    )
    next_op.action = 'STAGE'
    next_op.stage = 'LOOK_EXPORT'


def _draw_vegetation_card(layout, env, s, settings, ko: bool) -> None:
    box = layout.box()
    box.label(
        text='식생 브러시 · 나무와 풀 다듬기'
        if ko else 'Vegetation Brush & Scatter',
        icon='BRUSH_DATA',
    )
    if env is not None and len(env.data.get('grounds', {})) > 1:
        box.prop(s, 'veg_ground', text='대상 지면' if ko else 'Ground')

    hero_row = box.row(align=True)
    hero_row.scale_y = 1.35
    erase_v = hero_row.operator(
        'building_creator.quick_veg_brush',
        text='나무·조경 지우개 시작'
        if ko else 'Start Eraser Brush',
        icon='TRASH',
    )
    erase_v.mode = 'ERASE'
    plant_v = hero_row.operator(
        'building_creator.quick_veg_brush',
        text='나무·풀 심기 시작'
        if ko else 'Start Planting Brush',
        icon='BRUSH_DATA',
    )
    plant_v.mode = 'PLANT'

    box.prop(s, 'veg_action', text='작업' if ko else 'Action')
    kind_row = box.row(align=True)
    kind_row.prop(s, 'veg_kind', text='종류' if ko else 'Plant')
    if s.veg_action in ('REMOVE', 'REPLACE'):
        kind_row.prop(s, 'veg_filter', text='대상' if ko else 'Filter')
    box.prop(s, 'veg_family', text='세부 형태' if ko else 'Shape')
    box.prop(s, 'veg_radius', text='브러시 반경 (m)' if ko else 'Brush Radius (m)')

    if _draw_detail_toggle(layout, settings, ko):
        detail = layout.box()
        detail.label(
            text='밀도 · 크기 · 개별 식물 잠금'
            if ko else 'Density, Scale & Individual Plant Lock',
        )
        detail.prop(s, 'veg_density')
        detail.prop(s, 'veg_spacing')
        scale_row = detail.row(align=True)
        scale_row.prop(s, 'veg_scale')
        scale_row.prop(s, 'veg_scale_jitter')
        detail.prop(s, 'veg_random_variant')
        if not s.veg_random_variant:
            detail.prop(s, 'veg_variant')
        detail.prop(s, 'veg_slope_max')
        detail.prop(s, 'veg_water_distance')

        lock_box = detail.box()
        lock_box.label(
            text='선택한 개별 식물 보호 · 미세 이동'
            if ko else 'Selected Plant Lock & Transform',
            icon='LOCKED',
        )
        lock_row = lock_box.row(align=True)
        lock_row.operator(
            'building_creator.vegetation',
            text='선택 식물 잠금' if ko else 'Lock Plant',
            icon='LOCKED',
        ).action = 'LOCK'
        lock_row.operator(
            'building_creator.vegetation',
            text='잠금 해제' if ko else 'Unlock Plant',
            icon='UNLOCKED',
        ).action = 'UNLOCK'
        lock_box.prop(s, 'veg_position')
        lock_box.prop(s, 'veg_yaw')
        lock_box.operator(
            'building_creator.vegetation',
            text='선택 식물에 위치·크기 적용' if ko else 'Apply Transform to Plant',
        ).action = 'EDIT'
        if s.veg_action != 'PICK':
            detail.operator(
                'building_creator.vegetation',
                text='3D 커서 위치 한 획 바로 적용'
                if ko else 'Apply Stroke at 3D Cursor',
                icon='HIDE_OFF',
            ).action = 'PREVIEW'


def _draw_road_card(layout, s, settings, ko: bool) -> None:
    pick_box = layout.box()
    pick_box.label(
        text='뷰포트 클릭으로 길 다루기'
        if ko else 'Interactive Road Editing in View3D',
        icon='CURVE_DATA',
    )
    extend_row = pick_box.row(align=True)
    extend_row.scale_y = 1.3
    extend_op = extend_row.operator(
        'building_creator.viewport_pick',
        text='뷰포트 클릭으로 길 이어 그리기'
        if ko else 'Click Viewport to Extend Road',
        icon='ADD',
    )
    extend_op.mode = 'ROAD_EXTEND'

    sub_picks = pick_box.row(align=True)
    sub_picks.scale_y = 1.2
    move_pt = sub_picks.operator(
        'building_creator.viewport_pick',
        text='도로 점 옮기기' if ko else 'Move Point',
        icon='EMPTY_ARROWS',
    )
    move_pt.mode = 'ROAD_MOVE_POINT'
    new_rd = sub_picks.operator(
        'building_creator.viewport_pick',
        text='새 도로 놓기' if ko else 'New Road',
        icon='CURVE_PATH',
    )
    new_rd.mode = 'ROAD_DRAW'

    bridge_veg_row = pick_box.row(align=True)
    bridge_veg_row.scale_y = 1.2
    br_pick = bridge_veg_row.operator(
        'building_creator.viewport_pick',
        text='두 점 클릭해 다리 놓기' if ko else 'Place Bridge',
        icon='MOD_BUILD',
    )
    br_pick.mode = 'BRIDGE_DRAW'
    er_op = bridge_veg_row.operator(
        'building_creator.quick_veg_brush',
        text='주변 나무 지우개' if ko else 'Erase Trees',
        icon='TRASH',
    )
    er_op.mode = 'ERASE'

    hub_auto_row = pick_box.row(align=True)
    hub_auto_row.scale_y = 1.15
    hub_auto_row.operator(
        'building_creator.connection_hub_edit',
        text='다리·도로 연결점 자동 다듬기' if ko else 'Auto-Build Hubs',
        icon='PIVOT_ACTIVE',
    ).action = 'AUTO_SEAMS'

    del_row = pick_box.row(align=True)
    del_row.scale_y = 1.15
    del_rd = del_row.operator(
        'building_creator.delete_infra_entity',
        text='이 도로 삭제' if ko else 'Delete This Road',
        icon='TRASH',
    )
    del_rd.target_kind = 'ROAD'
    er_infra = del_row.operator(
        'building_creator.viewport_pick',
        text='클릭 지우개' if ko else 'Click Eraser',
        icon='X',
    )
    er_infra.mode = 'INFRA_ERASE'

    dim_box = layout.box()
    top_row = dim_box.row(align=True)
    top_row.label(
        text='도로 폭 · 보도 · 차로' if ko else 'Width, Sidewalk & Lanes',
        icon='TOOL_SETTINGS',
    )
    top_row.operator(
        'building_creator.road_edit',
        text='현재 값 읽기' if ko else 'Load Current',
        icon='FILE_REFRESH',
    ).action = 'LOAD'

    mode_row = dim_box.row(align=True)
    mode_row.prop_enum(
        s,
        'road_action',
        'DIMENSIONS',
        text='폭·보도 변경' if ko else 'Width & Sidewalk',
    )
    mode_row.prop_enum(
        s,
        'road_action',
        'LANES',
        text='차로 수·방향' if ko else 'Lane Count',
    )

    dim_box.prop(s, 'road_edit_width', text='도로 폭 (m)' if ko else 'Road Width (m)')
    dim_box.prop(
        s,
        'road_edit_sidewalk',
        text='보도 폭 (m)' if ko else 'Sidewalk Width (m)',
    )
    dim_box.prop(s, 'road_lane_count', text='차로 수' if ko else 'Lane Count')

    prev_row = dim_box.row(align=True)
    prev_row.scale_y = 1.3
    prev_row.operator(
        'building_creator.live_commit',
        text='도로 변경 바로 적용' if ko else 'Apply Road Changes',
        icon='CHECKMARK',
    ).domain = 'ROAD'

    around_box = layout.box()
    around_box.label(
        text='이 도로 주변 꾸미기 (연관 추천)'
        if ko else 'Decorate Around This Road (Recommended)',
        icon='WORLD',
    )

    frontage_toggle = around_box.row(align=True)
    frontage_toggle.scale_y = 1.25
    frontage_toggle.prop_enum(
        s,
        'parcel_operation',
        'FRONTAGE',
        text='도로변을 따라 필지(땅) 자동 나누기'
        if ko else 'Subdivide Frontage Parcels Along Road',
    )
    if s.parcel_operation == 'FRONTAGE':
        f_sub = around_box.box()
        f_sub.prop(s, 'region', text='구역' if ko else 'Region')
        f_sub.prop(s, 'frontage_road', text='대상 도로' if ko else 'Road')
        side_row = f_sub.row(align=True)
        side_row.prop(s, 'frontage_side', expand=True)
        size_row = f_sub.row(align=True)
        size_row.prop(s, 'frontage_width', text='전면 폭 (m)' if ko else 'Width (m)')
        size_row.prop(s, 'frontage_depth', text='깊이 (m)' if ko else 'Depth (m)')
        f_sub.prop(
            s,
            'frontage_count',
            text='나눌 필지 수' if ko else 'Parcel Count',
        )
        f_sub.operator(
            'building_creator.live_commit',
            text='도로변 필지 바로 생성'
            if ko else 'Create Parcels Now',
            icon='CHECKMARK',
        ).domain = 'PARCEL'

    fac_row = around_box.row(align=True)
    fac_row.scale_y = 1.25
    fac_op = fac_row.operator(
        'building_creator.viewport_pick',
        text='보도에 가로등·전신주 놓기'
        if ko else 'Place Streetlight or Utility Pole',
        icon='LIGHT',
    )
    fac_op.mode = 'FACILITY_PLACE'

    if _draw_detail_toggle(layout, settings, ko):
        detail = layout.box()
        detail.prop(s, 'road_action')
        detail.prop(s, 'road_selection')
        detail.prop(s, 'road_region')
        if s.road_action in ('MOVE', 'GRADE', 'DELETE', 'JOIN'):
            detail.prop(s, 'road_point')
        if s.road_action in ('MOVE', 'GRADE', 'ADD', 'CREATE'):
            detail.prop(s, 'road_position')
        if s.road_action == 'LANES':
            detail.prop(s, 'road_lane_forward')
            detail.prop(s, 'road_lane_side')
        if s.road_action in ('CURVE', 'LINEARIZE'):
            detail.prop(s, 'road_segment')
            if s.road_action == 'CURVE':
                detail.prop(s, 'road_handle_start')
                detail.prop(s, 'road_handle_end')

        j_box = detail.box()
        j_box.label(
            text='횡단보도 · 교차로 편집'
            if ko else 'Crossings & Intersections',
            icon='LINKED',
        )
        j_box.prop(s, 'junction_selection')
        j_box.prop(s, 'junction_kind')
        j_box.operator(
            'building_creator.live_commit',
            text='교차로 바로 적용' if ko else 'Apply Junction',
            icon='CHECKMARK',
        ).domain = 'JUNCTION'
        j_box.prop(s, 'crossing_action')
        j_box.operator(
            'building_creator.live_commit',
            text='횡단보도 바로 적용' if ko else 'Preview Crossing',
            icon='CHECKMARK',
        ).domain = 'CROSSING'

        b_box = detail.box()
        b_box.label(
            text='교량 연결' if ko else 'Bridge Connection',
            icon='LINKED',
        )
        b_box.prop(s, 'bridge_action')
        b_box.prop(s, 'bridge_kind')
        b_box.prop(s, 'bridge_width')
        b_box.prop(s, 'bridge_deck_height')
        b_box.operator(
            'building_creator.live_commit',
            text='교량 바로 적용' if ko else 'Apply Bridge',
            icon='CHECKMARK',
        ).domain = 'BRIDGE'


def _draw_junction_card(layout, s, settings, ko: bool) -> None:
    box = layout.box()
    top = box.row(align=True)
    top.label(
        text='교차로 (T자 · 십자) 편집'
        if ko else 'Road Intersection (T / Cross)',
        icon='LINKED',
    )
    top.operator(
        'building_creator.road_junction',
        text='값 읽기' if ko else 'Load',
        icon='FILE_REFRESH',
    ).action = 'LOAD'

    box.prop(s, 'junction_selection')
    if not s.junction_id:
        box.prop(s, 'junction_kind', expand=True)
        box.prop(s, 'junction_region')
        box.prop(s, 'junction_road_a')
        box.prop(s, 'junction_segment_a')
        box.prop(s, 'junction_road_b')
        box.prop(s, 'junction_segment_b')
        if s.junction_kind == 'T':
            box.prop(s, 'junction_point_b')

    box.prop(s, 'junction_height', text='교차로 높이 (m)' if ko else 'Junction Height (m)')
    row_a = box.row(align=True)
    row_a.prop(s, 'junction_width_a', text='도로 A 폭' if ko else 'Road A Width')
    row_a.prop(s, 'junction_walk_a', text='보도 A' if ko else 'Sidewalk A')
    row_b = box.row(align=True)
    row_b.prop(s, 'junction_width_b', text='도로 B 폭' if ko else 'Road B Width')
    row_b.prop(s, 'junction_walk_b', text='보도 B' if ko else 'Sidewalk B')
    box.prop(s, 'junction_coedit_crossings')

    prev = box.row(align=True)
    prev.scale_y = 1.3
    prev.operator(
        'building_creator.live_commit',
        text='교차로 변경 바로 적용' if ko else 'Apply Junction Changes',
        icon='CHECKMARK',
    ).domain = 'JUNCTION'

    if _draw_detail_toggle(layout, settings, ko):
        c_box = layout.box()
        c_box.label(
            text='이 교차로에 횡단보도 추가·편집'
            if ko else 'Add or Edit Crosswalk Here',
        )
        c_box.prop(s, 'crossing_action')
        c_box.prop(s, 'crossing_road')
        c_box.prop(s, 'crossing_leg')
        c_box.prop(s, 'crossing_offset')
        c_box.prop(s, 'crossing_band')
        c_box.operator(
            'building_creator.live_commit',
            text='횡단보도 바로 적용' if ko else 'Apply Crosswalk',
            icon='CHECKMARK',
        ).domain = 'CROSSING'


def _draw_crossing_card(layout, s, settings, ko: bool) -> None:
    box = layout.box()
    top = box.row(align=True)
    top.label(
        text='횡단보도 위치 · 폭 편집' if ko else 'Pedestrian Crossing',
        icon='TOOL_SETTINGS',
    )
    if s.crossing_action != 'CREATE':
        top.operator(
            'building_creator.road_crossing_edit',
            text='값 읽기' if ko else 'Load',
            icon='FILE_REFRESH',
        ).action = 'LOAD'

    box.prop(s, 'crossing_junction')
    box.prop(s, 'crossing_action', expand=True)
    if s.crossing_action != 'CREATE':
        box.prop(s, 'crossing_selection')

    if s.crossing_action != 'REMOVE':
        box.prop(s, 'crossing_road')
        box.prop(s, 'crossing_leg', expand=True)
        box.prop(s, 'crossing_offset', text='교차로에서 거리 (m)' if ko else 'Offset (m)')
        box.prop(s, 'crossing_band', text='횡단보도 폭 (m)' if ko else 'Band Width (m)')

    prev = box.row(align=True)
    prev.scale_y = 1.3
    prev.operator(
        'building_creator.live_commit',
        text='횡단보도 변경 바로 적용' if ko else 'Apply Crossing Changes',
        icon='CHECKMARK',
    ).domain = 'CROSSING'

    if _draw_detail_toggle(layout, settings, ko) and s.crossing_action != 'REMOVE':
        detail = layout.box()
        detail.prop(s, 'crossing_ramp')
        detail.prop(s, 'crossing_rule', expand=True)


def _draw_connection_hub_card(layout, env, s, settings, ko: bool) -> None:
    hubs = env.data.get('connection_hubs', {}) if (env and not env.read_only) else {}
    hub = hubs.get(s.hub_selection_id)

    branch_box = layout.box()
    branch_box.label(
        text='이 연결점에서 새 갈래 뻗어 나가기'
        if ko else 'Branch New Roads or Bridges from Hub',
        icon='PIVOT_ACTIVE',
    )
    _draw_bridge_kind_choice(branch_box, s, ko)
    b_row = branch_box.row(align=True)
    b_row.scale_y = 1.3
    rd_op = b_row.operator(
        'building_creator.viewport_pick',
        text='새 도로 이어 그리기' if ko else 'Branch Road',
        icon='CURVE_PATH',
    )
    rd_op.mode = 'ROAD_DRAW'
    br_op = b_row.operator(
        'building_creator.viewport_pick',
        text='새 다리 이어 놓기' if ko else 'Branch Bridge',
        icon='MOD_BUILD',
    )
    br_op.mode = 'BRIDGE_DRAW'

    box = layout.box()
    box.label(
        text='3D 연결점 모듈 형태 · 크기'
        if ko else '3D Connection Hub Module Style & Size',
        icon='TOOL_SETTINGS',
    )
    box.prop(s, 'hub_selection', text='선택 모듈' if ko else 'Hub')
    if hub is not None:
        ports = hub.get('ports', ())
        n_br = sum(1 for p in ports if p.get('target_kind') == 'BRIDGE')
        n_rd = sum(1 for p in ports if p.get('target_kind') == 'ROAD')
        info_row = box.row(align=True)
        info_row.label(
            text=(
                f'연결된 갈래: 다리 {n_br}개 · 도로 {n_rd}개'
                if ko
                else f'Connected: {n_br} bridge(s) · {n_rd} road(s)'
            ),
            icon='LINKED',
        )

    box.prop(s, 'hub_style', expand=True)
    dim_row = box.row(align=True)
    dim_row.prop(s, 'hub_radius', text='반경 (m)' if ko else 'Radius (m)')
    dim_row.prop(s, 'hub_material', text='포장' if ko else 'Surface')
    box.prop(s, 'hub_height_offset', text='높이 조정 (m)' if ko else 'Height Offset (m)')

    act_row = box.row(align=True)
    act_row.scale_y = 1.3
    act_row.operator(
        'building_creator.connection_hub_edit',
        text='연결점 모듈 바로 반영' if ko else 'Apply Hub Module',
        icon='CHECKMARK',
    ).action = 'APPLY'
    act_row.operator(
        'building_creator.connection_hub_edit',
        text='삭제' if ko else 'Delete',
        icon='TRASH',
    ).action = 'REMOVE'

    sync_row = box.row(align=True)
    sync_row.scale_y = 1.15
    sync_row.operator(
        'building_creator.connection_hub_edit',
        text='전체 다리·도로 연결점 다시 맞추기' if ko else 'Re-Sync All Seams',
        icon='FILE_REFRESH',
    ).action = 'AUTO_SEAMS'


def _draw_bridge_card(layout, env, s, settings, ko: bool, width: int = 280) -> None:
    # What the selected bridge is and the one button that changes it come first; placing a
    # new bridge is a separate box, so its kind choice is not mistaken for this bridge's.
    if s.bridge_action != 'CREATE':
        _draw_bridge_convert(layout, env, s, ko, width)
    pick_box = layout.box()
    _draw_bridge_kind_choice(pick_box, s, ko)
    pick_row = pick_box.row(align=True)
    pick_row.scale_y = 1.3
    br_pick = pick_row.operator(
        'building_creator.viewport_pick',
        text='뷰포트 두 점 클릭해 새 다리 놓기' if ko else 'Click 2 Points to Place Bridge',
        icon='MOD_BUILD',
    )
    br_pick.mode = 'BRIDGE_DRAW'
    er_btn = pick_row.operator(
        'building_creator.quick_veg_brush',
        text='주변 나무 지우개' if ko else 'Erase Trees',
        icon='TRASH',
    )
    er_btn.mode = 'ERASE'

    hub_row = pick_box.row(align=True)
    hub_row.scale_y = 1.2
    hub_row.operator(
        'building_creator.connection_hub_edit',
        text='다리 양 끝 3D 연결점 자동 다듬기'
        if ko else 'Auto-Build 3D Bridgehead Hubs',
        icon='PIVOT_ACTIVE',
    ).action = 'AUTO_SEAMS'

    del_br_row = pick_box.row(align=True)
    del_br_row.scale_y = 1.2
    del_br = del_br_row.operator(
        'building_creator.delete_infra_entity',
        text='이 다리 삭제' if ko else 'Delete This Bridge',
        icon='TRASH',
    )
    del_br.target_kind = 'BRIDGE'
    er_br = del_br_row.operator(
        'building_creator.viewport_pick',
        text='도로·다리 클릭 지우개' if ko else 'Click Eraser',
        icon='X',
    )
    er_br.mode = 'INFRA_ERASE'

    box = layout.box()
    top = box.row(align=True)
    top.label(
        text='교량 상판 · 폭 · 진입 편집'
        if ko else 'Bridge Deck & Dimensions',
        icon='LINKED',
    )
    if s.bridge_action != 'CREATE':
        top.operator(
            'building_creator.bridge_edit',
            text='값 읽기' if ko else 'Load',
            icon='FILE_REFRESH',
        ).action = 'LOAD'

    box.prop(s, 'region', text='소유 구역' if ko else 'Region')
    box.prop(s, 'bridge_action')
    if s.bridge_action != 'CREATE':
        box.prop(s, 'bridge')

    if s.bridge_action in ('CREATE', 'EDIT'):
        if s.bridge_action == 'CREATE':
            box.prop(s, 'bridge_kind', expand=True)
        w_row = box.row(align=True)
        if s.bridge_kind == 'PEDESTRIAN':
            # The whole footbridge deck is walkway; it has no separate sidewalk to set.
            w_row.prop(s, 'bridge_width', text='다리 폭 (m)' if ko else 'Width (m)')
        else:
            w_row.prop(s, 'bridge_width', text='차도 폭 (m)' if ko else 'Roadway (m)')
            w_row.prop(s, 'bridge_sidewalk', text='보도 폭 (m)' if ko else 'Sidewalk (m)')
        box.prop(
            s,
            'bridge_deck_height',
            text='상판 높이 (m)' if ko else 'Deck Height (m)',
        )
        span_row = box.row(align=True)
        span_row.prop(
            s,
            'bridge_approach_length',
            text='진입 길이 (m)' if ko else 'Approach (m)',
        )
        span_row.prop(
            s,
            'bridge_pier_spacing',
            text='교각 간격 (m)' if ko else 'Pier Spacing (m)',
        )
    elif s.bridge_action == 'RESET_FOUNDATIONS':
        box.prop(s, 'bridge_foundation_embed')

    prev = box.row(align=True)
    prev.scale_y = 1.3
    prev.operator(
        'building_creator.live_commit',
        text='교량 바로 적용' if ko else 'Apply Bridge Changes',
        icon='CHECKMARK',
    ).domain = 'BRIDGE'

    if _draw_detail_toggle(layout, settings, ko):
        detail = layout.box()
        if s.bridge_action in ('CREATE', 'EDIT'):
            if s.bridge_kind == 'ROAD':
                detail.prop(s, 'bridge_road_a')
                detail.prop(s, 'bridge_road_a_end')
                detail.prop(s, 'bridge_road_b')
                detail.prop(s, 'bridge_road_b_end')
                detail.prop(s, 'bridge_coedit_roads')
            else:
                detail.prop(s, 'bridge_start')
                detail.prop(s, 'bridge_end')
            detail.operator(
                'building_creator.bridge_edit',
                text='통과할 수계 목록 갱신' if ko else 'Refresh Crossed Waters',
            ).action = 'REFRESH'
            for item in s.bridge_waters:
                detail.prop(item, 'selected', text=item.title)
            detail.prop(s, 'bridge_deck_thickness')
            detail.prop(s, 'bridge_pier_size')
            detail.prop(s, 'bridge_rail_height')
            detail.prop(s, 'bridge_water_clearance')
            detail.prop(s, 'bridge_wave_allowance')
            detail.prop(s, 'bridge_channel_clearance')
            detail.prop(s, 'bridge_foundation_embed')
            if s.bridge_action == 'EDIT':
                detail.prop(s, 'bridge_reset')


def _draw_parcel_card(layout, s, settings, ko: bool) -> None:
    intro = layout.box()
    intro.label(
        text='이 땅(필지)에 무엇을 채우거나 바꿀까요?'
        if ko else 'What would you like to build or change on this parcel?',
        icon='MESH_GRID',
    )

    # 1) Building placement & multi-parcel layout
    bldg_box = layout.box()
    bldg_box.label(
        text='1 · 건물 올리기' if ko else '1 · Place Buildings',
        icon='HOME',
    )
    bldg_box.prop(
        s,
        'use_parcel',
        text='이 필지 경계 안에 맞춰 수동 배치'
        if ko else 'Constrain Manual Placement to Selected Parcel',
    )
    b_row = bldg_box.row(align=True)
    b_row.scale_y = 1.3
    pick_bldg = b_row.operator(
        'building_creator.preset_browser',
        text='이 필지에 건물 골라 올리기'
        if ko else 'Pick & Place Building Here',
        icon='ASSET_MANAGER',
    )
    pick_bldg.mode = 'CITY'

    auto_row = bldg_box.row(align=True)
    auto_row.scale_y = 1.2
    layout_browser = auto_row.operator(
        'building_creator.preset_browser',
        text='여러 필지에 프리셋 자동배치'
        if ko else 'Auto-Populate Multiple Parcels',
        icon='IMAGE_DATA',
    )
    layout_browser.mode = 'LAYOUT'
    if len(s.layout_presets) > 0:
        sync_row = bldg_box.row(align=True)
        sync_row.operator(
            'building_creator.parcel_layout_selection',
            text='대상 필지 동기화' if ko else 'Sync Targets',
        ).action = 'SYNC'
        sync_row.prop(s, 'layout_seed', text='시드' if ko else 'Seed')
        bldg_box.operator(
            'building_creator.live_commit',
            text='자동배치 바로 실행' if ko else 'Run Auto-Layout',
            icon='CHECKMARK',
        ).domain = 'PARCEL_LAYOUT'

    # 2) Interactive viewport split
    split_box = layout.box()
    split_row = split_box.row(align=True)
    split_row.scale_y = 1.3
    split_op = split_row.operator(
        'building_creator.viewport_pick',
        text='뷰포트에서 두 점 클릭해 땅 쪼개기'
        if ko else 'Click Two Boundary Points to Split Parcel',
    )
    split_op.mode = 'PARCEL_SPLIT'

    # 3) Inline quick fence & gate creator
    fence_box = layout.box()
    f_head = fence_box.row(align=True)
    f_head.label(
        text='둘레에 담장·대문 세우기'
        if ko else 'Surround with Fence & Gate',
        icon='MOD_BUILD' if False else 'OBJECT_DATA',
    )
    f_head.operator(
        'building_creator.fence',
        text='값 읽기' if ko else 'Load',
        icon='FILE_REFRESH',
    ).action = 'LOAD'

    f_mode = fence_box.row(align=True)
    f_mode.prop_enum(
        s,
        'fence_action',
        'CREATE',
        text='새 담장 세우기' if ko else 'Create Fence',
    )
    f_mode.prop_enum(
        s,
        'fence_action',
        'EDIT',
        text='기존 담장 수정' if ko else 'Edit Fence',
    )
    kit_row = fence_box.row(align=True)
    kit_row.prop(s, 'fence_kit', text='재질 종류' if ko else 'Kit')
    kit_row.prop(s, 'fence_height', text='높이 (m)' if ko else 'Height (m)')
    fence_box.prop(s, 'fence_gate', text='대문' if ko else 'Gate')
    if not s.fence_shared and s.fence_gate in ('SWING', 'SLIDE'):
        g_row = fence_box.row(align=True)
        g_row.prop(s, 'fence_site', text='진입 대지' if ko else 'Site')
        g_row.prop(s, 'fence_gate_width', text='폭 (m)' if ko else 'Width (m)')
    f_prev = fence_box.row(align=True)
    f_prev.scale_y = 1.25
    f_prev.operator(
        'building_creator.live_commit',
        text='담장·대문 바로 적용' if ko else 'Apply Fence & Gate',
        icon='CHECKMARK',
    ).domain = 'FENCE'

    # 4) Farmland / Yard surface conversion
    land_box = layout.box()
    land_box.label(
        text='밭(경작지) 또는 마당 포장'
        if ko else 'Farmland or Paved Yard',
    )
    cult_col = land_box.column(align=True)
    cult_col.prop_enum(
        s,
        'cultivation_operation',
        'CREATE',
        text='밭(경작지)으로 바꾸기 모드'
        if ko else 'Convert to Farmland (Create Crops)',
    )
    if s.cultivation_operation == 'CREATE':
        cult_col.prop(s, 'cultivation_selection', text='필지' if ko else 'Parcel')
        c_row = cult_col.row(align=True)
        c_row.prop(s, 'cultivation_crop_height')
        c_row.prop(s, 'cultivation_row_spacing')
        cult_col.prop(s, 'cultivation_seed')
        cult_col.operator(
            'building_creator.live_commit',
            text='밭(경작지) 바로 적용' if ko else 'Apply Farmland',
            icon='CHECKMARK',
        ).domain = 'CULTIVATION'

    yard_col = land_box.column(align=True)
    yard_col.prop_enum(
        s,
        'yard_action',
        'CREATE',
        text='마당 포장 추가 모드' if ko else 'Add Paved Yard Surface',
    )
    yard_row = yard_col.row(align=True)
    yard_row.prop(s, 'yard_parcel', text='필지' if ko else 'Parcel')
    yard_row.prop(s, 'yard_material', text='재질' if ko else 'Material')
    if s.yard_action == 'CREATE' and settings.show_detail_props:
        yard_col.prop(s, 'yard_polygon', text='경계 XY' if ko else 'Polygon XY')
    yard_col.operator(
        'building_creator.live_commit',
        text='마당 포장 바로 적용' if ko else 'Apply Yard Surface',
        icon='CHECKMARK',
    ).domain = 'YARD'

    if _draw_detail_toggle(layout, settings, ko):
        detail = layout.box()
        detail.label(
            text='필지 병합 · 평행 이동 · 도로 전면 수치'
            if ko else 'Parcel Merge, Movement & Frontage Controls',
        )
        detail.prop(s, 'parcel_operation')
        detail.prop(s, 'parcel')
        if s.parcel_operation == 'MERGE':
            detail.prop(s, 'parcel_merge')
        elif s.parcel_operation == 'SPLIT':
            cut_a = detail.row(align=True)
            cut_a.prop(s, 'parcel_cut_edge_a')
            cut_a.prop(s, 'parcel_cut_t_a')
            cut_b = detail.row(align=True)
            cut_b.prop(s, 'parcel_cut_edge_b')
            cut_b.prop(s, 'parcel_cut_t_b')
        elif s.parcel_operation in ('FRONTAGE', 'WATER_FRONTAGE'):
            detail.prop(s, 'region')
            detail.prop(
                s,
                'water_edge' if s.parcel_operation == 'WATER_FRONTAGE' else 'frontage_road',
            )
            fw = detail.row(align=True)
            fw.prop(s, 'frontage_width')
            fw.prop(s, 'frontage_depth')
            detail.prop(s, 'frontage_count')
            detail.prop(s, 'frontage_setback')
        detail.operator(
            'building_creator.live_commit',
            text='필지 경계 바로 적용' if ko else 'Apply Parcel Boundary',
            icon='CHECKMARK',
        ).domain = 'PARCEL'

        mv_box = detail.box()
        mv_box.label(
            text='필지 · 건물 이동 및 진입로 편집'
            if ko else 'Move Parcel / House & Edit Access',
        )
        mv_box.prop(s, 'move_mode')
        mv_box.prop(
            s,
            'move_placement' if s.move_mode == 'HOUSE' else 'move_parcel',
        )
        mv_box.operator(
            'building_creator.parcel_movement',
            text='선택 대상 불러오기' if ko else 'Load Selected',
            icon='FILE_REFRESH',
        ).action = 'LOAD'
        if s.move_mode in ('HOUSE', 'PARCEL', 'GROUP'):
            mv_box.prop(s, 'move_delta')
            mv_box.prop(s, 'move_follow')
        mv_box.operator(
            'building_creator.live_commit',
            text='이동·진입 변경 바로 적용' if ko else 'Apply Movement',
            icon='CHECKMARK',
        ).domain = 'PARCEL_MOVEMENT'


def _draw_yard_card(layout, s, settings, ko: bool) -> None:
    box = layout.box()
    box.label(
        text='마당 포장 재질 · 경계 편집'
        if ko else 'Paved Yard Material & Shape',
        icon='MESH_GRID',
    )
    box.prop(s, 'yard_parcel')
    box.prop(s, 'yard_action')
    if s.yard_action != 'CREATE':
        box.prop(s, 'yard_selection')

    if s.yard_action in ('CREATE', 'STYLE'):
        box.prop(s, 'yard_material', expand=True)
    if s.yard_action == 'CREATE':
        box.prop(s, 'yard_polygon')
    elif s.yard_action in ('MOVE', 'ADD', 'DELETE'):
        box.prop(s, 'yard_index')
        if s.yard_action in ('MOVE', 'ADD'):
            box.prop(s, 'yard_position')

    prev = box.row(align=True)
    prev.scale_y = 1.3
    prev.operator(
        'building_creator.live_commit',
        text='마당 변경 바로 적용' if ko else 'Apply Yard Changes',
        icon='CHECKMARK',
    ).domain = 'YARD'

    if _draw_detail_toggle(layout, settings, ko):
        detail = layout.box()
        detail.label(
            text='공단 하역 · 차량 회차 공간'
            if ko else 'Industrial Service & Turnaround Zone',
        )
        detail.operator(
            'building_creator.yard_edit',
            text='기존 운용 설정 읽기' if ko else 'Load Service Zone',
            icon='FILE_REFRESH',
        ).action = 'LOAD'
        detail.prop(s, 'industrial_site')
        detail.prop(s, 'industrial_gate')
        detail.prop(s, 'industrial_turn_center')
        detail.prop(s, 'industrial_turn_radius')
        detail.prop(s, 'industrial_loading_center')
        dim = detail.row(align=True)
        dim.prop(s, 'industrial_loading_length')
        dim.prop(s, 'industrial_loading_width')
        detail.prop(s, 'industrial_loading_yaw')


def _draw_cultivation_card(layout, s, settings, ko: bool) -> None:
    box = layout.box()
    top = box.row(align=True)
    top.label(
        text='경작지 작물 · 이랑 · 둑 편집'
        if ko else 'Farmland Crops & Ridges',
        icon='MESH_GRID',
    )
    top.operator(
        'building_creator.cultivation_edit',
        text='값 읽기' if ko else 'Load',
        icon='FILE_REFRESH',
    ).action = 'LOAD'

    box.prop(s, 'cultivation_selection')
    box.prop(s, 'cultivation_operation')

    revert_row = box.row(align=True)
    revert_row.prop_enum(
        s,
        'cultivation_operation',
        'TO_GENERAL',
        text='일반 필지로 되돌리기 (작물·둑만 제거)'
        if ko else 'Revert to General Parcel (Keep Boundary)',
    )

    if s.cultivation_operation == 'RESTORE':
        box.prop(s, 'cultivation_history_selection')
    elif s.cultivation_operation in ('EDIT', 'CREATE'):
        crop_row = box.row(align=True)
        crop_row.prop(s, 'cultivation_crop_height')
        crop_row.prop(s, 'cultivation_row_spacing')
        plant_row = box.row(align=True)
        plant_row.prop(s, 'cultivation_plant_spacing')
        plant_row.prop(s, 'cultivation_row_yaw')
        dike_row = box.row(align=True)
        dike_row.prop(s, 'cultivation_dike_height')
        dike_row.prop(s, 'cultivation_dike_width')
        box.prop(s, 'cultivation_seed')
        if s.cultivation_operation == 'EDIT':
            box.prop(s, 'cultivation_follow_terrain')

    prev = box.row(align=True)
    prev.scale_y = 1.3
    prev.operator(
        'building_creator.live_commit',
        text='경작지 바로 적용' if ko else 'Apply Farmland Changes',
        icon='CHECKMARK',
    ).domain = 'CULTIVATION'

    if _draw_detail_toggle(layout, settings, ko) and s.cultivation_operation == 'EDIT':
        detail = layout.box()
        detail.label(
            text='사각 경계 수치 · 일반 경계 도구 전환'
            if ko else 'Boundary Extents & Tools',
        )
        c_row = detail.row(align=True)
        c_row.prop(s, 'cultivation_center_x')
        c_row.prop(s, 'cultivation_center_y')
        s_row = detail.row(align=True)
        s_row.prop(s, 'cultivation_width')
        s_row.prop(s, 'cultivation_depth')
        detail.operator(
            'building_creator.cultivation_edit',
            text='필지 경계 편집 도구로 열기' if ko else 'Open in Parcel Boundary Tool',
        ).action = 'BOUNDARY'


def _draw_fence_card(layout, s, settings, ko: bool) -> None:
    box = layout.box()
    top = box.row(align=True)
    top.label(
        text='담장 스타일 · 대문 설정'
        if ko else 'Fence Style & Gate Controls',
        icon='OBJECT_DATA',
    )
    top.operator(
        'building_creator.fence',
        text='현재 값 읽기' if ko else 'Load',
        icon='FILE_REFRESH',
    ).action = 'LOAD'

    if s.fence_shared:
        box.prop(s, 'fence_shared_selection')
    else:
        box.prop(s, 'fence_parcel')
    box.prop(s, 'fence_action')

    if s.fence_action == 'RESTORE':
        box.prop(s, 'fence_retired')
    elif s.fence_action != 'REMOVE':
        style_row = box.row(align=True)
        style_row.prop(s, 'fence_kit', text='종류' if ko else 'Kit')
        style_row.prop(s, 'fence_material', text='색상' if ko else 'Tone')
        hm_row = box.row(align=True)
        hm_row.prop(s, 'fence_height', text='높이 (m)' if ko else 'Height (m)')
        hm_row.prop(s, 'fence_mode', text='경사' if ko else 'Slope')

        box.prop(s, 'fence_gate', text='대문 종류' if ko else 'Gate')
        if not s.fence_shared and s.fence_gate in ('SWING', 'SLIDE'):
            gate_box = box.box()
            gate_box.prop(s, 'fence_site', text='진입 대지' if ko else 'Entry Site')
            gw_row = gate_box.row(align=True)
            gw_row.prop(s, 'fence_gate_width', text='통과 폭 (m)' if ko else 'Width (m)')
            gw_row.prop(
                s,
                'fence_gate_position',
                text='구간 위치' if ko else 'Position',
            )
            gate_box.prop(s, 'fence_opened', text='대문 열림 상태' if ko else 'Gate Open')

    prev = box.row(align=True)
    prev.scale_y = 1.3
    prev.operator(
        'building_creator.live_commit',
        text='담장·대문 바로 적용' if ko else 'Apply Fence & Gate',
        icon='CHECKMARK',
    ).domain = 'FENCE'

    if _draw_detail_toggle(layout, settings, ko):
        detail = layout.box()
        detail.prop(s, 'fence_shared')
        if s.fence_shared:
            detail.prop(s, 'fence_shared_parcel')
            detail.prop(s, 'fence_shared_edge')
            detail.prop(s, 'fence_shared_inset')
        else:
            if s.fence_action == 'EDIT':
                detail.prop(s, 'fence_scope', expand=True)
            detail.prop(s, 'fence_edge')
            detail.prop(s, 'fence_inset')
            detail.prop(s, 'fence_joint_style')
            detail.prop(s, 'fence_omitted')
            detail.prop(s, 'fence_seam_joint')

        asset_box = detail.box()
        asset_box.label(
            text='사용자 패널 에셋 교체'
            if ko else 'Custom Panel Asset Replacement',
        )
        asset_box.prop(s, 'fence_asset_panel')
        asset_box.prop(
            settings,
            'asset_choice',
            text='등록 에셋' if ko else 'Registered Asset',
        )
        a_row = asset_box.row(align=True)
        a_row.operator(
            'building_creator.fence',
            text='부품 검사' if ko else 'Inspect',
        ).action = 'ASSET_INSPECT'
        a_row.operator(
            'building_creator.fence',
            text='교체 미리보기' if ko else 'Preview Replace',
        ).action = 'ASSET_PREVIEW'
        asset_box.operator(
            'building_creator.fence',
            text='기본 부품으로 복구 미리보기' if ko else 'Preview Reset to Default',
        ).action = 'ASSET_RESET_PREVIEW'

        rem_row = detail.row(align=True)
        rem_row.prop_enum(
            s,
            'fence_action',
            'REMOVE',
            text='담장 제거 모드로 전환' if ko else 'Switch to Remove Fence Mode',
        )


def _draw_pole_card(layout, s, settings, ko: bool) -> None:
    wire_box = layout.box()
    wire_box.label(
        text='전신주 · 공중 전선 연결'
        if ko else 'Utility Pole & Overhead Wires',
        icon='LINKED',
    )
    hero = wire_box.row(align=True)
    hero.scale_y = 1.4
    connect_op = hero.operator(
        'building_creator.viewport_pick',
        text='다른 전신주를 클릭해 전선 연결하기'
        if ko else 'Click Another Pole to Connect Wires',
        icon='LINKED',
    )
    connect_op.mode = 'POLE_CONNECT'

    sag_row = wire_box.row(align=True)
    sag_row.prop(s, 'utility_sag', text='전선 처짐 (m)' if ko else 'Wire Sag (m)')
    sag_row.operator(
        'building_creator.live_commit',
        text='전선 바로 적용' if ko else 'Apply Wires',
        icon='CHECKMARK',
    ).domain = 'UTILITY'

    pole_box = layout.box()
    p_head = pole_box.row(align=True)
    p_head.label(
        text='전신주 위치 · 회전 조정'
        if ko else 'Move or Rotate Utility Pole',
        icon='OBJECT_DATA',
    )
    p_head.operator(
        'building_creator.facility_edit',
        text='현재 위치 읽기' if ko else 'Load',
        icon='FILE_REFRESH',
    ).action = 'LOAD'

    pole_box.prop_enum(
        s,
        'facility_action',
        'MOVE',
        text='전신주 이동·회전 모드' if ko else 'Move / Rotate Pole Mode',
    )
    pole_box.prop(s, 'facility_position', text='위치 XY (m)' if ko else 'Position XY (m)')
    pole_box.prop(s, 'facility_yaw', text='회전' if ko else 'Rotation')
    pole_box.operator(
        'building_creator.live_commit',
        text='전신주 이동 바로 적용' if ko else 'Apply Pole Move',
        icon='CHECKMARK',
    ).domain = 'FACILITY'

    if _draw_detail_toggle(layout, settings, ko):
        detail = layout.box()
        place_more = detail.operator(
            'building_creator.viewport_pick',
            text='뷰포트 클릭으로 새 전신주·시설 놓기'
            if ko else 'Place New Pole or Facility',
        )
        place_more.mode = 'FACILITY_PLACE'
        detail.prop(s, 'utility_action')
        detail.prop(s, 'utility_source')
        detail.prop(s, 'utility_target')
        detail.prop(s, 'utility_ground_clearance')
        detail.prop(s, 'utility_road_clearance')
        detail.prop(s, 'utility_cross_village')
        detail.prop(s, 'facility_selection')
        detail.prop(s, 'facility_mount_mode')


def _draw_facility_card(layout, env, s, settings, ko: bool) -> None:
    box = layout.box()
    top = box.row(align=True)
    top.label(
        text='가로등 · 벤치 · 자판기 · 표지판'
        if ko else 'Streetlight, Bench, Vending & Signs',
        icon='LIGHT',
    )
    if s.facility_action != 'CREATE':
        top.operator(
            'building_creator.facility_edit',
            text='값 읽기' if ko else 'Load',
            icon='FILE_REFRESH',
        ).action = 'LOAD'

    place_row = box.row(align=True)
    place_row.scale_y = 1.35
    place_op = place_row.operator(
        'building_creator.viewport_pick',
        text='뷰포트 클릭으로 새 시설 놓기'
        if ko else 'Click Viewport to Place New Facility',
        icon='ADD',
    )
    place_op.mode = 'FACILITY_PLACE'

    box.prop(s, 'facility_action')
    if s.facility_action == 'RESTORE':
        box.prop(s, 'facility_retired')
    elif s.facility_action != 'CREATE':
        box.prop(s, 'facility_selection')

    active_kind = s.facility_kind
    if s.facility_action == 'CREATE':
        box.prop(s, 'facility_kind', text='시설 종류' if ko else 'Facility Kind')
    elif env is not None:
        item = env.data.get('facilities', {}).get(s.facility_selection_id, {})
        active_kind = item.get('asset_kind', s.facility_kind)

    if s.facility_action not in ('REMOVE', 'RESTORE'):
        box.prop(s, 'facility_mount_mode', text='배치 표면' if ko else 'Mount Surface')
        if s.facility_mount_mode in ('SIDEWALK', 'ROADSIDE'):
            box.prop(s, 'facility_road')
            box.prop(s, 'facility_segment')
            side_row = box.row(align=True)
            side_row.prop(s, 'facility_surface_side', expand=True)
            st_row = box.row(align=True)
            st_row.prop(s, 'facility_surface_station')
            st_row.prop(s, 'facility_surface_inset')
            box.prop(s, 'facility_surface_facing')
        else:
            box.prop(s, 'facility_position')
            box.prop(s, 'facility_yaw')

        if active_kind == 'STREETLIGHT':
            light_box = box.box()
            light_box.label(
                text='가로등 조명 설정' if ko else 'Streetlight Illumination',
                icon='LIGHT_SUN',
            )
            light_box.prop(s, 'facility_light_enabled')
            l_row = light_box.row(align=True)
            l_row.prop(s, 'facility_light_energy')
            l_row.prop(s, 'facility_light_color', text='')
        elif active_kind.startswith('SIGN_'):
            sign_box = box.box()
            sign_box.label(
                text='도로 표지판 설정' if ko else 'Road Sign Settings',
                icon='INFO',
            )
            r_row = sign_box.row(align=True)
            r_row.prop(s, 'facility_sign_rule', expand=True)
            sign_box.prop(s, 'facility_sign_travel')
            if active_kind == 'SIGN_SPEED':
                sign_box.prop(s, 'facility_sign_speed')
            sign_box.prop(s, 'facility_sign_junction')
            if active_kind == 'SIGN_CROSSING':
                sign_box.prop(s, 'facility_sign_crossing')
            elif active_kind == 'SIGN_DIRECTION':
                sign_box.prop(s, 'facility_sign_exit_road')
                sign_box.prop(s, 'facility_sign_arrow', expand=True)

    prev = box.row(align=True)
    prev.scale_y = 1.3
    prev.operator(
        'building_creator.live_commit',
        text='시설 바로 적용' if ko else 'Apply Facility Changes',
        icon='CHECKMARK',
    ).domain = 'FACILITY'

    if _draw_detail_toggle(layout, settings, ko):
        detail = layout.box()
        detail.prop(s, 'facility_region')
        if s.facility_action == 'REPLACE':
            detail.prop(s, 'facility_asset_source')
            if s.facility_asset_source == 'REGISTRY':
                detail.prop(settings, 'asset_choice')
                detail.operator(
                    'building_creator.facility_edit',
                    text='시설 에셋 공간 검사' if ko else 'Inspect Asset Fit',
                ).action = 'ASSET_INSPECT'
            elif s.facility_asset_source == 'HISTORY':
                detail.prop(s, 'facility_history')


def _draw_wire_card(layout, s, settings, ko: bool) -> None:
    box = layout.box()
    top = box.row(align=True)
    top.label(
        text='전력·통신 전선 처짐 · 연결 편집'
        if ko else 'Overhead Power & Telecom Wires',
        icon='LINKED',
    )
    if s.utility_action != 'CREATE':
        top.operator(
            'building_creator.utility_connection_edit',
            text='값 읽기' if ko else 'Load',
            icon='FILE_REFRESH',
        ).action = 'LOAD'

    pick_row = box.row(align=True)
    pick_row.scale_y = 1.25
    pick_op = pick_row.operator(
        'building_creator.viewport_pick',
        text='뷰포트에서 전신주 클릭해 새 연결'
        if ko else 'Click Poles in Viewport to Connect',
    )
    pick_op.mode = 'POLE_CONNECT'

    box.prop(s, 'utility_action')
    if s.utility_action == 'RESTORE':
        box.prop(s, 'utility_retired')
    elif s.utility_action != 'CREATE':
        box.prop(s, 'utility_selection')

    if s.utility_action in ('CREATE', 'RECONNECT'):
        box.prop(s, 'utility_source')
        box.prop(s, 'utility_target')

    if s.utility_action not in ('REMOVE', 'RETIRE', 'RESTORE'):
        box.prop(s, 'utility_sag', text='전선 처짐 (m)' if ko else 'Wire Sag (m)')
        cl_row = box.row(align=True)
        cl_row.prop(
            s,
            'utility_ground_clearance',
            text='지면 여유 (m)' if ko else 'Ground Clear (m)',
        )
        cl_row.prop(
            s,
            'utility_road_clearance',
            text='도로 여유 (m)' if ko else 'Road Clear (m)',
        )

    prev = box.row(align=True)
    prev.scale_y = 1.3
    prev.operator(
        'building_creator.live_commit',
        text='전선 변경 바로 적용' if ko else 'Apply Wire Changes',
        icon='CHECKMARK',
    ).domain = 'UTILITY'

    if _draw_detail_toggle(layout, settings, ko):
        detail = layout.box()
        detail.prop(s, 'utility_cross_village')
        q_row = detail.row(align=True)
        q_row.prop_enum(
            s,
            'utility_action',
            'RECONNECT',
            text='양 끝 재연결' if ko else 'Reconnect',
        )
        q_row.prop_enum(
            s,
            'utility_action',
            'REMOVE',
            text='전선 삭제' if ko else 'Remove',
        )


def _draw_water_card(layout, s, settings, ko: bool) -> None:
    br_box = layout.box()
    _draw_bridge_kind_choice(br_box, s, ko)
    br_row = br_box.row(align=True)
    br_row.scale_y = 1.3
    br_pick = br_row.operator(
        'building_creator.viewport_pick',
        text='하천 양쪽 클릭해 다리(교량) 놓기' if ko else 'Click 2 Banks to Place Bridge',
        icon='MOD_BUILD',
    )
    br_pick.mode = 'BRIDGE_DRAW'
    er_op = br_row.operator(
        'building_creator.quick_veg_brush',
        text='강변 나무 지우개' if ko else 'Erase Trees',
        icon='TRASH',
    )
    er_op.mode = 'ERASE'

    box = layout.box()
    top = box.row(align=True)
    top.label(
        text='하천 · 계곡 수계 편집'
        if ko else 'River & Stream Network',
        icon='WORLD',
    )
    top.operator(
        'building_creator.water_network_edit',
        text='값 읽기' if ko else 'Load',
        icon='FILE_REFRESH',
    ).action = 'LOAD'

    box.prop(s, 'region', text='소유 구역' if ko else 'Region')
    mode_row = box.row(align=True)
    mode_row.prop(s, 'water_mode', expand=True)

    if s.water_mode == 'NODE':
        box.prop(s, 'water_node_action')
        if s.water_node_action != 'CREATE':
            box.prop(s, 'water_node')
        if s.water_node_action in ('CREATE', 'EDIT'):
            box.prop(s, 'water_position')
            box.prop(s, 'water_role', expand=True)
    else:
        box.prop(s, 'water_edge_action')
        if s.water_edge_action != 'CREATE':
            box.prop(s, 'water_edge')
        else:
            box.prop(s, 'water_source')
            box.prop(s, 'water_target')
        if s.water_edge_action in ('CREATE', 'EDIT'):
            box.prop(s, 'water_kind', expand=True)
            wd_row = box.row(align=True)
            wd_row.prop(s, 'water_width', text='수면 폭 (m)' if ko else 'Width (m)')
            wd_row.prop(s, 'water_depth', text='깊이 (m)' if ko else 'Depth (m)')
            box.prop(
                s,
                'water_flow_speed',
                text='흐름 속도 (m/s)' if ko else 'Flow Speed (m/s)',
            )
        elif s.water_edge_action in (
            'ADD_POINT',
            'MOVE_POINT',
            'DELETE_POINT',
            'LOCK_POINT',
            'UNLOCK_POINT',
        ):
            box.prop(s, 'water_index')
            if s.water_edge_action in ('ADD_POINT', 'MOVE_POINT'):
                box.prop(s, 'water_position')

    prev = box.row(align=True)
    prev.scale_y = 1.3
    prev.operator(
        'building_creator.live_commit',
        text='수계 바로 적용' if ko else 'Apply Water Changes',
        icon='CHECKMARK',
    ).domain = 'WATER'

    if _draw_detail_toggle(layout, settings, ko) and s.water_mode == 'EDGE':
        detail = layout.box()
        detail.prop(s, 'water_bank_width')
        detail.prop(s, 'water_wet_width')


def _draw_coast_card(layout, s, settings, ko: bool) -> None:
    box = layout.box()
    top = box.row(align=True)
    top.label(
        text='해변 · 수위 · 파도 편집'
        if ko else 'Coastline, Sea Level & Waves',
        icon='WORLD',
    )
    top.operator(
        'building_creator.coast_edit',
        text='기존 값 읽기' if ko else 'Load',
        icon='FILE_REFRESH',
    ).action = 'LOAD'

    box.prop(s, 'coast_selection')
    box.prop(s, 'coast_level', text='바다 수위 (m)' if ko else 'Sea Level (m)')
    beach_row = box.row(align=True)
    beach_row.prop(s, 'coast_beach_width', text='해변 폭 (m)' if ko else 'Beach Width')
    beach_row.prop(s, 'coast_beach_height', text='해변 높이 (m)' if ko else 'Beach Height')

    wave_box = box.box()
    wave_box.label(text='파도 연출' if ko else 'Wave Motion')
    wave_box.prop(
        s,
        'coast_wave_amplitude',
        text='파도 높이 (m)' if ko else 'Wave Amplitude (m)',
    )
    wl_row = wave_box.row(align=True)
    wl_row.prop(s, 'coast_wave_length', text='파장 (m)' if ko else 'Wavelength')
    wl_row.prop(s, 'coast_wave_speed', text='속도' if ko else 'Wave Speed')

    prev = box.row(align=True)
    prev.scale_y = 1.3
    prev.operator(
        'building_creator.live_commit',
        text='해안 바로 적용' if ko else 'Apply Coast Changes',
        icon='CHECKMARK',
    ).domain = 'COAST'

    if _draw_detail_toggle(layout, settings, ko):
        detail = layout.box()
        detail.label(
            text='수심 전이 · 육지 경사 세부 수치'
            if ko else 'Inland Slope & Bathymetry Profile',
        )
        detail.prop(s, 'coast_inland_slope')
        sh_row = detail.row(align=True)
        sh_row.prop(s, 'coast_shallow_width')
        sh_row.prop(s, 'coast_shallow_depth')
        off_row = detail.row(align=True)
        off_row.prop(s, 'coast_offshore_width')
        off_row.prop(s, 'coast_offshore_depth')


def _draw_region_card(layout, s, settings, ko: bool) -> None:
    box = layout.box()
    box.label(
        text='구역 경계 다각형 편집'
        if ko else 'Region Polygon Boundary',
        icon='MESH_GRID',
    )
    box.prop(s, 'region_operation')
    if s.region_operation == 'CREATE':
        box.prop(s, 'region_create_ground')
        box.prop(s, 'region_create_name')
        box.prop(s, 'region_create_shape', expand=True)
        if s.region_create_shape == 'POLYGON':
            box.prop(s, 'region_create_polygon')
        else:
            box.prop(s, 'region_create_center')
            sz_row = box.row(align=True)
            sz_row.prop(s, 'region_create_width')
            sz_row.prop(s, 'region_create_depth')
            box.prop(s, 'region_create_yaw')
    else:
        box.prop(s, 'region')
        box.prop(s, 'region_index')
        if s.region_operation in ('ADD', 'MOVE'):
            box.prop(s, 'region_position')
        elif s.region_operation == 'SNAP':
            box.prop(s, 'region_neighbor')
            box.prop(s, 'region_tolerance')
        elif s.region_operation == 'UNLINK':
            box.prop(s, 'region_junction')

    prev = box.row(align=True)
    prev.scale_y = 1.3
    prev.operator(
        'building_creator.live_commit',
        text='구역 경계 바로 적용' if ko else 'Apply Region Boundary',
        icon='CHECKMARK',
    ).domain = 'REGION'

    if _draw_detail_toggle(layout, settings, ko) and s.region_operation != 'CREATE':
        detail = layout.box()
        detail.prop(s, 'region_neighbors')


def draw_world_card(
    layout,
    context,
    selection: SelectionContext | None,
    draft: DraftStatus | None,
) -> None:
    """Dispatch and draw the clean context card for any non-building world selection."""
    scene = context.scene
    settings = scene.bc_settings
    s = scene.bc_environment
    ko = settings.language == 'KO'
    env = load_environment(scene)

    col = layout.column(align=False)
    col.enabled = not s.busy and not settings.job_running

    if env is not None and env.read_only:
        warn = col.box()
        warn.label(
            text='현재 환경 문서는 읽기 전용 버전입니다.'
            if ko else 'The current environment document is read-only.',
            icon='ERROR',
        )
        return

    kind = selection.kind if selection is not None else 'WORLD_OVERVIEW'
    _draw_smart_fixes(col, selection, ko)

    if kind in ('WORLD_OVERVIEW', 'TERRAIN', 'EMPTY_SCENE'):
        _draw_overview_or_terrain(col, context, env, s, settings, ko)
    elif kind == 'VEGETATION':
        _draw_vegetation_card(col, env, s, settings, ko)
    elif kind == 'ROAD':
        _draw_road_card(col, s, settings, ko)
    elif kind == 'JUNCTION':
        _draw_junction_card(col, s, settings, ko)
    elif kind == 'CROSSING':
        _draw_crossing_card(col, s, settings, ko)
    elif kind == 'BRIDGE':
        _draw_bridge_card(col, env, s, settings, ko, context.region.width if context.region else 280)
    elif kind == 'CONNECTION_HUB':
        _draw_connection_hub_card(col, env, s, settings, ko)
    elif kind == 'PARCEL':
        _draw_parcel_card(col, s, settings, ko)
    elif kind == 'YARD':
        _draw_yard_card(col, s, settings, ko)
    elif kind == 'CULTIVATION':
        _draw_cultivation_card(col, s, settings, ko)
    elif kind == 'FENCE':
        _draw_fence_card(col, s, settings, ko)
    elif kind == 'POLE':
        _draw_pole_card(col, s, settings, ko)
    elif kind == 'FACILITY':
        _draw_facility_card(col, env, s, settings, ko)
    elif kind == 'WIRE':
        _draw_wire_card(col, s, settings, ko)
    elif kind == 'WATER':
        _draw_water_card(col, s, settings, ko)
    elif kind == 'COAST':
        _draw_coast_card(col, s, settings, ko)
    elif kind == 'REGION':
        _draw_region_card(col, s, settings, ko)
    else:
        _draw_overview_or_terrain(col, context, env, s, settings, ko)
