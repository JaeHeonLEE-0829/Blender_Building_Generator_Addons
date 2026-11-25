"""Stage 1 ('1 · 큰 그림') Start Deck for instant 1-click real-3D scene creation.

All draw helpers are strictly read-only over Blender scene state and documents.
"""
from __future__ import annotations

from building_creator.blender.adapters.city import load_city
from building_creator.blender.display_environment import load_environment
from building_creator.ui.hub.contracts import DraftStatus, SelectionContext, wrap_text


_THEME_ROWS: tuple[tuple[tuple[str, str, str, str], tuple[str, str, str, str]], ...] = (
    (
        ('HILLSIDE_VILLAGE', '언덕 마을', 'Hillside Village', 'HOME'),
        ('COMMERCIAL_STREET', '상업 거리', 'Commercial Street', 'MOD_BUILD'),
    ),
    (
        ('COUNTRYSIDE_FARM', '시골 농가', 'Countryside', 'MESH_GRID'),
        ('SEA_COAST', '바닷가 해변', 'Sea & Coast', 'MOD_OCEAN'),
    ),
    (
        ('MOUNTAIN_PASS', '산악 능선', 'Mountain Pass', 'RNDCURVE'),
        ('VALLEY_STREAM', '계곡·폭포', 'Valley Stream', 'FORCE_WIND'),
    ),
    (
        ('GREEN_PARK', '녹지 공원', 'Green Park', 'OUTLINER_OB_FORCE_FIELD'),
        ('INDUSTRIAL_DISTRICT', '공단 구역', 'Industrial', 'SETTINGS'),
    ),
)

_STANDALONE_ROWS: tuple[tuple[tuple[str, str, str, str], tuple[str, str, str, str]], ...] = (
    (
        ('STANDALONE_HOUSE', '단독 주택', 'House', 'HOME'),
        ('STANDALONE_APARTMENT', '아파트', 'Apartment', 'MOD_ARRAY'),
    ),
    (
        ('STANDALONE_SHOP', '상가·복합', 'Mixed Shop', 'MOD_BUILD'),
        ('STANDALONE_TRADITIONAL', '전통 건축', 'Traditional', 'SURFACE_NCURVE'),
    ),
)


def _is_scene_non_empty(context, env_doc, selection: SelectionContext | None) -> bool:
    if selection is not None and selection.kind and selection.kind != 'EMPTY_SCENE':
        return True
    if env_doc is not None:
        return True
    city_doc = load_city(context.scene)
    if city_doc is not None and bool(city_doc.data.get('placements')):
        return True
    return bool(context.scene.bc_settings.building_id)


def draw_start_deck(
    layout,
    context,
    selection: SelectionContext | None,
    draft: DraftStatus | None,
) -> None:
    """Draw the instant real-3D Start Deck for Stage 1 ('1 · 큰 그림')."""
    scene = context.scene
    settings = scene.bc_settings
    s = scene.bc_environment
    ko = settings.language == 'KO'
    width = context.region.width if context.region else 280

    env_doc = load_environment(scene)
    env_exists = env_doc is not None
    scene_has_content = _is_scene_non_empty(context, env_doc, selection)

    root = layout.column(align=False)
    root.enabled = not s.busy and not settings.job_running

    hero = root.box()
    hero.label(
        text='원클릭 큰 그림 즉시 생성' if ko else '1-Click Instant Scene Generation',
        icon='WORLD',
    )
    wrap_text(
        hero,
        '풍경 카드를 누르면 가짜 도면 없이 곧바로 실제 3D 지형·도로·건물이 완성됩니다.'
        if ko else 'Click any card to immediately build real 3D terrain, roads, and buildings.',
        width,
    )

    style_row = hero.row(align=True)
    style_row.prop(s, 'expression', expand=True)

    themes_col = hero.column(align=True)
    active_theme = getattr(settings, 'last_theme_key', '')
    for left_item, right_item in _THEME_ROWS:
        row = themes_col.row(align=True)
        row.scale_y = 1.3
        for preset_key, label_ko, label_en, icon_name in (left_item, right_item):
            op = row.operator(
                'building_creator.quick_start',
                text=label_ko if ko else label_en,
                icon=icon_name,
                depress=(env_exists and active_theme == preset_key),
            )
            op.preset_key = preset_key

    terrain_only_row = themes_col.row(align=True)
    terrain_only_row.scale_y = 1.15
    terrain_only_op = terrain_only_row.operator(
        'building_creator.quick_start',
        text='건물 없는 기본 지형·도로만 시작' if ko else 'Terrain & Roads Only',
        icon='MESH_GRID',
        depress=(env_exists and active_theme == 'SINGLE_TERRAIN'),
    )
    terrain_only_op.preset_key = 'SINGLE_TERRAIN'

    if env_exists:
        reroll_box = hero.box()
        reroll_row = reroll_box.row(align=True)
        reroll_row.scale_y = 1.3
        reseed_op = reroll_row.operator(
            'building_creator.quick_start',
            text='다른 배치 모양 다시 뽑기 (시드 변경)' if ko else 'Roll Another Layout (New Seed)',
            icon='FILE_REFRESH',
        )
        reseed_op.preset_key = 'RESEED_ENVIRONMENT'

        refine_row = reroll_box.row(align=True)
        refine_row.scale_y = 1.35
        nav_op = refine_row.operator(
            'building_creator.hub_navigate',
            text='2 · 클릭해서 세부 다듬기 시작' if ko else '2 · Click & Refine Scene',
            icon='RESTRICT_SELECT_OFF',
            depress=True,
        )
        nav_op.action = 'STAGE'
        nav_op.stage = 'REFINE'

    preset_box = root.box()
    preset_box.label(
        text='저장된 이미지 프리셋에서 고르기' if ko else 'Saved Image Presets',
        icon='IMAGE_DATA',
    )
    preset_row = preset_box.row(align=True)
    preset_row.scale_y = 1.25
    village_browser = preset_row.operator(
        'building_creator.preset_browser',
        text='마을 프리셋' if ko else 'Village Presets',
        icon='IMAGE_DATA',
    )
    village_browser.mode = 'VILLAGE' if env_exists else 'ENVIRONMENT'

    city_browser = preset_row.operator(
        'building_creator.preset_browser',
        text='건물 프리셋' if ko else 'Building Presets',
        icon='ASSET_MANAGER',
    )
    city_browser.mode = 'CITY'

    standalone_box = root.box()
    standalone_box.label(
        text='지형 없이 건물 한 채만 바로 짓기' if ko else 'Standalone Building Only',
        icon='HOME',
    )
    bldg_grid = standalone_box.column(align=True)
    for left_item, right_item in _STANDALONE_ROWS:
        row = bldg_grid.row(align=True)
        row.scale_y = 1.25
        for preset_key, label_ko, label_en, icon_name in (left_item, right_item):
            op = row.operator(
                'building_creator.quick_start',
                text=label_ko if ko else label_en,
                icon=icon_name,
            )
            op.preset_key = preset_key

    factory_row = bldg_grid.row(align=True)
    factory_row.scale_y = 1.15
    factory_op = factory_row.operator(
        'building_creator.quick_start',
        text='공장·창고 단독 건물' if ko else 'Factory / Warehouse',
        icon='MOD_SOLIDIFY',
    )
    factory_op.preset_key = 'STANDALONE_FACTORY'

    if scene_has_content and not env_exists:
        manage_box = root.box()
        continue_row = manage_box.row(align=True)
        continue_row.scale_y = 1.25
        nav_op = continue_row.operator(
            'building_creator.hub_navigate',
            text='2 · 클릭 편집 단계로 이동' if ko else 'Go to 2 · Click & Refine',
            icon='RESTRICT_SELECT_OFF',
        )
        nav_op.action = 'STAGE'
        nav_op.stage = 'REFINE'
        manage_box.operator(
            'building_creator.clear_scene',
            text='현재 장면 건물 초기화' if ko else 'Clear Scene Buildings',
            icon='TRASH',
        )
