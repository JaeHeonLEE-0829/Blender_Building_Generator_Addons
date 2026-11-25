"""Contextual Stage 2 cards for whole-building and focused part editing.

Consumes immutable `SelectionContext` and `DraftStatus` contracts without
mutating Blender state or authoritative Blueprint/City/Environment documents.
"""
from __future__ import annotations

import textwrap
from building_creator.ui.hub.contracts import DraftStatus, SelectionContext


_PART_TITLES = {
    'WINDOW': ('선택한 부품 맞춤 편집 · 창문', 'Focused Part Editor · Window'),
    'DOOR': ('선택한 부품 맞춤 편집 · 출입구', 'Focused Part Editor · Entrance'),
    'FACADE': ('선택한 부품 맞춤 편집 · 외벽', 'Focused Part Editor · Facade'),
    'ROOF': ('선택한 부품 맞춤 편집 · 지붕·옥상', 'Focused Part Editor · Roof'),
    'FOLIAGE': ('선택한 부품 맞춤 편집 · 조경·수목', 'Focused Part Editor · Foliage'),
    'OTHER': ('선택한 부품 맞춤 편집', 'Focused Part Editor'),
}

_OMISSION_REASONS_KO = {
    'MODULE_CLEARANCE': '창호 최소 치수 부족 · 건물 폭을 넓히거나 창 폭을 줄여보세요',
    'OPPOSING_BALCONY_CLEARANCE': '마주 보는 발코니 간격 부족 · 안뜰 폭을 넓히거나 발코니를 꺼보세요',
    'ROOFTOP_CLEARANCE': '옥탑을 놓을 지붕 공간 부족 · 건물 면적을 넓혀보세요',
}


def _has_manual_city_transform(obj) -> bool:
    if obj is None or not hasattr(obj, 'get'):
        return False
    saved_hash = obj.get('bc_city_realized_hash')
    if saved_hash is None:
        return False
    from building_creator.blender.adapters.city import root_facts
    from building_creator.core.values import digest
    try:
        return saved_hash != digest(root_facts(obj))
    except Exception:
        return False


def _infer_part_role(selection: SelectionContext, obj, component: dict | None) -> str:
    explicit = selection.ids.get('part_role', '')
    if explicit and explicit != 'OTHER':
        return explicit
    semantic = ''
    if obj is not None:
        semantic = str(obj.get('bc_semantic', '') or '')
    if not semantic and component is not None:
        semantic = str(component.get('semantic', '') or '')
    sem_upper = semantic.upper()
    ctype = str(component.get('component_type', '') if component else '').upper()
    params = component.get('parameters', {}) if component else {}

    if 'WINDOW' in sem_upper:
        return 'WINDOW'
    if 'DOOR' in sem_upper or 'ENTRANCE' in sem_upper or 'CANOPY' in sem_upper:
        return 'DOOR'
    if 'ROOF' in sem_upper or ctype == 'ROOF' or bool(params.get('roof_detail_kind')):
        return 'ROOF'
    if any(token in sem_upper for token in ('VEGETATION', 'FOLIAGE', 'TREE', 'SHRUB', 'GRASS', 'PLANTER')) or ctype == 'VEGETATION':
        return 'FOLIAGE'
    if 'FACADE' in sem_upper or 'WALL' in sem_upper or ctype == 'FACADE':
        return 'FACADE'
    return explicit or 'OTHER'


def _is_field_enabled(settings, field: str) -> bool:
    if field in ('roof_access', 'roof_tank', 'roof_equipment', 'roof_screens', 'roof_walkway'):
        return settings.slope == 0 and settings.roof_design != 'MINIMAL'
    if field in ('texture_scale', 'texture_strength', 'texture_width', 'texture_height', 'texture_relief', 'texture_rotation'):
        if field == 'texture_relief' and settings.wall_texture in ('IMAGE', 'TRIM'):
            return bool(settings.texture_height_image)
        return settings.wall_texture != 'SMOOTH'
    if field == 'texture_grout':
        return settings.wall_texture in ('BRICK', 'STONE', 'TILE')
    if field == 'texture_contrast':
        return settings.wall_texture not in ('SMOOTH', 'IMAGE', 'TRIM')
    if field in ('texture_variation', 'color', 'material_mapping'):
        return settings.wall_texture not in ('IMAGE', 'TRIM')
    if field == 'texture_normal_strength':
        return bool(settings.texture_normal_image)
    if field == 'wall_roughness' and settings.wall_texture in ('IMAGE', 'TRIM'):
        return not bool(settings.texture_roughness_image)
    if field == 'roof_color':
        return settings.wall_texture != 'TRIM'
    if field in ('trim_rows', 'trim_padding'):
        return settings.wall_texture == 'TRIM'
    if field in ('vegetation_scale', 'vegetation_variation', 'vegetation_palette', 'vegetation_quality', 'vegetation_planters'):
        return settings.vegetation_style in ('URBAN', 'PAINTERLY')
    if field in ('vegetation_density', 'vegetation_wind'):
        return settings.vegetation_style == 'PAINTERLY'
    return True


def _draw_control_prop(container, settings, field: str) -> None:
    from building_creator.ui.controls import CONTROLS, label
    row = container.row()
    row.enabled = _is_field_enabled(settings, field)
    if field in CONTROLS:
        row.prop(settings, field, text=label(field, settings.language))
    else:
        row.prop(settings, field)


def _filter_group_fields(settings, tab: str, english: str, fields: tuple[str, ...]) -> tuple[str, ...] | None:
    if tab == 'LANDSCAPE':
        classic = settings.vegetation_style == 'CLASSIC'
        filtered = tuple(
            f for f in fields
            if not (
                (classic and f in (
                    'vegetation_kind', 'vegetation_tree_weight', 'vegetation_shrub_weight',
                    'vegetation_grass_weight', 'vegetation_scale', 'vegetation_variation',
                    'vegetation_tree_height', 'vegetation_tree_width', 'vegetation_shrub_scale',
                    'vegetation_grass_scale', 'vegetation_planters', 'vegetation_planter_height',
                    'vegetation_palette', 'vegetation_quality', 'vegetation_seed',
                ))
                or (f.endswith('_weight') and settings.vegetation_kind != 'MIXED')
                or (f in ('vegetation_density', 'vegetation_wind') and settings.vegetation_style != 'PAINTERLY')
                or (f == 'vegetation_planter_height' and not settings.vegetation_planters)
                or (f in ('vegetation_tree_height', 'vegetation_tree_width') and settings.vegetation_kind not in ('MIXED', 'TREE'))
                or (f == 'vegetation_shrub_scale' and settings.vegetation_kind not in ('MIXED', 'SHRUB'))
                or (f == 'vegetation_grass_scale' and settings.vegetation_kind not in ('MIXED', 'GRASS'))
            )
        )
        return filtered or None
    if tab == 'SURFACE':
        if english == 'Image channels' and (settings.surface_version < 2 or settings.wall_texture not in ('IMAGE', 'TRIM')):
            return None
        if english == 'Toon shading' and (settings.surface_version < 2 or settings.material_style != 'NPR'):
            return None
        if english == 'Wall finish' and settings.surface_version == 1:
            return ('surface_version', 'wall_texture', 'texture_scale', 'texture_strength')
    return fields


def _draw_city_placement_bar(layout, context, selection: SelectionContext, ko: bool, busy: bool) -> bool:
    """Draw city placement tools and inline 1-click scope unlock.

    Returns True when editing may proceed, or False when waiting for scope choice.
    """
    from building_creator.operators.city import selected as city_selected
    from building_creator.blender.adapters.city import load_city

    city_settings = context.scene.bc_city
    obj = city_selected(context)

    place_box = layout.box()
    header = place_box.row(align=True)
    header.label(
        text='배치 조작 · 선택한 건물 1채' if ko else 'Placement Tools · Selected Building',
        icon='OUTLINER_OB_GROUP_INSTANCE',
    )
    manip = place_box.row(align=True)
    manip.enabled = not busy and not city_settings.active and obj is not None
    manip.operator('building_creator.city_place', text='이동 (G)' if ko else 'Move (G)', icon='EMPTY_ARROWS').mode = 'MOVE'
    manip.operator('building_creator.city_place', text='회전 (R)' if ko else 'Rotate (R)', icon='LOOP_BACK').mode = 'ROTATE'
    manip.operator('building_creator.city_place', text='복제' if ko else 'Duplicate', icon='DUPLICATE').mode = 'DUPLICATE'

    del_sub = manip.row(align=True)
    del_sub.enabled = not busy and obj is not None
    del_sub.operator('building_creator.city_change', text='삭제' if ko else 'Delete', icon='TRASH').action = 'DELETE'

    if _has_manual_city_transform(obj):
        accept_row = place_box.row()
        accept_row.enabled = not busy
        accept_row.operator(
            'building_creator.city_change',
            text='현 위치 반영' if ko else 'Accept current transform',
            icon='IMPORT',
        ).action = 'ACCEPT_TRANSFORM'

    shared_total = max(1, selection.shared_count)
    if selection.shared_count > 1 or not selection.scope_ready:
        scope_box = layout.box()
        if selection.shared_count > 1:
            prompt = (
                f'이 설계를 공유하는 건물이 {selection.shared_count}채 있습니다. 어떻게 바꿀까요?'
                if ko else f'{selection.shared_count} buildings share this design. How would you like to edit?'
            )
        else:
            prompt = (
                '편집 방식을 선택하면 아래 설정이 바로 열립니다.'
                if ko else 'Choose an edit mode below to unlock building settings immediately.'
            )
        scope_box.label(text=prompt, icon='LINKED' if selection.shared_count > 1 else 'INFO')

        btn_row = scope_box.row(align=True)
        btn_row.scale_y = 1.25
        btn_row.enabled = not busy and obj is not None
        op_one = btn_row.operator(
            'building_creator.city_edit',
            text='이 건물 1채만 수정' if ko else 'This building only',
            icon='DUPLICATE',
            depress=(selection.scope_ready and selection.scope_mode == 'ONE'),
        )
        op_one.scope = 'ONE'

        op_all = btn_row.operator(
            'building_creator.city_edit',
            text=(f'전체({shared_total}채) 함께 수정' if ko else f'All ({shared_total}) together'),
            icon='LINKED',
            depress=(selection.scope_ready and selection.scope_mode == 'ALL'),
        )
        op_all.scope = 'ALL'

        if selection.scope_ready and obj is not None:
            city = load_city(context.scene)
            if city is not None:
                from building_creator.blender.design_edit_scope import impact_label, preview_scope
                try:
                    info = preview_scope(
                        context.scene,
                        city,
                        obj.get('bc_city_placement_id'),
                        obj.get('bc_city_design_id'),
                        selection.scope_mode if selection.scope_mode in ('ONE', 'ALL') else city_settings.edit_scope,
                    )
                    scope_box.label(text=impact_label(info, ko), icon='CHECKMARK')
                except ValueError:
                    pass

        if not selection.scope_ready:
            swap_box = layout.box()
            swap_row = swap_box.row(align=True)
            swap_row.enabled = not busy
            swap_row.operator(
                'building_creator.preset_browser',
                text='다른 건물 프리셋으로 교체' if ko else 'Replace with another preset',
                icon='ASSET_MANAGER',
            ).mode = 'CITY'
            swap_row.operator(
                'building_creator.city_action',
                text='목록 설계로 교체' if ko else 'Replace from catalog',
                icon='FILE_REFRESH',
            ).action = 'REPLACE'
            return False

    return True


def _draw_pending_and_warnings(
    layout,
    settings,
    blueprint,
    doc: dict,
    selection: SelectionContext,
    bid: str,
    ko: bool,
    busy: bool,
) -> dict:
    from building_creator.blender.property_groups.settings import parameter_values

    changes = {
        key: value
        for key, value in parameter_values(settings, doc['parameters']).items()
        if key not in doc['parameters'] or value != doc['parameters'][key]
    }
    if changes:
        pend_box = layout.box()
        pend_box.label(
            text=(f'수정한 항목 {len(changes)}개 대기 중' if ko else f'{len(changes)} pending change(s) ready'),
            icon='FILE_REFRESH',
        )
        primary = pend_box.row(align=True)
        primary.scale_y = 1.3
        primary.enabled = not busy
        apply_op = primary.operator(
            'building_creator.generate',
            text='변경 적용' if ko else 'Apply changes',
            icon='CHECKMARK',
        )
        apply_op.new_building = False

        secondary = pend_box.row(align=True)
        secondary.enabled = not busy
        sandbox_op = secondary.operator(
            'building_creator.generate',
            text='임시 장면 미리보기' if ko else 'Preview in temp scene',
            icon='SCENE_DATA',
        )
        sandbox_op.preview_mode = 'SANDBOX'
        secondary.operator(
            'building_creator.design_load',
            text='되돌리기' if ko else 'Revert',
            icon='LOOP_BACK',
        )

    omitted = blueprint.extension('org.buildingcreator.architecture', {}).get('omitted', [])
    if omitted or selection.smart_fixes:
        warn_box = layout.box()
        if omitted:
            warn_box.label(
                text=(
                    f'공간 여유가 부족해 자동 생략된 부품 {len(omitted)}개'
                    if ko else f'{len(omitted)} component(s) omitted for clearance'
                ),
                icon='INFO',
            )
            for item in omitted[:3]:
                reason_code = item.get('reason', '')
                reason_label = _OMISSION_REASONS_KO.get(reason_code, reason_code) if ko else reason_code
                warn_box.label(text=f"• {item.get('face', '')} · {item.get('floor', '')}층: {reason_label}")
            if len(omitted) > 3:
                warn_box.label(text=(f'외 {len(omitted) - 3}개 항목' if ko else f'+ {len(omitted) - 3} more'))
        if selection.smart_fixes:
            fix_col = warn_box.column(align=True)
            fix_col.enabled = not busy
            for fix in selection.smart_fixes:
                fix_op = fix_col.operator(
                    'building_creator.smart_fix',
                    text=fix.label_ko if ko else fix.label_en,
                    icon=fix.icon or 'TOOL_SETTINGS',
                )
                fix_op.fix_id = fix.fix_id
                fix_op.target_id = fix.target_id or bid

    return changes


def _draw_part_card(
    layout,
    context,
    settings,
    blueprint,
    selection: SelectionContext,
    bid: str,
    obj,
    component: dict | None,
    changes: dict,
    ko: bool,
    busy: bool,
) -> None:
    part_role = _infer_part_role(selection, obj, component)
    title_ko, title_en = _PART_TITLES.get(part_role, _PART_TITLES['OTHER'])

    top_row = layout.row(align=True)
    top_row.scale_y = 1.15
    nav = top_row.operator(
        'building_creator.hub_navigate',
        text='⬅ 건물 전체 편집으로 줌아웃' if ko else '⬅ Zoom out to whole building',
        icon='LOOP_BACK',
    )
    nav.action = 'ZOOM_BUILDING'
    nav.target_id = bid

    card = layout.box()
    card.label(text=title_ko if ko else title_en, icon='OBJECT_DATA')
    if component is not None:
        sem_text = component.get('semantic', '')
        if sem_text:
            card.label(text=f"{'선택 부품' if ko else 'Selected'}: {sem_text}")

    if part_role == 'WINDOW':
        act_col = card.column(align=True)
        act_col.enabled = not busy
        act_col.operator(
            'building_creator.kit_window',
            text='이 창문만 다른 디자인으로 교체' if ko else 'Replace only this window design',
            icon='FILE_REFRESH',
        )
        if changes and settings.architectural_style != 'LEGACY':
            card.label(
                text='단일 창 교체 전에는 위 대기 변경을 먼저 적용하거나 되돌리세요.' if ko else 'Apply or revert pending edits before replacing one window.',
                icon='INFO',
            )
        ent_op = act_col.operator(
            'building_creator.kit_face',
            text='이 벽면으로 건물 출입구 옮기기' if ko else 'Move building entrance to this wall',
            icon='HOME',
        )
        ent_op.action = 'ENTRANCE'

        grid = card.column(align=True)
        grid.use_property_split = True
        grid.use_property_decorate = False
        if settings.architectural_style != 'LEGACY':
            _draw_control_prop(grid, settings, 'kit_window_module')
            _draw_control_prop(grid, settings, 'kit_bay_width')
        for field in ('window_width', 'window_height', 'frame'):
            _draw_control_prop(grid, settings, field)
        if settings.architectural_style == 'LEGACY':
            _draw_control_prop(grid, settings, 'mullions')

    elif part_role == 'DOOR':
        p_row = card.row(align=True)
        p_row.enabled = not busy
        p_row.operator(
            'building_creator.design_preset',
            text='유형별 상세 출입구' if ko else 'Detailed profile entrance',
            icon='PRESET',
        ).preset = 'ENTRANCE'

        grid = card.column(align=True)
        grid.use_property_split = True
        grid.use_property_decorate = False
        for field in ('door_design', 'door_width', 'door_height', 'entrance_canopy', 'entrance_bay', 'entrance_facade'):
            _draw_control_prop(grid, settings, field)

    elif part_role == 'FACADE':
        ent_row = card.row(align=True)
        ent_row.scale_y = 1.15
        ent_row.enabled = not busy
        ent_op = ent_row.operator(
            'building_creator.kit_face',
            text='지금 클릭한 벽면을 정면 출입구로 지정' if ko else 'Set clicked wall as main entrance',
            icon='HOME',
        )
        ent_op.action = 'ENTRANCE'

        p_row = card.row(align=True)
        p_row.enabled = not busy
        for preset_id, ko_lbl, en_lbl in (
            ('SURFACE_BRICK', '벽돌', 'Brick'),
            ('SURFACE_PLASTER', '미장', 'Plaster'),
            ('SURFACE_CONCRETE', '콘크리트', 'Concrete'),
            ('SURFACE_WOOD', '목재', 'Wood'),
        ):
            p_row.operator('building_creator.design_preset', text=ko_lbl if ko else en_lbl).preset = preset_id

        grid = card.column(align=True)
        grid.use_property_split = True
        grid.use_property_decorate = False
        _draw_control_prop(grid, settings, 'color')
        _draw_control_prop(grid, settings, 'wall_texture')
        if settings.architectural_style != 'LEGACY':
            _draw_control_prop(grid, settings, 'kit_bay_width')
        else:
            _draw_control_prop(grid, settings, 'bays')

    elif part_role == 'ROOF':
        p_row = card.row(align=True)
        p_row.enabled = not busy
        for preset_id, ko_lbl, en_lbl in (
            ('ROOF_RESIDENTIAL', '주거형 평옥상', 'Residential flat'),
            ('ROOF_SERVICE', '설비형 평옥상', 'Service flat'),
        ):
            p_row.operator('building_creator.design_preset', text=ko_lbl if ko else en_lbl).preset = preset_id

        if settings.slope > 0:
            fix_box = card.box()
            fix_box.label(
                text='경사지붕에서는 옥상 구조물이 배치되지 않습니다.' if ko else 'Rooftop modules require a flat (0°) roof.',
                icon='INFO',
            )
            fix_row = fix_box.row()
            fix_row.enabled = not busy
            fix_op = fix_row.operator(
                'building_creator.smart_fix',
                text='평옥상(경사 0°)으로 즉시 전환' if ko else 'Switch to flat roof for modules',
                icon='TOOL_SETTINGS',
            )
            fix_op.fix_id = 'FLAT_ROOF_FOR_MODULES'
            fix_op.target_id = bid

        grid = card.column(align=True)
        grid.use_property_split = True
        grid.use_property_decorate = False
        is_showa_house = (
            settings.architectural_style == 'TOKYO_SHOWA'
            and settings.profile == 'HOUSE'
            and settings.kit_version >= 2
        )
        if is_showa_house:
            _draw_control_prop(grid, settings, 'kit_roof_pitch')
            _draw_control_prop(grid, settings, 'kit_eave')
        else:
            _draw_control_prop(grid, settings, 'slope')
        _draw_control_prop(grid, settings, 'roof_parapet')
        if settings.architectural_style != 'LEGACY' and not is_showa_house:
            _draw_control_prop(grid, settings, 'kit_rooftop')
        for field in ('roof_design', 'roof_access', 'roof_tank', 'roof_equipment'):
            _draw_control_prop(grid, settings, field)

    elif part_role == 'FOLIAGE':
        p_row = card.row(align=True)
        p_row.enabled = not busy
        for preset_id, ko_lbl, en_lbl in (
            ('FOLIAGE_PAINTERLY', '회화형 잎·수풀', 'Painterly leaves'),
            ('FOLIAGE_SOLID', '둥근 수관', 'Solid canopy'),
        ):
            p_row.operator('building_creator.design_preset', text=ko_lbl if ko else en_lbl).preset = preset_id

        grid = card.column(align=True)
        grid.use_property_split = True
        grid.use_property_decorate = False
        _draw_control_prop(grid, settings, 'vegetation_style')
        _draw_control_prop(grid, settings, 'vegetation_scale')
        _draw_control_prop(grid, settings, 'vegetation_palette')

        seed_locked = bool(
            component
            and component.get('extensions', {}).get('org.buildingcreator.authoring', {}).get('seed_locked', False)
        )
        seed_row = card.row()
        seed_row.enabled = not busy and component is not None
        seed_row.operator(
            'building_creator.action',
            text=('식물 변형 시드 잠금 해제' if seed_locked else '이 식물 변형 시드 고정')
            if ko else ('Unlock foliage seed' if seed_locked else 'Lock foliage seed'),
            icon='LOCKED' if seed_locked else 'UNLOCKED',
            depress=seed_locked,
        ).action = 'SEED_LOCK'

    else:
        grid = card.column(align=True)
        grid.use_property_split = True
        grid.use_property_decorate = False
        for field in ('balcony', 'fixture_type', 'frame_color', 'color'):
            _draw_control_prop(grid, settings, field)

    comp_locked = bool(component and component.get('state', {}).get('lock') == 'LOCKED')
    seed_locked = bool(
        component
        and component.get('extensions', {}).get('org.buildingcreator.authoring', {}).get('seed_locked', False)
    )
    prot_box = layout.box()
    prot_box.label(
        text='부품 보호 · 개별 상태 관리' if ko else 'Component Protection & Overrides',
        icon='LOCKED' if comp_locked else 'UNLOCKED',
    )
    lock_row = prot_box.row(align=True)
    lock_row.enabled = not busy and component is not None
    lock_row.operator(
        'building_creator.action',
        text=('부품 잠금 해제' if comp_locked else '부품 잠금') if ko else ('Unlock part' if comp_locked else 'Lock part'),
        icon='LOCKED' if comp_locked else 'UNLOCKED',
        depress=comp_locked,
    ).action = 'COMPONENT_LOCK'
    lock_row.operator(
        'building_creator.action',
        text=('시드 고정 해제' if seed_locked else '시드 고정') if ko else ('Unlock seed' if seed_locked else 'Lock seed'),
        icon='LOCKED' if seed_locked else 'UNLOCKED',
        depress=seed_locked,
    ).action = 'SEED_LOCK'

    override_row = prot_box.row(align=True)
    override_row.enabled = not busy and component is not None
    override_row.operator(
        'building_creator.action',
        text='원래 생성 형상 복원' if ko else 'Restore generated',
        icon='LOOP_BACK',
    ).action = 'RESTORE'
    override_row.operator(
        'building_creator.action',
        text='생성에서 분리' if ko else 'Detach',
        icon='X',
    ).action = 'DETACH'


def _draw_whole_building_card(
    layout,
    context,
    settings,
    blueprint,
    doc: dict,
    bid: str,
    ko: bool,
    busy: bool,
) -> None:
    from building_creator.blender.architecture_ui import draw_kit
    from building_creator.blender.display_environment import load_environment
    from building_creator.ui.controls import GROUPS, hint, search_fields

    preset_box = layout.box()
    p_row = preset_box.row(align=True)
    p_row.scale_y = 1.2
    p_row.enabled = not busy
    p_row.operator(
        'building_creator.preset_browser',
        text='이미지 프리셋 교체' if ko else 'Swap via Cards',
        icon='ASSET_MANAGER',
    ).mode = 'DESIGN'
    p_row.operator(
        'building_creator.save_building_preset',
        text='프리셋 저장' if ko else 'Save Preset',
        icon='PRESET',
    )

    id_box = layout.box()
    display_name = doc.get('metadata', {}).get('display_name', bid)
    id_box.label(
        text=(f'편집 중: {display_name}' if ko else f'Editing: {display_name}'),
        icon='OUTLINER_OB_MESH',
    )
    id_col = id_box.column(align=True)
    id_col.use_property_split = True
    id_col.use_property_decorate = False
    id_col.prop(settings, 'profile', text='1 · 건물 용도' if ko else '1 · Building use')
    id_col.prop(settings, 'architectural_style', text='2 · 건축 양식' if ko else '2 · Architecture')

    if settings.architectural_style != 'LEGACY':
        from building_creator.profiles.architecture import STYLES
        id_box.label(text=STYLES[settings.architectural_style]['scope'], icon='INFO')
        if settings.kit_version < 2:
            up_row = id_box.row()
            up_row.enabled = not busy
            up_row.operator(
                'building_creator.design_preset',
                text='용도별 새 조립 규칙 사용 · 적용 전 검토' if ko else 'Upgrade to v2 assembly kit',
                icon='FILE_REFRESH',
            ).preset = 'UPGRADE_ARCHITECTURE'
        elif settings.profile == 'HOUSE' and settings.architectural_style == 'TOKYO_SHOWA':
            id_box.label(text='쇼와 주택: 주거 현관·목재 창호·경사지붕')
        if settings.profile not in ('APARTMENT', 'HOUSE', 'CUSTOM'):
            id_box.label(text='이 양식은 주거·상가 복합 용도만 지원합니다.', icon='ERROR')

    if settings.mode != 'AUTO':
        id_box.label(
            text='수동·정확 모드: 자동 배치를 다시 계산하지 않습니다.' if ko else 'Manual/Exact mode preserves explicit layout.',
            icon='INFO',
        )
    locked_stages = sum(s.get('state') == 'LOCKED' for s in doc.get('stage_graph', {}).get('nodes', {}).values())
    if locked_stages:
        id_box.label(
            text=(f'잠긴 단계 {locked_stages}개 · 전문가 도구에서 확인' if ko else f'{locked_stages} locked stage(s)'),
            icon='LOCKED',
        )

    pill_grid = layout.grid_flow(row_major=True, columns=3, even_columns=True, align=True)
    for tab_key, ko_lbl, en_lbl in (
        ('BUILDING', '크기·형태', 'Size'),
        ('OPENINGS', '창문·현관', 'Openings'),
        ('ROOF', '옥상·지붕', 'Rooftop'),
        ('LANDSCAPE', '주변 조경', 'Plants'),
        ('SURFACE', '벽·재질', 'Surface'),
        ('FINISH', '조명·출력', 'Finish'),
    ):
        pill_grid.prop_enum(settings, 'design_tab', tab_key, text=ko_lbl if ko else en_lbl)

    filter_row = layout.row(align=True)
    filter_row.prop(settings, 'search', text='', icon='VIEWZOOM')
    filter_row.prop(settings, 'show_detail_props', text='', icon='PREFERENCES')
    filter_row.prop(settings, 'show_control_help', text='', icon='QUESTION')

    tab = settings.design_tab
    kit_handled = draw_kit(layout, settings, tab, ko) if not settings.search else False

    if not settings.search and not kit_handled and tab in ('ROOF', 'LANDSCAPE', 'OPENINGS', 'SURFACE'):
        qrow = layout.row(align=True)
        qrow.enabled = not busy
        choices = (
            (('SURFACE_BRICK', '벽돌', 'Brick'), ('SURFACE_PLASTER', '미장', 'Plaster'),
             ('SURFACE_CONCRETE', '콘크리트', 'Concrete'), ('SURFACE_WOOD', '목재', 'Wood'))
            if tab == 'SURFACE' else
            (('ROOF_RESIDENTIAL', '주거형 평옥상', 'Residential'), ('ROOF_SERVICE', '설비형 평옥상', 'Service'))
            if tab == 'ROOF' else
            (('FOLIAGE_PAINTERLY', '회화형 잎·수풀', 'Painterly leaves'), ('FOLIAGE_SOLID', '둥근 수관', 'Solid canopy'))
            if tab == 'LANDSCAPE' else
            (('ENTRANCE', '유형별 상세 출입구', 'Detailed entrance'),)
        )
        for preset_key, ko_lbl, en_lbl in choices:
            qrow.operator('building_creator.design_preset', text=ko_lbl if ko else en_lbl).preset = preset_key
        if tab == 'LANDSCAPE':
            layout.label(
                text='잎 표현만 변경 · 배치와 크기는 유지' if ko else 'Appearance only · keeps layout and dimensions',
                icon='INFO',
            )

    groups = (
        (('Search results', '검색 결과', tuple(search_fields(settings.search))),)
        if settings.search else (() if kit_handled else GROUPS.get(tab, ()))
    )
    for english, korean, raw_fields in groups:
        fields = raw_fields if settings.search else _filter_group_fields(settings, tab, english, raw_fields)
        if not fields:
            continue
        box = layout.box()
        box.label(text=korean if ko else english)

        basic_limit = len(fields) if settings.search else 4
        primary_fields = fields[:basic_limit]
        secondary_fields = fields[basic_limit:]

        grid = box.column(align=True)
        grid.use_property_split = True
        grid.use_property_decorate = False
        for field in primary_fields:
            _draw_control_prop(grid, settings, field)

        if secondary_fields:
            more_row = box.row()
            more_row.prop(
                settings,
                'show_detail_props',
                text=(
                    (f'세부 설정 접기 ({len(secondary_fields)}개)' if settings.show_detail_props else f'세부 설정 더보기 ({len(secondary_fields)}개)')
                    if ko else
                    (f'Hide detailed controls ({len(secondary_fields)})' if settings.show_detail_props else f'Show detailed controls ({len(secondary_fields)})')
                ),
                icon='DISCLOSURE_TRI_DOWN' if settings.show_detail_props else 'DISCLOSURE_TRI_RIGHT',
                emboss=False,
            )
            if settings.show_detail_props:
                sec_grid = box.column(align=True)
                sec_grid.use_property_split = True
                sec_grid.use_property_decorate = False
                for field in secondary_fields:
                    _draw_control_prop(sec_grid, settings, field)

        if settings.show_control_help and fields:
            message = hint(fields[0], settings.language)
            for line in textwrap.wrap(message, 32 if ko else 46):
                box.label(text=line)

    if not settings.search:
        authoring = blueprint.extension('org.buildingcreator.authoring', {})
        if tab == 'ROOF':
            info = authoring.get('roof_layout', {})
            if settings.slope and settings.roof_design != 'MINIMAL':
                rfix = layout.box()
                rfix.label(
                    text='옥상 구조물은 경사 0°에서 배치됩니다.' if ko else 'Roof modules require zero slope.',
                    icon='INFO',
                )
                fop = rfix.operator(
                    'building_creator.smart_fix',
                    text='평옥상(경사 0°)으로 전환' if ko else 'Switch to flat roof (0°)',
                    icon='TOOL_SETTINGS',
                )
                fop.fix_id = 'FLAT_ROOF_FOR_MODULES'
                fop.target_id = bid
            if info.get('omitted'):
                layout.label(
                    text=(
                        f"저장 결과: 공간 부족 {len(info['omitted'])}개 제외"
                        if ko else f"Saved result: {len(info['omitted'])} modules did not fit"
                    ),
                    icon='INFO',
                )
        if tab == 'LANDSCAPE':
            if settings.vegetation == 0:
                layout.label(
                    text='조경 구역 수를 늘린 뒤 변경 적용을 누르세요.' if ko else 'Increase planting groups, then Apply changes.',
                    icon='INFO',
                )
            metrics = authoring.get('vegetation_placement', {}).get('metrics', {})
            if metrics:
                layout.label(
                    text=(
                        f"저장 결과: {metrics['accepted']} / {metrics['requested']} 구역"
                        if ko else f"Saved placement: {metrics['accepted']} / {metrics['requested']} groups"
                    )
                )
                if metrics['accepted'] < metrics['requested']:
                    layout.label(
                        text='공간 부족: 식재 띠를 넓히거나 식물 크기를 줄이세요.' if ko else 'More band width or smaller plants will fit more groups.',
                        icon='INFO',
                    )
        if tab == 'SURFACE':
            if settings.surface_version == 1:
                layout.label(
                    text='기존 재질 · 위 프리셋으로 새 시스템을 적용하세요.' if ko else 'Legacy material · choose a preset to upgrade.',
                    icon='INFO',
                )
            if settings.wall_texture in ('IMAGE', 'TRIM'):
                layout.operator('building_creator.refresh_surface_images', icon='FILE_REFRESH')
            if settings.material_style == 'NPR' and settings.toon_lighting == 'SCENE':
                layout.label(
                    text='장면 조명 툰 셰이딩은 Eevee 전용입니다.' if ko else 'Scene-light toon shading requires Eevee.',
                    icon='INFO',
                )
        if tab == 'FINISH':
            fin_col = layout.column(align=True)
            fin_col.enabled = not busy
            fin_col.operator(
                'building_creator.inspect',
                text='메시·성능 확인' if ko else 'Review mesh budgets',
                icon='VIEWZOOM',
            ).kind = 'PERFORMANCE'
            fin_col.operator(
                'building_creator.action',
                text='편집 상태 스냅샷 저장' if ko else 'Save editable snapshot',
                icon='BOOKMARKS',
            ).action = 'SNAPSHOT'
            fin_col.operator(
                'building_creator.export',
                text='GLB / FBX / Blend 내보내기' if ko else 'Export GLB / FBX / Blend',
                icon='EXPORT',
            )

    cta_box = layout.box()
    cta_col = cta_box.column(align=True)
    cta_col.enabled = not busy
    if load_environment(context.scene) is None and not context.scene.get('bc_city_design_id'):
        cta_col.operator(
            'building_creator.city_action',
            text='이 건물을 배치 목록에 넣고 거리 만들기' if ko else 'Add to placement catalog & build street',
            icon='ADD',
        ).action = 'ADD'
    next_row = cta_col.row()
    next_row.scale_y = 1.2
    next_op = next_row.operator(
        'building_creator.hub_navigate',
        text='다음 단계: 3 · 조명·완성 연출 →' if ko else 'Next: 3 · Lighting & Finishing →',
        icon='WORLD',
    )
    next_op.action = 'STAGE'
    next_op.stage = 'LOOK_EXPORT'


def draw_building_card(
    layout,
    context,
    selection: SelectionContext,
    draft: DraftStatus | None = None,
) -> None:
    """Render Stage 2 building / part editing card for the unified hub."""
    from building_creator.blender.adapters.execution import load_blueprint
    from building_creator.operators.building import authoring_scene, selected_component_object, selected_id
    from building_creator.operators.jobs import generation_running

    scene = context.scene
    if scene.get('bc_preview'):
        ko_prev = getattr(getattr(scene, 'bc_settings', None), 'language', 'KO') == 'KO'
        banner = layout.box()
        banner.label(
            text='미리보기 장면 (읽기 전용) · 편집 장면으로 돌아가세요' if ko_prev else 'Preview scene (read-only) · return to edit',
            icon='INFO',
        )
        banner.operator(
            'building_creator.action',
            text='편집 장면으로 돌아가기' if ko_prev else 'Return to authoring scene',
            icon='LOOP_BACK',
        ).action = 'RETURN_SOURCE'
        return

    bid = selection.ids.get('building_id') or selection.ids.get('design_id') or selected_id(context) or ''
    work_scene = authoring_scene(context, bid or None)
    settings = work_scene.bc_settings
    ko = settings.language == 'KO'
    busy = generation_running()

    if selection.kind == 'CITY_BUILDING':
        if not _draw_city_placement_bar(layout, context, selection, ko, busy):
            return
    elif not selection.scope_ready:
        if not _draw_city_placement_bar(layout, context, selection, ko, busy):
            return

    blueprint = load_blueprint(bid) if bid else None
    if blueprint is None:
        empty_box = layout.box()
        empty_box.label(
            text='편집할 건물 설계 데이터를 아직 준비하지 않았습니다.' if ko else 'Building blueprint is not ready yet.',
            icon='INFO',
        )
        row = empty_box.row(align=True)
        row.enabled = not busy
        row.prop(settings, 'new_profile', text='')
        create_op = row.operator('building_creator.generate', text='새 건물 만들기' if ko else 'Create building', icon='ADD')
        create_op.new_building = True
        create_op.create_profile = settings.new_profile
        return

    if settings.building_id != bid:
        meta = blueprint.project('metadata').get('metadata', {})
        bname = meta.get('display_name', bid)
        load_box = layout.box()
        load_box.label(
            text=(f'선택한 건물: {bname}' if ko else f'Selected building: {bname}'),
            icon='OUTLINER_OB_MESH',
        )
        load_row = load_box.row()
        load_row.scale_y = 1.3
        load_row.enabled = not busy
        load_row.operator(
            'building_creator.design_load',
            text='이 건물 설정 불러와 편집 시작' if ko else 'Load this building to start editing',
            icon='IMPORT',
        )
        return

    zoom_row = layout.row(align=True)
    zoom_row.scale_y = 1.15
    zoom_row.prop(settings, 'selection_zoom', expand=True)

    doc = blueprint.project('metadata', 'parameters', 'stage_graph')
    changes = _draw_pending_and_warnings(layout, settings, blueprint, doc, selection, bid, ko, busy)

    obj = selected_component_object(context, bid, work_scene)
    cid = selection.ids.get('component_id') or (obj.get('bc_component_id') if obj is not None else None)
    component = blueprint.component(cid) if cid else None
    is_subpart_component = bool(
        component is not None and component.get('component_type') not in ('MASSING', 'FOOTPRINT')
    )

    if selection.kind == 'BUILDING_PART' or (settings.selection_zoom == 'PART' and is_subpart_component):
        _draw_part_card(layout, context, settings, blueprint, selection, bid, obj, component, changes, ko, busy)
        return

    if settings.selection_zoom == 'PART' and not is_subpart_component:
        hint_box = layout.box()
        hint_box.label(
            text='뷰포트에서 창문·출입문·벽면·옥상·조경 부품을 직접 클릭해 보세요.'
            if ko else 'Click a window, door, wall, roof, or plant directly in the 3D Viewport.',
            icon='VIEWZOOM',
        )
        if selection.kind == 'CITY_BUILDING':
            hint_box.label(
                text='도시 배치 인스턴스는 아래 카테고리에서 창문·옥상·외벽을 바로 조절할 수 있습니다.'
                if ko else 'Placed city instances can be adjusted by category below.',
                icon='INFO',
            )

    _draw_whole_building_card(layout, context, settings, blueprint, doc, bid, ko, busy)
