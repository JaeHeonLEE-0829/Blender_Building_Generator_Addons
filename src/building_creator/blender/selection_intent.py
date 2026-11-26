"""Read-only selection intent classification, draft status aggregation, and guided sync.

`classify_selection` and `active_draft_status` are pure observers safe to call inside
`Panel.draw(context)` without mutating any Blender RNA, ID properties, or documents.
"""
from __future__ import annotations

from collections import OrderedDict
import math
import re
import bpy
from bpy.app.handlers import persistent
from bpy.props import EnumProperty, StringProperty

from building_creator.blender import display_environment
from building_creator.ui.hub.contracts import (
    BreadcrumbItem,
    DraftStatus,
    SelectionContext,
    SmartFixOption,
)

_ENV_READ_CACHE: OrderedDict[tuple[int, str], object] = OrderedDict()
_CITY_READ_CACHE: OrderedDict[tuple[int, str], object] = OrderedDict()
_SELECTION_MEMO: OrderedDict[tuple, SelectionContext] = OrderedDict()


def _clear_read_caches() -> None:
    _ENV_READ_CACHE.clear()
    _CITY_READ_CACHE.clear()
    _SELECTION_MEMO.clear()

_ID_TOKEN_RE = re.compile(
    r'\b(?:env|vlg|gnd|groundref|region|road|rdpt|rdseg|parcel|fenc|fpart|fed|'
    r'plc|bldg|city|site|cmp|bind|ast|anc|port|clr|junc|xng|brdg|wnod|wedg|'
    r'cst|yrd|fac|uspan|uwire|cset|cscene|ctail|csrc|ptx|vpreset)_[A-Za-z0-9_-]+\b'
)
_HEX_RE = re.compile(r'\b[0-9a-f]{12,64}\b', re.IGNORECASE)
_DUP_SUFFIX_RE = re.compile(r'\.\d{3,}$')

_FACILITY_LABELS_KO = {
    'VENDING_DRINK': '음료 자판기',
    'VENDING_CUP': '컵 자판기',
    'BENCH': '벤치',
    'BIN': '쓰레기통',
    'STREETLIGHT': '가로등',
}

_FACILITY_LABELS_EN = {
    'VENDING_DRINK': 'Drink vending machine',
    'VENDING_CUP': 'Cup vending machine',
    'BENCH': 'Bench',
    'BIN': 'Trash bin',
    'STREETLIGHT': 'Streetlight',
}

_REGION_KIND_KO = {
    'RESIDENTIAL': '거주 구역',
    'COMMERCIAL': '상업 구역',
    'INDUSTRIAL': '공단 구역',
    'COUNTRYSIDE': '시골 구역',
    'SEA': '해안 구역',
    'VALLEY': '계곡 구역',
    'MOUNTAIN': '산악 구역',
    'GREEN': '녹지 구역',
}


def _safe_load_environment(scene):
    try:
        scoped = display_environment._scope.get()
        if scoped is not None and scoped[0] == scene.as_pointer():
            return scoped[1]
        raw = scene.get('bc_environment_document')
        if not raw:
            return None
        key = (scene.as_pointer(), raw)
        if key in _ENV_READ_CACHE:
            _ENV_READ_CACHE.move_to_end(key)
            return _ENV_READ_CACHE[key]
        loaded = display_environment.load_environment(scene)
        _ENV_READ_CACHE[key] = loaded
        while len(_ENV_READ_CACHE) > 3:
            _ENV_READ_CACHE.popitem(last=False)
        return loaded
    except Exception:
        return None


def _safe_load_city(scene):
    try:
        raw = scene.get('bc_city_document')
        if not raw:
            return None
        key = (scene.as_pointer(), raw)
        if key in _CITY_READ_CACHE:
            _CITY_READ_CACHE.move_to_end(key)
            return _CITY_READ_CACHE[key]
        from building_creator.blender.adapters.city import load_city
        loaded = load_city(scene)
        _CITY_READ_CACHE[key] = loaded
        while len(_CITY_READ_CACHE) > 3:
            _CITY_READ_CACHE.popitem(last=False)
        return loaded
    except Exception:
        return None


def _safe_load_blueprint(bid: str | None):
    if not bid:
        return None
    try:
        from building_creator.blender.adapters.execution import load_blueprint
        return load_blueprint(bid)
    except Exception:
        return None


def _safe_load_env_plan(scene):
    try:
        from building_creator.blender.adapters.environment import load_environment_plan
        return load_environment_plan(scene)
    except Exception:
        return None


def _active_selected_object(context):
    raw_obj = getattr(context, 'active_object', None)
    if raw_obj is None or raw_obj.get('bc_city_preview'):
        return None
    try:
        view_layer = getattr(context, 'view_layer', None)
        selected = (
            raw_obj.select_get(view_layer=view_layer)
            if view_layer is not None
            else raw_obj.select_get()
        )
    except Exception:
        selected = False
    return raw_obj if selected else None


def _is_external_ground_obj(scene, obj) -> bool:
    try:
        bindings = scene.get('bc_external_grounds', {})
        if hasattr(bindings, 'values'):
            return any(bound == obj for bound in bindings.values() if bound is not None)
    except Exception:
        pass
    return False


def _external_ground_id(scene, env, obj) -> str:
    if env is None or env.read_only:
        return ''
    try:
        bindings = scene.get('bc_external_grounds', {})
        obj_keys = {k for k, v in bindings.items() if v == obj}
        for gid, g in env.data.get('grounds', {}).items():
            if g.get('object_id') in obj_keys:
                return gid
    except Exception:
        pass
    return ''


def _village_crumb(env, owner_id: str | None) -> tuple[BreadcrumbItem, ...]:
    if not env or env.read_only or not owner_id:
        return ()
    villages = env.data.get('villages', {})
    if owner_id in villages:
        vname = str(villages[owner_id].get('name') or '마을')
        return (BreadcrumbItem('VILLAGE', vname, vname, 'SCENE_DATA', 'ZOOM_VILLAGE', owner_id),)
    return ()


def _scene_crumb() -> BreadcrumbItem:
    return BreadcrumbItem('SCENE', '전체 풍경', 'Scene', 'WORLD_DATA', 'ZOOM_SCENE')


def _building_display_names(bp, city, design_id: str) -> tuple[str, str]:
    if city and not city.read_only and design_id in city.data.get('designs', {}):
        name = str(city.data['designs'][design_id].get('name') or '건물')
        return name, name
    if bp is not None and not bp.read_only:
        meta = bp.to_dict().get('metadata', {})
        name = str(meta.get('display_name') or '건물')
        return name, name
    return '건물', 'Building'


def _building_smart_fixes(bp, bid: str) -> tuple[SmartFixOption, ...]:
    if bp is None or bp.read_only:
        return ()
    fixes: list[SmartFixOption] = []
    try:
        doc = bp.to_dict()
        params = doc.get('parameters', {})
        arch_ext = doc.get('extensions', {}).get('org.buildingcreator.architecture', {})
        omitted = arch_ext.get('omitted', ())
        has_module_clearance = any(
            (item.get('reason') == 'MODULE_CLEARANCE' if isinstance(item, dict) else item == 'MODULE_CLEARANCE')
            for item in omitted
        )
        if has_module_clearance:
            fixes.append(
                SmartFixOption(
                    fix_id='FIT_WINDOW_TO_BAY',
                    label_ko='창문 폭을 기둥 간격에 자동 맞춤',
                    label_en='Fit window width to bay spacing',
                    icon='MOD_LATTICE',
                    target_id=bid,
                )
            )
        slope = float(params.get('roof.slope', 0.0) or 0.0)
        roof_design = str(params.get('roof.design', 'MINIMAL') or 'MINIMAL')
        if slope > 0.0 and roof_design != 'MINIMAL':
            fixes.append(
                SmartFixOption(
                    fix_id='FLAT_ROOF_FOR_MODULES',
                    label_ko='옥상 설비용 평지붕으로 전환 (경사 0°)',
                    label_en='Flatten roof for rooftop modules',
                    icon='MOD_BUILD',
                    target_id=bid,
                )
            )
    except Exception:
        pass
    return tuple(fixes)


def _resolve_city_placement_for_design(scene, city, design_id: str, obj=None) -> str:
    if city is None or city.read_only or design_id not in city.data.get('designs', {}):
        return ''
    placements = city.data.get('placements', {})
    matching = [pid for pid, p in placements.items() if p.get('design_id') == design_id]
    if not matching:
        return ''
    editing = getattr(getattr(scene, 'bc_city', None), 'editing_placement', '')
    if editing in matching:
        return editing
    if obj is not None and len(matching) > 1:
        try:
            ox, oy = float(obj.location.x), float(obj.location.y)
            from building_creator.blender.adapters.city import frames
            world = city.world_placements(frames(scene))
            return min(
                matching,
                key=lambda pid: math.hypot(
                    world[pid]['position'][0] - ox,
                    world[pid]['position'][1] - oy,
                ),
            )
        except Exception:
            pass
    return matching[0]


def _classify_part_role(sem: str, comp: dict) -> str:
    upper = sem.upper()
    comp_type = str(comp.get('component_type', '')).upper()
    stage = str(
        comp.get('extensions', {}).get('org.buildingcreator.authoring', {}).get('stage', '')
    ).upper()
    if 'DOOR' in upper or stage == 'DOORS':
        return 'DOOR'
    if 'WINDOW' in upper or comp_type == 'OPENING' or stage == 'OPENINGS':
        return 'WINDOW'
    if any(k in upper for k in ('ROOF', 'PARAPET', 'STAIRHEAD')) or comp_type in ('ROOF', 'RAILING') or stage == 'ROOF':
        return 'ROOF'
    if any(k in upper for k in ('VEGETATION', 'FOLIAGE', 'PLANT', 'TREE', 'SHRUB', 'GRASS')) or comp_type == 'VEGETATION' or stage == 'VEGETATION':
        return 'FOLIAGE'
    if any(k in upper for k in ('FACADE', 'WALL', 'MASSING', 'BALCONY', 'AWNING', 'EAVE', 'PIER', 'CORNER', 'BAND')) or comp_type in ('FACADE', 'MASSING') or stage in ('FACADE', 'MASSING'):
        return 'FACADE'
    return 'OTHER'


def _classify_building_part(context, scene, env, city, obj) -> SelectionContext:
    bid = str(obj.get('bc_building_id', ''))
    cid = str(obj.get('bc_component_id', ''))
    bp = _safe_load_blueprint(bid)
    comp = bp.to_dict().get('components', {}).get(cid, {}) if (bp and not bp.read_only) else {}
    sem = str(obj.get('bc_semantic') or comp.get('semantic') or '')
    part_role = _classify_part_role(sem, comp)

    role_meta = {
        'WINDOW': ('창문 부품 선택됨', 'Window component selected', '창문', 'Window', 'MOD_LATTICE'),
        'DOOR': ('출입문 부품 선택됨', 'Door component selected', '출입문', 'Door', 'HOME'),
        'FACADE': ('외벽 면 선택됨', 'Facade wall selected', '외벽', 'Facade', 'OUTLINER_OB_MESH'),
        'ROOF': ('옥상 부품 선택됨', 'Rooftop component selected', '옥상', 'Rooftop', 'MOD_BUILD'),
        'FOLIAGE': ('조경 부품 선택됨', 'Foliage component selected', '조경', 'Foliage', 'ASSET_MANAGER'),
        'OTHER': ('건물 세부 부품 선택됨', 'Building component selected', '부품', 'Part', 'OBJECT_DATA'),
    }
    title_ko, title_en, short_ko, short_en, icon = role_meta[part_role]

    is_detached = bool(obj.get('bc_detached'))
    is_locked = bool(obj.get('bc_locked')) or comp.get('state', {}).get('lock') == 'LOCKED'
    if is_detached:
        subtitle_ko = '독립 분리된 부품입니다. 자유롭게 메쉬를 다듬거나 건물 전체 보기로 전환할 수 있습니다.'
        subtitle_en = 'Detached component. Edit freely or return to whole-building controls.'
    elif is_locked:
        subtitle_ko = '잠금 보호된 부품입니다. 잠금을 해제하면 에셋 교체나 자동 정렬이 가능합니다.'
        subtitle_en = 'Locked component. Unlock it before replacing or snapping.'
    else:
        subtitle_ko = '선택한 부품만 골라 바꾸거나 상단 경로에서 건물 전체 편집으로 돌아갈 수 있습니다.'
        subtitle_en = 'Edit this component directly, or click the building breadcrumb to zoom out.'

    pid = _resolve_city_placement_for_design(scene, city, bid, obj)
    bldg_name_ko, bldg_name_en = _building_display_names(bp, city, bid)
    owner_vid = ''
    if pid and city and not city.read_only:
        owner_vid = str(city.data.get('placements', {}).get(pid, {}).get('owner_id') or '')

    crumbs = [
        _scene_crumb(),
        *_village_crumb(env, owner_vid),
        BreadcrumbItem('BUILDING', bldg_name_ko, bldg_name_en, 'HOME', 'ZOOM_BUILDING', pid or bid),
        BreadcrumbItem('PART', short_ko, short_en, icon, 'ZOOM_PART', cid),
    ]
    ids = {
        'building_id': bid,
        'component_id': cid,
        'semantic': sem,
        'part_role': part_role,
    }
    scope_ready = True
    scope_mode = 'STANDALONE'
    shared_count = 0
    fixes: list[SmartFixOption] = []

    if pid and city and not city.read_only:
        ids['placement_id'] = pid
        ids['design_id'] = bid
        shared_count = sum(
            1 for p in city.data.get('placements', {}).values() if p.get('design_id') == bid
        )
        try:
            from building_creator.blender import design_edit_scope
            req = design_edit_scope.require(context, bid)
            scope_ready = getattr(scene.bc_city, 'editing_placement', '') == pid
            scope_mode = req.get('scope', 'ONE') if scope_ready else 'UNSET'
        except Exception:
            scope_ready = False
            scope_mode = 'UNSET'
        if not scope_ready:
            fixes.append(
                SmartFixOption(
                    'AUTO_SCOPE_ONE',
                    '이 건물만 독립 편집하기',
                    'Edit only this building',
                    'UNLINKED',
                    pid,
                )
            )
            fixes.append(
                SmartFixOption(
                    'AUTO_SCOPE_ALL',
                    f'같은 설계 {shared_count}채 함께 편집' if shared_count > 1 else '공유 설계 원본 편집',
                    f'Edit all {shared_count} shared placements' if shared_count > 1 else 'Edit shared design',
                    'LINKED',
                    pid,
                )
            )

    return SelectionContext(
        kind='BUILDING_PART',
        title_ko=title_ko,
        title_en=title_en,
        subtitle_ko=subtitle_ko,
        subtitle_en=subtitle_en,
        icon=icon,
        breadcrumbs=tuple(crumbs),
        ids=ids,
        shared_count=shared_count,
        scope_ready=scope_ready,
        scope_mode=scope_mode,
        smart_fixes=tuple(fixes),
    )


def _classify_city_building(
    context,
    scene,
    env,
    city,
    pid: str,
    *,
    fallback_design_id: str = '',
    extra_site_id: str = '',
) -> SelectionContext:
    placements = city.data.get('placements', {}) if (city and not city.read_only) else {}
    placed = placements.get(pid, {})
    design_id = str(placed.get('design_id') or fallback_design_id or '')
    bp = _safe_load_blueprint(design_id)
    bldg_name_ko, bldg_name_en = _building_display_names(bp, city, design_id)

    shared_count = sum(
        1 for item in placements.values() if item.get('design_id') == design_id
    ) if design_id else 1

    scope_ready = False
    scope_mode = 'UNSET'
    if design_id and city and not city.read_only:
        try:
            from building_creator.blender import design_edit_scope
            req = design_edit_scope.require(context, design_id)
            editing_pid = getattr(getattr(scene, 'bc_city', None), 'editing_placement', '')
            if editing_pid == pid:
                scope_ready = True
                raw_scope = str(req.get('scope', 'ONE'))
                scope_mode = raw_scope if raw_scope in ('ONE', 'ALL') else 'ONE'
        except Exception:
            scope_ready = False
            scope_mode = 'UNSET'

    site_id = str(extra_site_id or placed.get('site_id') or '')
    parcel_id = str(placed.get('parcel_id') or '')
    owner_vid = str(placed.get('owner_id') or '')
    if env and not env.read_only and site_id in env.data.get('sites', {}):
        site_rec = env.data['sites'][site_id]
        if not parcel_id:
            parcel_id = str(site_rec.get('parcel_id') or '')
        if not owner_vid:
            owner_vid = str(site_rec.get('owner_id') or '')

    fixes: list[SmartFixOption] = []
    is_overlapping = False
    try:
        from building_creator.blender import city_catalog
        if pid in city_catalog.overlapping_placements(scene):
            is_overlapping = True
            fixes.append(
                SmartFixOption(
                    fix_id='RESOLVE_CITY_OVERLAP',
                    label_ko='겹침 자동 해소 (가까운 빈 위치로 이동)',
                    label_en='Move to nearest collision-free spot',
                    icon='MOD_ARRAY',
                    target_id=pid,
                )
            )
    except Exception:
        pass

    if not scope_ready:
        fixes.append(
            SmartFixOption(
                fix_id='AUTO_SCOPE_ONE',
                label_ko='이 건물만 편집하기 (독립 분리)' if shared_count > 1 else '이 건물 편집 시작하기',
                label_en='Edit only this building',
                icon='UNLINKED',
                target_id=pid,
            )
        )
        fixes.append(
            SmartFixOption(
                fix_id='AUTO_SCOPE_ALL',
                label_ko=f'같은 설계 {shared_count}채 함께 편집' if shared_count > 1 else '공유 설계 전체 편집',
                label_en=f'Edit all {shared_count} shared buildings' if shared_count > 1 else 'Edit shared design',
                icon='LINKED',
                target_id=pid,
            )
        )
    else:
        fixes.extend(_building_smart_fixes(bp, design_id))

    if is_overlapping:
        subtitle_ko = '인접 건물과 외곽 영역이 겹쳐 있습니다. 자동 해소 버튼이나 이동 도구로 간격을 띄워 보세요.'
        subtitle_en = 'Footprint overlaps a neighboring building. Resolve automatically or move it.'
    elif not scope_ready and shared_count > 1:
        subtitle_ko = f'같은 설계를 쓰는 건물이 {shared_count}채 있습니다. 이 건물만 바꿀지 전체를 함께 바꿀지 선택하세요.'
        subtitle_en = f'Shared across {shared_count} placements. Choose whether to edit one or all.'
    elif not scope_ready:
        subtitle_ko = '배치 위치·회전을 조정하거나 아래 버튼으로 건물 외관 편집을 시작하세요.'
        subtitle_en = 'Move or rotate this placement, or start editing its building design below.'
    elif scope_mode == 'ALL' and shared_count > 1:
        subtitle_ko = f'공유 설계 전체({shared_count}채) 편집 중 · 층수·양식·창호 변경이 함께 반영됩니다.'
        subtitle_en = f'Editing shared design ({shared_count} buildings) · changes apply to all.'
    else:
        subtitle_ko = '이 건물 단독 편집 중 · 층수·양식·재질이나 개별 부품을 바로 다듬을 수 있습니다.'
        subtitle_en = 'Editing this building · adjust floors, style, materials, or parts.'

    crumbs = [_scene_crumb(), *_village_crumb(env, owner_vid)]
    if parcel_id and env and not env.read_only and parcel_id in env.data.get('parcels', {}):
        pname = str(env.data['parcels'][parcel_id].get('name') or '필지')
        crumbs.append(BreadcrumbItem('DOMAIN', pname, pname, 'MESH_PLANE', 'SELECT_ENTITY', 'parcel:' + parcel_id))
    crumbs.append(BreadcrumbItem('BUILDING', bldg_name_ko, bldg_name_en, 'HOME', 'ZOOM_BUILDING', pid))

    ids = {
        'placement_id': pid,
        'design_id': design_id,
        'building_id': design_id,
    }
    if site_id:
        ids['site_id'] = site_id
    if parcel_id:
        ids['parcel_id'] = parcel_id
    if owner_vid and env and not env.read_only and owner_vid in env.data.get('villages', {}):
        ids['village_id'] = owner_vid

    return SelectionContext(
        kind='CITY_BUILDING',
        title_ko=f'{bldg_name_ko} 선택됨',
        title_en=f'{bldg_name_en} selected',
        subtitle_ko=subtitle_ko,
        subtitle_en=subtitle_en,
        icon='HOME',
        breadcrumbs=tuple(crumbs),
        ids=ids,
        shared_count=shared_count,
        scope_ready=scope_ready,
        scope_mode=scope_mode,
        smart_fixes=tuple(fixes),
    )


def _classify_standalone_building(scene, bid: str, bp) -> SelectionContext:
    bldg_name_ko, bldg_name_en = _building_display_names(bp, None, bid)
    fixes = _building_smart_fixes(bp, bid)
    params = bp.to_dict().get('parameters', {}) if (bp and not bp.read_only) else {}
    floors = int(params.get('building.floor_count', getattr(scene.bc_settings, 'floors', 1)) or 1)

    if fixes:
        subtitle_ko = f'{floors}층 단독 건물 · 일부 창호 또는 옥상 배치 여유를 아래 원클릭 버튼으로 맞출 수 있습니다.'
        subtitle_en = f'{floors}-floor standalone building · quick clearance fixes are available below.'
    else:
        subtitle_ko = f'{floors}층 단독 건물 · 크기·양식·창문·재질을 조정하거나 개별 부품 단위로 전환해 다듬으세요.'
        subtitle_en = f'{floors}-floor standalone building · refine massing, openings, materials, or parts.'

    crumbs = (
        _scene_crumb(),
        BreadcrumbItem('BUILDING', bldg_name_ko, bldg_name_en, 'HOME', 'ZOOM_BUILDING', bid),
    )
    return SelectionContext(
        kind='STANDALONE_BUILDING',
        title_ko=f'{bldg_name_ko} 편집 중',
        title_en=f'Editing {bldg_name_en}',
        subtitle_ko=subtitle_ko,
        subtitle_en=subtitle_en,
        icon='HOME',
        breadcrumbs=crumbs,
        ids={'building_id': bid},
        shared_count=1,
        scope_ready=True,
        scope_mode='STANDALONE',
        smart_fixes=fixes,
    )


def _classify_parcel(scene, env, city, pid: str, *, extra_site_id: str = '') -> SelectionContext:
    parcels = env.data.get('parcels', {}) if (env and not env.read_only) else {}
    parcel = parcels.get(pid, {})
    pname = str(parcel.get('name') or '필지')
    owner_vid = str(parcel.get('owner_id') or '')
    region_id = str(parcel.get('region_id') or '')
    ground_id = str(parcel.get('ground_id') or '')

    has_fence = any(
        f.get('parcel_id') == pid and not f.get('shared')
        for f in (env.data.get('fences', {}).values() if (env and not env.read_only) else ())
    )
    has_yard = bool(parcel.get('yard'))
    occupied_sites = [
        sid for sid, s in (env.data.get('sites', {}).items() if (env and not env.read_only) else ())
        if s.get('parcel_id') == pid
    ]
    tags = []
    if occupied_sites:
        tags.append('건물 대지 연결됨')
    else:
        tags.append('빈 필지')
    if has_fence:
        tags.append('담장 있음')
    if has_yard:
        tags.append('포장 마당 있음')

    subtitle_ko = ' · '.join(tags) + ' — 경계 분할·병합, 건물 배치, 담장·마당 추가를 바로 실행할 수 있습니다.'
    subtitle_en = 'Edit parcel boundary, place buildings, or configure fences and paved yards.'

    crumbs = (
        _scene_crumb(),
        *_village_crumb(env, owner_vid),
        BreadcrumbItem('DOMAIN', pname, pname, 'MESH_PLANE', 'SELECT_ENTITY', 'parcel:' + pid),
    )
    ids = {
        'parcel_id': pid,
        'region_id': region_id,
        'ground_id': ground_id,
    }
    if extra_site_id:
        ids['site_id'] = extra_site_id
    if owner_vid and env and not env.read_only and owner_vid in env.data.get('villages', {}):
        ids['village_id'] = owner_vid

    return SelectionContext(
        kind='PARCEL',
        title_ko=f'{pname} 선택됨',
        title_en=f'Parcel ({pname}) selected',
        subtitle_ko=subtitle_ko,
        subtitle_en=subtitle_en,
        icon='MESH_PLANE',
        breadcrumbs=crumbs,
        ids=ids,
    )


def _resolve_fence_identity(env, ns: str, part_id: str) -> tuple[str, dict | None, int]:
    """Resolve actual fence_id, fence dict, and 0-based edge index from semantic parts."""
    if env is None or env.read_only:
        return ns, None, 0
    fences = env.data.get('fences', {})
    matched_fid = ''
    matched_fence = None

    if ns in fences:
        matched_fid = ns
        matched_fence = fences[ns]
    else:
        from building_creator.core.fence_topology import KEY as TOPO_KEY, namespace as fence_ns
        from building_creator.core.fences import layout as fence_layout
        for fid, fence in fences.items():
            routes = fence.get('extensions', {}).get(TOPO_KEY, {}).get('routes', {})
            if any(
                r.get('part_id') == part_id or r.get('fence_id') == ns
                for r in routes.values()
                if isinstance(r, dict)
            ):
                matched_fid, matched_fence = fid, fence
                break
            if any(e.get('identity_fence_id') == ns for e in fence.get('edges', {}).values()):
                try:
                    parts = fence_layout(env.data, fence)
                    if any(p.get('part_id') == part_id and fence_ns(fence, p) == ns for p in parts):
                        matched_fid, matched_fence = fid, fence
                        break
                except Exception:
                    matched_fid, matched_fence = fid, fence

    if matched_fence is None:
        return ns, None, 0

    edge_idx = 0
    try:
        from building_creator.core.fences import layout as fence_layout, ordered_edges
        parts = fence_layout(env.data, matched_fence)
        part = next((p for p in parts if p.get('part_id') == part_id), None)
        parcel = env.data.get('parcels', {}).get(matched_fence.get('parcel_id', ''))
        if part and parcel and not matched_fence.get('shared'):
            for idx, (eid, _edge) in enumerate(ordered_edges(parcel, matched_fence)):
                if eid == part.get('edge_id'):
                    edge_idx = idx
                    break
    except Exception:
        edge_idx = 0

    return matched_fid, matched_fence, edge_idx


def _resolve_environment_semantic(scene, env, obj) -> tuple[str, object | None]:
    cid = obj.get('bc_environment_component')
    plan = _safe_load_env_plan(scene)
    entry = None
    if plan is not None and cid:
        try:
            entry = plan.component_index.get(cid)
        except Exception:
            entry = None
    if entry is not None:
        try:
            sem = str(entry.component.get('semantic') or '')
            if sem:
                return sem, entry
        except Exception:
            pass

    if obj.get('bc_cultivation_surface'):
        return 'cultivation:' + str(obj['bc_cultivation_surface']), entry
    if obj.get('bc_coast_surface'):
        return 'coast:' + str(obj['bc_coast_surface']), entry
    if obj.get('bc_water_surface'):
        wid = str(obj['bc_water_surface'])
        if env and not env.read_only:
            if wid in env.data.get('water_edges', {}):
                return 'water-edge:' + wid, entry
            if wid in env.data.get('water_nodes', {}):
                return 'water-node:' + wid, entry
        return 'water:' + wid, entry

    raw_name = _DUP_SUFFIX_RE.sub('', str(getattr(obj, 'name', '') or ''))
    if ':' in raw_name:
        return raw_name, entry

    ext_gid = _external_ground_id(scene, env, obj)
    if ext_gid:
        return 'external:' + ext_gid, entry
    return '', entry


def _classify_environment_object(context, scene, env, city, obj) -> SelectionContext | None:
    sem, entry = _resolve_environment_semantic(scene, env, obj)
    if not sem:
        if obj.get('bc_parcel_boundary'):
            sem = 'parcel:'
        elif obj.get('bc_region_boundary'):
            sem = 'region:'
        else:
            return None

    data = env.data if (env and not env.read_only) else {}
    entry_owner = ''
    if entry is not None:
        try:
            entry_owner = str(entry.component.get('owner_id') or '')
        except Exception:
            entry_owner = ''

    def _ids_with_village(base: dict[str, str], owner_id: str) -> dict[str, str]:
        vid = owner_id or entry_owner
        if vid and vid in data.get('villages', {}):
            base['village_id'] = vid
        return base

    if sem.startswith('site:'):
        sid = sem.split(':', 1)[1]
        site = data.get('sites', {}).get(sid, {})
        pid = str(site.get('placement_id') or '')
        if pid and city and not city.read_only and pid in city.data.get('placements', {}):
            return _classify_city_building(context, scene, env, city, pid, extra_site_id=sid)
        parcel_id = str(site.get('parcel_id') or '')
        if parcel_id and parcel_id in data.get('parcels', {}):
            return _classify_parcel(scene, env, city, parcel_id, extra_site_id=sid)
        owner = str(site.get('owner_id') or entry_owner)
        return SelectionContext(
            kind='PARCEL',
            title_ko='건물 대지·진입로 선택됨',
            title_en='Site pad & access selected',
            subtitle_ko='보호된 건물 대지와 진입로 구간입니다. 위치 연결이나 주변 지형을 다듬을 수 있습니다.',
            subtitle_en='Protected building pad and access path.',
            icon='MESH_PLANE',
            breadcrumbs=(
                _scene_crumb(),
                *_village_crumb(env, owner),
                BreadcrumbItem('DOMAIN', '대지', 'Site', 'MESH_PLANE', 'SELECT_ENTITY', sem),
            ),
            ids=_ids_with_village({'site_id': sid, 'ground_id': str(site.get('ground_id') or '')}, owner),
        )

    if sem.startswith('parcel:'):
        pid = sem.split(':', 1)[1]
        return _classify_parcel(scene, env, city, pid)

    if sem.startswith('cultivation:'):
        pid = sem.split(':', 1)[1]
        parcel = data.get('parcels', {}).get(pid, {})
        pname = str(parcel.get('name') or '경작지')
        owner = str(parcel.get('owner_id') or entry_owner)
        return SelectionContext(
            kind='CULTIVATION',
            title_ko=f'{pname} · 경작 필지 선택됨',
            title_en=f'Farmland ({pname}) selected',
            subtitle_ko='이랑 간격, 작물 높이, 둑 치수나 지형 추종 방식을 조절할 수 있습니다.',
            subtitle_en='Adjust crop rows, height, dike dimensions, or terrain following.',
            icon='MESH_GRID',
            breadcrumbs=(
                _scene_crumb(),
                *_village_crumb(env, owner),
                BreadcrumbItem('DOMAIN', '경작 필지', 'Farmland', 'MESH_GRID', 'SELECT_ENTITY', sem),
            ),
            ids=_ids_with_village(
                {
                    'parcel_id': pid,
                    'cultivation_id': pid,
                    'region_id': str(parcel.get('region_id') or ''),
                },
                owner,
            ),
        )

    if sem.startswith('yard:'):
        yid = sem.split(':', 1)[1]
        found_pid = ''
        found_parcel = {}
        try:
            from building_creator.core.yards import patches
            for pid, p in data.get('parcels', {}).items():
                if any(patch.get('yard_id') == yid for patch in patches(p.get('yard'))):
                    found_pid = pid
                    found_parcel = p
                    break
        except Exception:
            pass
        owner = str(found_parcel.get('owner_id') or entry_owner)
        return SelectionContext(
            kind='YARD',
            title_ko='포장 마당 선택됨',
            title_en='Paved yard selected',
            subtitle_ko='마당 포장 재질(포장석·콘크리트·석재)이나 경계, 차량 회차 공간을 다듬을 수 있습니다.',
            subtitle_en='Change yard paving material, boundary points, or service clearance.',
            icon='MESH_PLANE',
            breadcrumbs=(
                _scene_crumb(),
                *_village_crumb(env, owner),
                BreadcrumbItem('DOMAIN', '포장 마당', 'Yard', 'MESH_PLANE', 'SELECT_ENTITY', sem),
            ),
            ids=_ids_with_village(
                {
                    'yard_id': yid,
                    'parcel_id': found_pid,
                    'region_id': str(found_parcel.get('region_id') or ''),
                },
                owner,
            ),
        )

    if sem.startswith('fence:'):
        parts = sem.split(':', 2)
        ns = parts[1] if len(parts) > 1 else ''
        part_id = parts[2] if len(parts) > 2 else ''
        actual_fid, fence, edge_idx = _resolve_fence_identity(env, ns, part_id)
        is_shared = bool(fence and fence.get('shared'))
        actual_pid = str(fence.get('parcel_id') or '') if fence else ''
        owner = str((fence or {}).get('owner_id') or entry_owner)
        kit_ko = {'CONCRETE': '콘크리트', 'METAL': '금속', 'WOOD': '목재'}.get(
            next(iter((fence or {}).get('edges', {}).values()), {}).get('kit', ''),
            '담장',
        )
        title_ko = f'공유 {kit_ko} 담장 선택됨' if is_shared else f'{kit_ko} 담장·대문 선택됨'
        title_en = 'Shared boundary fence selected' if is_shared else 'Fence & gate selected'
        subtitle_ko = (
            '인접한 두 필지가 함께 쓰는 공유 담장입니다. 재질·높이·이격을 공동으로 편집합니다.'
            if is_shared
            else '담장 재질·높이·계단식 구성을 바꾸거나 여닫이·미닫이 대문을 설정하세요.'
        )
        subtitle_en = (
            'Shared boundary fence between two parcels.'
            if is_shared
            else 'Adjust fence kit, height, slope mode, or gate style.'
        )
        return SelectionContext(
            kind='FENCE',
            title_ko=title_ko,
            title_en=title_en,
            subtitle_ko=subtitle_ko,
            subtitle_en=subtitle_en,
            icon='MOD_BUILD',
            breadcrumbs=(
                _scene_crumb(),
                *_village_crumb(env, owner),
                BreadcrumbItem('DOMAIN', '담장·대문', 'Fence', 'MOD_BUILD', 'SELECT_ENTITY', sem),
            ),
            ids=_ids_with_village(
                {
                    'fence_id': actual_fid,
                    'parcel_id': actual_pid,
                    'part_id': part_id,
                    'shared': '1' if is_shared else '',
                    'edge_index': str(edge_idx),
                },
                owner,
            ),
        )

    if sem.startswith('road:'):
        rid = sem.split(':', 1)[1]
        road = data.get('roads', {}).get(rid, {})
        owner = str(road.get('owner_id') or entry_owner)
        width_m = road.get('width', 0.0)
        walk_m = road.get('sidewalk', 0.0)
        dim_ko = f'차도 {width_m:g}m' + (f' · 보도 {walk_m:g}m' if walk_m else '') if width_m else '도로 구간'
        return SelectionContext(
            kind='ROAD',
            title_ko='도로·보도 선택됨',
            title_en='Road & sidewalk selected',
            subtitle_ko=f'{dim_ko} — 폭, 보도, 차로 도색, 제어점 위치·곡선을 바로 조정할 수 있습니다.',
            subtitle_en='Adjust road width, sidewalks, lane markings, or control points.',
            icon='OUTLINER_OB_CURVE',
            breadcrumbs=(
                _scene_crumb(),
                *_village_crumb(env, owner),
                BreadcrumbItem('DOMAIN', '도로', 'Road', 'OUTLINER_OB_CURVE', 'SELECT_ENTITY', sem),
            ),
            ids=_ids_with_village(
                {
                    'road_id': rid,
                    'region_id': str(road.get('region_id') or ''),
                    'ground_id': str(road.get('ground_id') or ''),
                },
                owner,
            ),
        )

    if sem.startswith('junction:'):
        jid = sem.split(':', 1)[1]
        junc = data.get('road_junctions', {}).get(jid, {})
        owner = str(junc.get('owner_id') or entry_owner)
        jkind_ko = '십자 교차로' if junc.get('kind') == 'CROSS' else 'T자 교차로'
        return SelectionContext(
            kind='JUNCTION',
            title_ko=f'{jkind_ko} 선택됨',
            title_en='Road junction selected',
            subtitle_ko='연결된 두 도로의 폭·보도·접합 높이를 맞추거나 횡단보도를 추가할 수 있습니다.',
            subtitle_en='Adjust connected road widths, junction elevation, or pedestrian crossings.',
            icon='OUTLINER_OB_CURVE',
            breadcrumbs=(
                _scene_crumb(),
                *_village_crumb(env, owner),
                BreadcrumbItem('DOMAIN', '교차로', 'Junction', 'OUTLINER_OB_CURVE', 'SELECT_ENTITY', sem),
            ),
            ids=_ids_with_village(
                {
                    'junction_id': jid,
                    'region_id': str(junc.get('region_id') or ''),
                },
                owner,
            ),
        )

    if sem.startswith('crossing:'):
        parts = sem.split(':', 2)
        jid = parts[1] if len(parts) > 1 else ''
        xid = parts[2] if len(parts) > 2 else ''
        junc = data.get('road_junctions', {}).get(jid, {})
        crossing = junc.get('crossings', {}).get(xid, {})
        owner = str(junc.get('owner_id') or entry_owner)
        rule_ko = '한국형' if crossing.get('infrastructure_rule') == 'KR' else '일본형' if crossing.get('infrastructure_rule') == 'JP' else ''
        prefix = f'{rule_ko} ' if rule_ko else ''
        return SelectionContext(
            kind='CROSSING',
            title_ko=f'{prefix}횡단보도 선택됨',
            title_en='Pedestrian crossing selected',
            subtitle_ko='횡단보도 폭, 교차로 이격 거리, 보도 경사로와 도색 규격을 편집할 수 있습니다.',
            subtitle_en='Edit crossing width, offset, curb ramp length, and markings rule.',
            icon='MESH_GRID',
            breadcrumbs=(
                _scene_crumb(),
                *_village_crumb(env, owner),
                BreadcrumbItem('DOMAIN', '횡단보도', 'Crossing', 'MESH_GRID', 'SELECT_ENTITY', sem),
            ),
            ids=_ids_with_village(
                {
                    'junction_id': jid,
                    'crossing_id': xid,
                    'road_id': str(crossing.get('road_id') or ''),
                    'region_id': str(junc.get('region_id') or ''),
                },
                owner,
            ),
        )

    if sem.startswith('bridge:'):
        parts = sem.split(':', 2)
        bid = parts[1] if len(parts) > 1 else ''
        part_id = parts[2] if len(parts) > 2 else ''
        bridge = data.get('bridges', {}).get(bid, {})
        owner = str(bridge.get('owner_id') or entry_owner)
        bkind_ko = {'ROAD': '도로교', 'VEHICLE': '차량교'}.get(bridge.get('kind'), '보행교')
        return SelectionContext(
            kind='BRIDGE',
            title_ko=f'{bkind_ko} 선택됨',
            title_en='Bridge selected',
            subtitle_ko='상판 높이·폭, 난간, 교각 간격과 수면 위 통과 여유를 편집할 수 있습니다.',
            subtitle_en='Adjust bridge deck height, width, railings, piers, and water clearance.',
            icon='MOD_BUILD',
            breadcrumbs=(
                _scene_crumb(),
                *_village_crumb(env, owner),
                BreadcrumbItem('DOMAIN', bkind_ko, 'Bridge', 'MOD_BUILD', 'SELECT_ENTITY', sem),
            ),
            ids=_ids_with_village(
                {
                    'bridge_id': bid,
                    'part_id': part_id,
                    'region_id': str(bridge.get('region_id') or ''),
                },
                owner,
            ),
        )

    if sem.startswith(('facility:', 'facility-support:', 'facility-light:')):
        fid = sem.split(':', 1)[1]
        fac = data.get('facilities', {}).get(fid, {})
        asset_kind = str(fac.get('asset_kind') or '')
        owner = str(fac.get('owner_id') or entry_owner)
        if asset_kind.startswith('POLE_'):
            pole_ko = '한국형 전신주' if asset_kind == 'POLE_KR' else '일본형 전신주' if asset_kind == 'POLE_JP' else '전신주'
            pole_en = 'Korean utility pole' if asset_kind == 'POLE_KR' else 'Japanese utility pole' if asset_kind == 'POLE_JP' else 'Utility pole'
            return SelectionContext(
                kind='POLE',
                title_ko=f'{pole_ko} 선택됨',
                title_en=f'{pole_en} selected',
                subtitle_ko='전신주 위치·회전을 조정하거나 다른 전신주와 공중 전력·통신 전선을 연결하세요.',
                subtitle_en='Move or rotate this utility pole, or string overhead wires to another pole.',
                icon='OUTLINER_OB_EMPTY',
                breadcrumbs=(
                    _scene_crumb(),
                    *_village_crumb(env, owner),
                    BreadcrumbItem('DOMAIN', '전신주', 'Utility Pole', 'OUTLINER_OB_EMPTY', 'SELECT_ENTITY', 'facility:' + fid),
                ),
                ids=_ids_with_village(
                    {
                        'facility_id': fid,
                        'asset_kind': asset_kind,
                        'region_id': str(fac.get('region_id') or ''),
                    },
                    owner,
                ),
            )
        try:
            from building_creator.assets.living import PROFILES as LIVING_PROFILES
            fac_ko = _FACILITY_LABELS_KO.get(asset_kind) or LIVING_PROFILES.get(asset_kind, {}).get('name') or '거리 시설물'
        except Exception:
            fac_ko = _FACILITY_LABELS_KO.get(asset_kind, '거리 시설물')
        fac_en = _FACILITY_LABELS_EN.get(asset_kind, 'Street facility')
        fac_icon = 'OUTLINER_OB_LIGHT' if asset_kind == 'STREETLIGHT' else 'OBJECT_DATA'
        return SelectionContext(
            kind='FACILITY',
            title_ko=f'{fac_ko} 선택됨',
            title_en=f'{fac_en} selected',
            subtitle_ko='시설물 위치·방향, 보도 거치 기준이나 가로등 불빛·표지판 정보를 바꿀 수 있습니다.',
            subtitle_en='Adjust facility position, yaw, sidewalk mount, lighting, or sign details.',
            icon=fac_icon,
            breadcrumbs=(
                _scene_crumb(),
                *_village_crumb(env, owner),
                BreadcrumbItem('DOMAIN', fac_ko, fac_en, fac_icon, 'SELECT_ENTITY', 'facility:' + fid),
            ),
            ids=_ids_with_village(
                {
                    'facility_id': fid,
                    'asset_kind': asset_kind,
                    'region_id': str(fac.get('region_id') or ''),
                },
                owner,
            ),
        )

    if sem.startswith('wire:'):
        wid = sem.split(':', 1)[1]
        span_id = ''
        span_rec: dict = {}
        if entry is not None:
            try:
                span_id = str(entry.component.get('span_id') or '')
            except Exception:
                span_id = ''
        if span_id and span_id in data.get('utility_spans', {}):
            span_rec = data['utility_spans'][span_id]
        else:
            for sid, sp in data.get('utility_spans', {}).items():
                if any(ch.get('wire_id') == wid for ch in sp.get('channels', {}).values()):
                    span_id = sid
                    span_rec = sp
                    break
        src_fid = str(span_rec.get('source_facility_id') or '')
        dst_fid = str(span_rec.get('target_facility_id') or '')
        owner = str(data.get('facilities', {}).get(src_fid, {}).get('owner_id') or entry_owner)
        return SelectionContext(
            kind='WIRE',
            title_ko='전력·통신 전선 선택됨',
            title_en='Overhead utility wire selected',
            subtitle_ko='전선의 처짐 정도와 지면·도로 위 최소 통과 높이를 조절하거나 연결 전신주를 바꿀 수 있습니다.',
            subtitle_en='Adjust wire sag, ground/road clearance, or re-link utility poles.',
            icon='CURVE_DATA',
            breadcrumbs=(
                _scene_crumb(),
                *_village_crumb(env, owner),
                BreadcrumbItem('DOMAIN', '공중 전선', 'Wire', 'CURVE_DATA', 'SELECT_ENTITY', sem),
            ),
            ids=_ids_with_village(
                {
                    'wire_id': wid,
                    'span_id': span_id,
                    'source_id': src_fid,
                    'target_id': dst_fid,
                },
                owner,
            ),
        )

    if sem.startswith('hub:'):
        hid = sem.split(':', 1)[1]
        hub = data.get('connection_hubs', {}).get(hid, {})
        owner = str(hub.get('owner_id') or entry_owner)
        port_cnt = len(hub.get('ports', ()))
        style_ko = {'BRIDGEHEAD': '교두보·계단형', 'PLAZA': '광장형', 'ROUNDABOUT': '로터리형'}.get(
            str(hub.get('style', 'BRIDGEHEAD')), '모듈형'
        )
        return SelectionContext(
            kind='CONNECTION_HUB',
            title_ko=f'3D 연결점 모듈 ({style_ko}) 선택됨',
            title_en='3D Connection Hub selected',
            subtitle_ko=f'현재 {port_cnt}갈래가 연결되어 있습니다. 교두보·광장·로터리 스타일과 크기를 바꾸고 새 도로·다리를 바로 이어 보세요.',
            subtitle_en=f'{port_cnt} branch(es) connected. Switch style, resize, or branch new roads and bridges.',
            icon='PIVOT_ACTIVE',
            breadcrumbs=(
                _scene_crumb(),
                *_village_crumb(env, owner),
                BreadcrumbItem('DOMAIN', '연결점 모듈', 'Connection Hub', 'PIVOT_ACTIVE', 'SELECT_ENTITY', sem),
            ),
            ids=_ids_with_village(
                {
                    'hub_id': hid,
                    'region_id': str(hub.get('region_id') or ''),
                    'ground_id': str(hub.get('ground_id') or ''),
                },
                owner,
            ),
        )

    if sem.startswith(('water-edge:', 'water-node:', 'water:')):
        wid = sem.split(':', 1)[1]
        if sem.startswith('water-node:') or (not sem.startswith('water-edge:') and wid in data.get('water_nodes', {})):
            wmode = 'NODE'
            rec = data.get('water_nodes', {}).get(wid, {})
            node_id, edge_id = wid, ''
            title_ko = '하천·수로 연결점 선택됨'
        else:
            wmode = 'EDGE'
            rec = data.get('water_edges', {}).get(wid, {})
            node_id, edge_id = '', wid
            title_ko = '하천·수로 구간 선택됨'
        owner = str(rec.get('owner_id') or entry_owner)
        return SelectionContext(
            kind='WATER',
            title_ko=title_ko,
            title_en='Waterway selected',
            subtitle_ko='수면 폭·깊이·강변 경사·유속이나 상류·하류 수위 연결을 다듬을 수 있습니다.',
            subtitle_en='Edit waterway width, depth, bank width, flow speed, or node water levels.',
            icon='MOD_OCEAN',
            breadcrumbs=(
                _scene_crumb(),
                *_village_crumb(env, owner),
                BreadcrumbItem('DOMAIN', '하천·수로', 'Waterway', 'MOD_OCEAN', 'SELECT_ENTITY', sem),
            ),
            ids=_ids_with_village(
                {
                    'water_id': wid,
                    'water_mode': wmode,
                    'water_node_id': node_id,
                    'water_edge_id': edge_id,
                    'region_id': str(rec.get('region_id') or ''),
                },
                owner,
            ),
        )

    if sem.startswith('coast:'):
        cid = sem.split(':', 1)[1]
        coast = data.get('coasts', {}).get(cid, {})
        owner = str(coast.get('owner_id') or entry_owner)
        return SelectionContext(
            kind='COAST',
            title_ko='해안·바다 선택됨',
            title_en='Coast & sea selected',
            subtitle_ko='해수면 수위, 모래사장 폭·경사, 얕은 물 깊이와 파도 크기·속도를 조절할 수 있습니다.',
            subtitle_en='Adjust sea level, beach width, shallow water depth, and wave motion.',
            icon='MOD_OCEAN',
            breadcrumbs=(
                _scene_crumb(),
                *_village_crumb(env, owner),
                BreadcrumbItem('DOMAIN', '해안·바다', 'Coast', 'MOD_OCEAN', 'SELECT_ENTITY', sem),
            ),
            ids=_ids_with_village(
                {
                    'coast_id': cid,
                    'region_id': str(coast.get('region_id') or ''),
                    'ground_id': str(coast.get('ground_id') or ''),
                },
                owner,
            ),
        )

    if sem.startswith('region:'):
        rid = sem.split(':', 1)[1]
        region = data.get('regions', {}).get(rid, {})
        owner = str(region.get('owner_id') or entry_owner)
        rname = str(region.get('name') or _REGION_KIND_KO.get(region.get('kind', ''), '구역'))
        return SelectionContext(
            kind='REGION',
            title_ko=f'{rname} · 구역 경계 선택됨',
            title_en=f'Region ({rname}) selected',
            subtitle_ko='구역 다각형 경계점을 옮기거나 이웃 구역과 경계를 맞닿게 스냅할 수 있습니다.',
            subtitle_en='Move region boundary points, add vertices, or snap to neighboring regions.',
            icon='MESH_PLANE',
            breadcrumbs=(
                _scene_crumb(),
                *_village_crumb(env, owner),
                BreadcrumbItem('DOMAIN', rname, rname, 'MESH_PLANE', 'SELECT_ENTITY', sem),
            ),
            ids=_ids_with_village(
                {
                    'region_id': rid,
                    'ground_id': str(region.get('ground_id') or ''),
                },
                owner,
            ),
        )

    if sem.startswith('scatter:'):
        parts = sem.split(':', 2)
        raw_gid = parts[1] if len(parts) > 1 else ''
        gid = raw_gid
        if env and not env.read_only and raw_gid in data.get('grounds', {}):
            try:
                from building_creator.core.parcels import root as root_ground
                gid = root_ground(data, raw_gid)
            except Exception:
                gid = raw_gid
        ground = data.get('grounds', {}).get(gid, {})
        owner = str(ground.get('owner_id') or entry_owner)
        return SelectionContext(
            kind='VEGETATION',
            title_ko='나무·수풀 식생 선택됨',
            title_en='Vegetation scatter selected',
            subtitle_ko='브러시로 나무·수풀·풀·암석을 심거나 지우고, 밀도·풍경 표현을 바꿀 수 있습니다.',
            subtitle_en='Paint or clear trees, shrubs, grass, and rocks, or adjust scatter density.',
            icon='ASSET_MANAGER',
            breadcrumbs=(
                _scene_crumb(),
                *_village_crumb(env, owner),
                BreadcrumbItem('DOMAIN', '식생·나무', 'Vegetation', 'ASSET_MANAGER', 'SELECT_ENTITY', sem),
            ),
            ids=_ids_with_village({'ground_id': gid}, owner),
        )

    if sem.startswith(('terrain:', 'mesh:', 'external:', 'link:')):
        parts = sem.split(':', 2)
        gid = parts[1] if len(parts) > 1 else ''
        ground = data.get('grounds', {}).get(gid, {})
        owner = str(ground.get('owner_id') or entry_owner)
        is_ext = ground.get('kind') == 'EXTERNAL' or sem.startswith('external:')
        return SelectionContext(
            kind='TERRAIN',
            title_ko='외부 연결 지면 선택됨' if is_ext else '지형·지면 선택됨',
            title_en='External ground selected' if is_ext else 'Terrain ground selected',
            subtitle_ko=(
                '원본이 보존된 외부 지면입니다. 편집용 복사본을 만들면 높낮이와 도로·대지를 다듬을 수 있습니다.'
                if is_ext
                else '지형 높낮이 브러시로 언덕·평지를 다듬거나 전체 풍경 스타일과 식생을 조정하세요.'
            ),
            subtitle_en=(
                'Read-only external mesh ground. Create an editable copy to sculpt height.'
                if is_ext
                else 'Sculpt terrain height with the brush or adjust landscape expression.'
            ),
            icon='MESH_GRID',
            breadcrumbs=(
                _scene_crumb(),
                *_village_crumb(env, owner),
                BreadcrumbItem('DOMAIN', '지형', 'Terrain', 'MESH_GRID', 'SELECT_ENTITY', sem),
            ),
            ids=_ids_with_village({'ground_id': gid}, owner),
        )

    return None


def _classify_world_overview(scene, env, city, standalone_bp) -> SelectionContext:
    data = env.data if (env and not env.read_only) else {}
    placements = city.data.get('placements', {}) if (city and not city.read_only) else {}

    focused_vid = getattr(getattr(scene, 'bc_environment', None), 'village_selection_id', '')
    if focused_vid and focused_vid != 'SCENE' and focused_vid in data.get('villages', {}):
        vname = str(data['villages'][focused_vid].get('name') or '마을')
        n_roads = sum(1 for r in data.get('roads', {}).values() if r.get('owner_id') == focused_vid)
        n_parcels = sum(1 for p in data.get('parcels', {}).values() if p.get('owner_id') == focused_vid)
        n_bldgs = sum(1 for p in placements.values() if p.get('owner_id') == focused_vid)
        return SelectionContext(
            kind='WORLD_OVERVIEW',
            title_ko=f'{vname} · 마을 전체 보기',
            title_en=f'{vname} · Village overview',
            subtitle_ko=f'도로 {n_roads}개 · 필지 {n_parcels}개 · 건물 {n_bldgs}채 — 뷰포트에서 바꿀 대상을 클릭하세요.',
            subtitle_en=f'{n_roads} road(s) · {n_parcels} parcel(s) · {n_bldgs} building(s) — click any part in the viewport.',
            icon='SCENE_DATA',
            breadcrumbs=(
                _scene_crumb(),
                BreadcrumbItem('VILLAGE', vname, vname, 'SCENE_DATA', 'ZOOM_VILLAGE', focused_vid),
            ),
            ids={'village_id': focused_vid},
        )

    n_villages = len(data.get('villages', {}))
    n_roads = len(data.get('roads', {}))
    n_parcels = len(data.get('parcels', {}))
    n_bldgs = len(placements) if placements else (1 if standalone_bp is not None else 0)

    fixes: list[SmartFixOption] = []
    try:
        from building_creator.blender import city_catalog
        overlaps = city_catalog.overlapping_placements(scene)
        if overlaps:
            fixes.append(
                SmartFixOption(
                    fix_id='RESOLVE_CITY_OVERLAP',
                    label_ko=f'겹친 건물 자동 해소 ({len(overlaps)}채 중 첫 대상)',
                    label_en='Resolve overlapping building placement',
                    icon='MOD_ARRAY',
                    target_id=overlaps[0],
                )
            )
    except Exception:
        pass

    return SelectionContext(
        kind='WORLD_OVERVIEW',
        title_ko='전체 풍경 개요',
        title_en='Scene overview',
        subtitle_ko=f'마을 {n_villages}개 · 도로 {n_roads}개 · 필지 {n_parcels}개 · 건물 {n_bldgs}채 — 클릭해서 바로 편집하세요.',
        subtitle_en=f'{n_villages} village(s) · {n_roads} road(s) · {n_parcels} parcel(s) · {n_bldgs} building(s) — click to edit.',
        icon='WORLD_DATA',
        breadcrumbs=(_scene_crumb(),),
        smart_fixes=tuple(fixes),
    )


def classify_selection(context) -> SelectionContext:
    """Return an authoritative, mutation-free `SelectionContext` for `Panel.draw`."""
    scene = getattr(context, 'scene', None)
    if scene is None:
        return SelectionContext(
            kind='EMPTY_SCENE',
            title_ko='새 배경 시작',
            title_en='Start a new scene',
            subtitle_ko='완성형 프리셋으로 큰 그림을 먼저 만든 뒤 클릭해서 다듬어 보세요.',
            subtitle_en='Start from a complete preset scene, then click any part to refine.',
            icon='WORLD_DATA',
            breadcrumbs=(BreadcrumbItem('SCENE', '큰 그림 선택', 'Start', 'WORLD_DATA', 'ZOOM_SCENE'),),
        )

    obj = _active_selected_object(context)
    env = _safe_load_environment(scene)
    city = _safe_load_city(scene)
    has_placements = bool(city and city.data.get('placements'))
    settings_pg = getattr(scene, 'bc_settings', None)
    raw_bldg_id = getattr(settings_pg, 'building_id', '') if settings_pg is not None else ''
    memo_key = None
    if not has_placements and not raw_bldg_id:
        memo_key = (
            scene.as_pointer(),
            scene.get('bc_environment_document'),
            scene.get('bc_environment_plan'),
            obj.as_pointer() if obj is not None else 0,
            obj.name if obj is not None else '',
            getattr(settings_pg, 'selection_zoom', 'BUILDING') if settings_pg is not None else 'BUILDING',
            getattr(getattr(scene, 'bc_environment', None), 'village_selection_id', ''),
        )
        cached_sel = _SELECTION_MEMO.get(memo_key)
        if cached_sel is not None:
            _SELECTION_MEMO.move_to_end(memo_key)
            return cached_sel

    try:
        from building_creator.operators.building import selected_id
        standalone_bid = selected_id(context)
    except Exception:
        standalone_bid = None
    standalone_bp = _safe_load_blueprint(standalone_bid)
    if env is None and not has_placements and standalone_bp is None:
        return SelectionContext(
            kind='EMPTY_SCENE',
            title_ko='새 배경 시작',
            title_en='Start a new scene',
            subtitle_ko='완성형 프리셋으로 큰 그림을 먼저 만든 뒤 클릭해서 다듬어 보세요.',
            subtitle_en='Start from a complete preset scene, then click any part to refine.',
            icon='WORLD_DATA',
            breadcrumbs=(BreadcrumbItem('SCENE', '큰 그림 선택', 'Start', 'WORLD_DATA', 'ZOOM_SCENE'),),
        )

    if obj is not None:
        if obj.get('bc_component_id') and obj.get('bc_building_id') and not obj.get('bc_city_placement_id'):
            zoom = getattr(getattr(scene, 'bc_settings', None), 'selection_zoom', 'BUILDING')
            if zoom == 'PART' or bool(obj.get('bc_detached')):
                return _classify_building_part(context, scene, env, city, obj)

        if obj.get('bc_city_placement_id'):
            return _classify_city_building(
                context,
                scene,
                env,
                city,
                str(obj['bc_city_placement_id']),
                fallback_design_id=str(obj.get('bc_city_design_id') or ''),
            )

        if obj.get('bc_building_id'):
            bid = str(obj['bc_building_id'])
            city_pid = _resolve_city_placement_for_design(scene, city, bid, obj)
            if city_pid:
                return _classify_city_building(context, scene, env, city, city_pid, fallback_design_id=bid)
            return _classify_standalone_building(scene, bid, _safe_load_blueprint(bid))

        env_ctx = None
        if (
            obj.get('bc_environment_id')
            or obj.get('bc_environment_component')
            or obj.get('bc_parcel_boundary')
            or obj.get('bc_region_boundary')
            or obj.get('bc_coast_surface')
            or obj.get('bc_cultivation_surface')
            or obj.get('bc_water_surface')
            or _is_external_ground_obj(scene, obj)
        ):
            env_ctx = _classify_environment_object(context, scene, env, city, obj)
        if env_ctx is not None:
            if memo_key is not None:
                _SELECTION_MEMO[memo_key] = env_ctx
                while len(_SELECTION_MEMO) > 8:
                    _SELECTION_MEMO.popitem(last=False)
            return env_ctx

    if (
        obj is None
        and env is None
        and standalone_bp is not None
        and not (has_placements and city and standalone_bid in city.data.get('designs', {}))
    ):
        return _classify_standalone_building(scene, str(standalone_bid), standalone_bp)

    overview_ctx = _classify_world_overview(scene, env, city, standalone_bp)
    if memo_key is not None:
        _SELECTION_MEMO[memo_key] = overview_ctx
        while len(_SELECTION_MEMO) > 8:
            _SELECTION_MEMO.popitem(last=False)
    return overview_ctx


def _extract_raw_reasons(proposal_or_draft: dict) -> tuple[str, ...]:
    reasons: list[str] = []
    try:
        report = proposal_or_draft.get('report')
        if isinstance(report, dict):
            for r in report.get('reasons', ()):
                if r:
                    reasons.append(str(r))
        elif isinstance(report, (list, tuple)):
            for item in report:
                if isinstance(item, dict):
                    for r in item.get('reasons', ()):
                        if r:
                            reasons.append(str(r))
        for r in proposal_or_draft.get('wire_precheck_reasons', ()):
            if r:
                reasons.append(str(r))
    except Exception:
        pass
    deduped = list(dict.fromkeys(reasons))
    return tuple(deduped)


def _clean_technical_tokens(text: str) -> str:
    cleaned = _ID_TOKEN_RE.sub('', text)
    cleaned = _HEX_RE.sub('', cleaned)
    cleaned = re.sub(r'[:·/,\s]+$', '', cleaned)
    cleaned = re.sub(r'\s*(?:/|·|:)\s*(?=(?:/|·|:|$))', '', cleaned)
    cleaned = re.sub(r'\s{2,}', ' ', cleaned).strip(' ·/:-')
    return cleaned


def _road_exceeds_grade(scene, proposal: dict | None) -> bool:
    try:
        report = (proposal or {}).get('report', {})
        after = report.get('after') if isinstance(report, dict) else None
        if isinstance(after, dict) and len(after.get('points', ())) >= 2:
            pts = after['points']
            for a, b in zip(pts, pts[1:]):
                horiz = math.hypot(b[0] - a[0], b[1] - a[1])
                if horiz > 1e-6 and abs(b[2] - a[2]) / horiz > 0.10:
                    return True
        s = getattr(scene, 'bc_environment', None)
        if s is not None and s.road_action == 'CREATE':
            horiz = math.hypot(
                s.road_end_position[0] - s.road_position[0],
                s.road_end_position[1] - s.road_position[1],
            )
            if horiz > 1e-6 and abs(s.road_end_position[2] - s.road_position[2]) / horiz > 0.10:
                return True
    except Exception:
        pass
    return False


def _viewport_hides_scene_lights(context) -> bool:
    try:
        space = getattr(context, 'space_data', None)
        if space is None or getattr(space, 'type', '') != 'VIEW_3D':
            area = getattr(context, 'area', None)
            if area is not None and area.type == 'VIEW_3D':
                space = area.spaces.active
        if space is None:
            wm = getattr(context, 'window_manager', None)
            for window in (wm.windows if wm else ()):
                for area in window.screen.areas:
                    if area.type == 'VIEW_3D':
                        space = area.spaces.active
                        break
                if space is not None:
                    break
        shading = getattr(space, 'shading', None)
        if shading is None:
            return False
        if shading.type == 'MATERIAL':
            return not (shading.use_scene_world and shading.use_scene_lights)
        if shading.type == 'RENDERED':
            return not (
                getattr(shading, 'use_scene_world_render', True)
                and getattr(shading, 'use_scene_lights_render', True)
            )
        return True
    except Exception:
        return False


def _humanize_reasons(
    domain: str,
    blocked: bool,
    raw_reasons: tuple[str, ...],
    scene,
    proposal: dict | None = None,
) -> tuple[str, str, tuple[SmartFixOption, ...]]:
    joined = ' / '.join(raw_reasons)
    fixes: list[SmartFixOption] = []

    veg_blocked = blocked and (
        ('식생' in joined and any(k in joined for k in ('충돌', '침범', '보존할 수 없습니다')))
        or ('scatter:' in joined and '형상이 달라집니다' in joined)
    )

    if domain == 'ROAD' and blocked:
        grade_issue = (
            _road_exceeds_grade(scene, proposal)
            or any(k in joined for k in ('10%', '경사', '종단', '접합 높이'))
        )
        if grade_issue:
            fixes.append(
                SmartFixOption(
                    fix_id='CLAMP_ROAD_GRADE',
                    label_ko='도로 경사를 완만하게 자동 조정 (9.5%)',
                    label_en='Clamp road grade within 9.5%',
                    icon='OUTLINER_OB_CURVE',
                )
            )
            if veg_blocked:
                fixes.append(
                    SmartFixOption(
                        fix_id='CLEAR_OBSTRUCTING_TREES',
                        label_ko='걸리는 주변 나무·조경 자동 정리 후 바로 설치',
                        label_en='Clear obstructing plants and apply immediately',
                        icon='BRUSH_DATA',
                        target_id=domain,
                    )
                )
            return (
                '도로 경사가 가파르거나 지면 높이와 어긋납니다. 자동 보정 버튼으로 완만하게 맞춰 보세요.',
                'Road slope is too steep or mismatched with terrain height. Try auto-clamping the grade.',
                tuple(fixes),
            )

    if domain == 'FENCE' and blocked:
        gate_kind = getattr(getattr(scene, 'bc_environment', None), 'fence_gate', '')
        after_gate = ((proposal or {}).get('report', {}) or {}).get('after', {})
        if isinstance(after_gate, dict):
            gate_rec = after_gate.get('gate') or {}
            if gate_rec.get('kind'):
                gate_kind = gate_rec['kind']
        swing_blocked = gate_kind == 'SWING' and any(
            k in joined for k in ('여닫이', '이동 여유', '통과 여유', '통과 공간', '충돌', '필지 밖', '범위 밖')
        )
        if swing_blocked:
            fixes.append(
                SmartFixOption(
                    fix_id='SWITCH_SLIDE_GATE',
                    label_ko='미닫이 대문으로 전환해 공간 확보',
                    label_en='Switch to sliding gate',
                    icon='MOD_BUILD',
                )
            )
            return (
                '여닫이 대문이 열릴 회전 공간이 부족하거나 주변과 겹칩니다. 미닫이 대문으로 바꾸면 바로 해결됩니다.',
                'Not enough swing clearance for this gate. Switch to a sliding gate to fit.',
                tuple(fixes),
            )

    if not raw_reasons:
        return ('', '', tuple(fixes))

    if veg_blocked:
        fixes.append(
            SmartFixOption(
                fix_id='CLEAR_OBSTRUCTING_TREES',
                label_ko='걸리는 주변 나무·조경 자동 정리 후 바로 설치',
                label_en='Clear obstructing plants and apply immediately',
                icon='BRUSH_DATA',
                target_id=domain,
            )
        )
    if domain == 'BRIDGE' and blocked:
        if any(k in joined for k in ('지면과 교차', '지면에 묻히거나', '지지 높이가 부족', '종단 경사 제한')):
            fixes.insert(
                0,
                SmartFixOption(
                    fix_id='AUTO_FIT_BRIDGE_TERRAIN',
                    label_ko='다리 양 끝 높이와 골짜기 지형 자동 맞춤 후 설치',
                    label_en='Auto-fit bridge landings & valley terrain',
                    icon='MOD_BUILD',
                    target_id='BRIDGE',
                ),
            )
            return (
                '다리 양 끝 높이 차이가 크거나 지형 굴곡에 상판이 닿습니다. 위 자동 맞춤 버튼을 누르면 지형·진입 높이를 다듬어 바로 설치합니다.',
                'Bridge slope or terrain clearance mismatch. Click above to auto-fit landings and place the bridge.',
                tuple(fixes),
            )
        if '직선 상판 길이' in joined:
            return (
                '다리를 놓으려면 두 지점 사이 거리가 약 5m~110m 사이여야 합니다. 양 끝 지점을 조금 더 넓게 찍어 보세요.',
                'Bridge span requires endpoints roughly 5m to 110m apart.',
                tuple(fixes),
            )
    if '다른 도로' in joined and ('교차' in joined or '접촉' in joined):
        return (
            '다른 도로와 맞닿거나 교차합니다. 도로 연결 방식을 선택하거나 끝점 위치를 조금 옮겨 보세요.',
            'Touches or crosses another road. Choose a junction connection mode or move the endpoints.',
            tuple(fixes),
        )
    if any(k in joined for k in ('보호된 대지', '건물 형상', '건물과 겹칩니다', '기존 보호 대상과 충돌')):
        return (
            '기존 도로·건물이나 보호된 대지 영역과 겹칩니다. 기존 도로·건물에서 조금 띄워 배치해 보세요.',
            'Overlaps an existing road, building, or protected site pad. Leave more clearance.',
            tuple(fixes),
        )
    if any(k in joined for k in ('꺾임이 너무 급', '자기 교차', '마이터 길이', '되접힙니다')):
        return (
            '경로가 너무 급격하게 꺾여 면이 겹칩니다. 제어점 간격을 넓혀 완만하게 다듬어 보세요.',
            'Path bends too sharply or self-intersects. Smooth out the control points.',
            tuple(fixes),
        )
    if any(k in joined for k in ('범위 밖', '벗어납니다', '포함하지 못합니다')):
        return (
            '지정된 필지나 지면 경계 밖으로 벗어났습니다. 안쪽으로 옮기거나 폭·크기를 줄여 보세요.',
            'Extends outside the parcel or ground boundary. Move inward or reduce size.',
            tuple(fixes),
        )
    if any(k in joined for k in ('잠금', '분리', '직접 수정', '직접 편집')):
        return (
            '잠겨 있거나 직접 수정한 오브젝트가 포함되어 안전하게 보호했습니다. 잠금 해제 또는 복원 후 다시 시도하세요.',
            'Locked or manually edited objects are protected from automatic overwrite.',
            tuple(fixes),
        )
    if veg_blocked:
        return (
            '놓으려는 위치에 주변 나무·수풀·바위가 걸려 있습니다. 위 버튼을 누르면 방해되는 조경만 정리하고 곧바로 설치합니다.',
            'Nearby trees or plants are in the way. Click above to clear obstructing plants and place immediately.',
            tuple(fixes),
        )

    cleaned = [_clean_technical_tokens(r) for r in raw_reasons]
    cleaned = [c for c in cleaned if c]
    summary_ko = cleaned[0] if cleaned else '입력 조건을 확인한 뒤 다시 미리보기해 주세요.'
    if len(cleaned) > 1:
        summary_ko += f' (외 {len(cleaned) - 1}건)'
    return (
        summary_ko,
        'Review the highlighted constraint in the viewport and adjust parameters.',
        tuple(fixes),
    )


def active_draft_status(context) -> DraftStatus:
    """Inspect all subsystem draft dictionaries without mutating any Blender state."""
    scene = getattr(context, 'scene', None)
    if scene is None:
        return DraftStatus()

    ptr = scene.as_pointer()

    # 1. Compositor draft or active frame capture
    try:
        from building_creator.blender import compositor_runtime
        comp_draft = compositor_runtime._drafts.get(ptr)
        comp_capture = compositor_runtime._captures.get(ptr)
        if comp_draft is not None or comp_capture is not None:
            is_frame_only = bool(comp_draft and comp_draft.get('kind') == 'FRAME')
            waiting_capture = bool(comp_draft is None and comp_capture is not None)
            return DraftStatus(
                active=True,
                domain='COMPOSITOR',
                title_ko='분위기 합성 미리보기',
                title_en='Compositing preview',
                blocked=waiting_capture,
                friendly_reason_ko=(
                    '범위 프레임 확인 모드입니다. 시퀀스 렌더를 실행하거나 미리보기를 닫으세요.'
                    if is_frame_only
                    else '분리 캡처를 준비 중입니다. 완료 후 미리보기를 갱신하세요.'
                    if waiting_capture
                    else ''
                ),
                friendly_reason_en=(
                    'Sequence frame inspection mode. Render sequence or close preview.'
                    if is_frame_only
                    else 'Separated frame capture in progress.'
                    if waiting_capture
                    else ''
                ),
                apply_operator='' if is_frame_only else (
                    'building_creator.compositor_controls'
                    if waiting_capture
                    else 'building_creator.compositor_publish'
                ),
                apply_kwargs=(
                    {}
                    if is_frame_only
                    else {'action': 'PREVIEW'}
                    if waiting_capture
                    else {'action': 'CONFIRM'}
                ),
                cancel_operator='building_creator.compositor_controls',
                cancel_kwargs={'action': 'CANCEL'},
            )
    except Exception:
        pass

    # 2. Scene Look lighting preview
    try:
        from building_creator.blender import look_runtime
        look_draft = look_runtime._drafts.get(ptr)
        if look_draft is not None:
            fixes: list[SmartFixOption] = []
            reason_ko = ''
            reason_en = ''
            if _viewport_hides_scene_lights(context):
                fixes.append(
                    SmartFixOption(
                        fix_id='ENABLE_SCENE_LIGHT_VIEW',
                        label_ko='뷰포트 실제 조명 표시 켜기',
                        label_en='Show scene lights in viewport',
                        icon='SHADING_RENDERED',
                    )
                )
                reason_ko = '현재 뷰포트 셰이딩에서 장면 조명이 꺼져 있습니다. 아래 버튼으로 바로 확인할 수 있습니다.'
                reason_en = 'Viewport shading is hiding scene lights. Click below to preview lighting live.'
            return DraftStatus(
                active=True,
                domain='LOOK',
                title_ko='시간대·조명 미리보기',
                title_en='Scene lighting preview',
                blocked=False,
                friendly_reason_ko=reason_ko,
                friendly_reason_en=reason_en,
                apply_operator='building_creator.scene_look_confirm',
                apply_kwargs={},
                cancel_operator='building_creator.scene_look_controls',
                cancel_kwargs={'action': 'CANCEL'},
                smart_fixes=tuple(fixes),
            )
    except Exception:
        pass

    # 3. Specific environment/village subsystem drafts (checked BEFORE generic environment._previews)
    subsystem_specs = (
        ('ROAD', '도로 편집 미리보기', 'Road edit preview', 'building_creator.operators.roads', False, 'building_creator.road_edit'),
        ('JUNCTION', '교차로 편집 미리보기', 'Junction preview', 'building_creator.operators.road_junctions', False, 'building_creator.road_junction'),
        ('CROSSING', '횡단보도 미리보기', 'Crossing preview', 'building_creator.operators.road_crossings', True, 'building_creator.road_crossing_edit'),
        ('FENCE', '담장·대문 미리보기', 'Fence & gate preview', 'building_creator.operators.fences', False, 'building_creator.fence'),
        ('YARD', '포장 마당 미리보기', 'Paved yard preview', 'building_creator.operators.yards', True, 'building_creator.yard_edit'),
        ('FACILITY', '거리 시설물 미리보기', 'Facility preview', 'building_creator.operators.facilities', True, 'building_creator.facility_edit'),
        ('UTILITY', '공중 전선 미리보기', 'Utility wire preview', 'building_creator.operators.utility_connections', True, 'building_creator.utility_connection_edit'),
        ('WATER', '하천·수로 미리보기', 'Waterway preview', 'building_creator.operators.water_network', True, 'building_creator.water_network_edit'),
        ('COAST', '해안·바다 미리보기', 'Coast preview', 'building_creator.operators.coasts', False, 'building_creator.coast_edit'),
        ('CULTIVATION', '경작 필지 미리보기', 'Farmland preview', 'building_creator.operators.cultivation', False, 'building_creator.cultivation_edit'),
        ('BRIDGE', '교량 미리보기', 'Bridge preview', 'building_creator.operators.bridges', True, 'building_creator.bridge_edit'),
        ('PARCEL', '필지 경계 미리보기', 'Parcel boundary preview', 'building_creator.operators.parcels', True, 'building_creator.parcel_boundary'),
        ('LAYOUT', '필지 건물 자동배치 미리보기', 'Parcel auto-layout preview', 'building_creator.operators.parcel_layout', False, 'building_creator.parcel_layout'),
        ('MOVEMENT', '집·필지 이동 미리보기', 'House/parcel move preview', 'building_creator.operators.parcel_movement', False, 'building_creator.parcel_movement'),
        ('REGION', '구역 경계 미리보기', 'Region boundary preview', 'building_creator.operators.regions', True, 'building_creator.region_boundary'),
        ('GROUND', '편집용 지면 미리보기', 'Editable ground preview', 'building_creator.operators.ground', True, 'building_creator.ground_copy'),
        ('VEGETATION', '식생 편집 미리보기', 'Vegetation preview', 'building_creator.operators.vegetation', False, 'building_creator.vegetation'),
        ('VILLAGE', '마을 작업 미리보기', 'Village preview', 'building_creator.operators.village', False, 'building_creator.village'),
    )

    import importlib
    for domain, title_ko, title_en, module_path, wrapped, op_idname in subsystem_specs:
        try:
            mod = importlib.import_module(module_path)
            entry = getattr(mod, '_drafts', {}).get(ptr)
            if entry is None:
                continue
            proposal = entry.get('proposal', entry) if (wrapped and isinstance(entry, dict)) else entry
            blocked = bool(proposal.get('blocked', False)) if isinstance(proposal, dict) else False
            raw_reasons = _extract_raw_reasons(proposal if isinstance(proposal, dict) else {})
            friendly_ko, friendly_en, fixes = _humanize_reasons(
                domain,
                blocked,
                raw_reasons,
                scene,
                proposal if isinstance(proposal, dict) else None,
            )
            return DraftStatus(
                active=True,
                domain=domain,
                title_ko=title_ko,
                title_en=title_en,
                blocked=blocked,
                friendly_reason_ko=friendly_ko,
                friendly_reason_en=friendly_en,
                raw_reasons=raw_reasons,
                apply_operator=op_idname,
                apply_kwargs={'action': 'APPLY'},
                cancel_operator=op_idname,
                cancel_kwargs={'action': 'CANCEL'},
                smart_fixes=fixes,
            )
        except Exception:
            continue

    # 4. Initial standalone environment blockout preview (owner is absent or 'ENVIRONMENT')
    try:
        from building_creator.operators import environment as env_op
        prev = env_op._previews.get(ptr)
        if isinstance(prev, dict) and prev.get('owner') in (None, 'ENVIRONMENT'):
            return DraftStatus(
                active=True,
                domain='ENVIRONMENT',
                title_ko='새 배경 블록아웃 미리보기',
                title_en='New scene blockout preview',
                blocked=False,
                friendly_reason_ko='뷰포트의 전체 윤곽을 확인한 뒤 변경 확정을 누르면 실제 지형·도로·건물이 생성됩니다.',
                friendly_reason_en='Confirm to realize the full terrain, roads, and starter buildings.',
                apply_operator='building_creator.environment',
                apply_kwargs={'action': 'APPLY'},
                cancel_operator='building_creator.environment',
                cancel_kwargs={'action': 'CANCEL'},
            )
    except Exception:
        pass

    return DraftStatus()


def _deselect_all_objects(context) -> None:
    scene = getattr(context, 'scene', None)
    view_layer = getattr(context, 'view_layer', None) or (
        scene.view_layers[0] if scene and scene.view_layers else None
    )
    for obj in list(getattr(context, 'selected_objects', ()) or (scene.objects if scene else ())):
        try:
            if view_layer is not None:
                if obj.select_get(view_layer=view_layer):
                    obj.select_set(False, view_layer=view_layer)
            elif obj.select_get():
                obj.select_set(False)
        except Exception:
            pass
    if view_layer is not None:
        try:
            view_layer.objects.active = None
        except Exception:
            pass


def _select_single_object(context, obj) -> None:
    if obj is None:
        return
    _deselect_all_objects(context)
    scene = getattr(context, 'scene', None)
    view_layer = getattr(context, 'view_layer', None) or (
        scene.view_layers[0] if scene and scene.view_layers else None
    )
    try:
        if view_layer is not None:
            obj.select_set(True, view_layer=view_layer)
            view_layer.objects.active = obj
        else:
            obj.select_set(True)
    except Exception:
        pass


class BC_OT_hub_navigate(bpy.types.Operator):
    """Coarse-to-fine breadcrumb and stage navigation operator for Guided Hub."""
    bl_idname = 'building_creator.hub_navigate'
    bl_label = '허브 단계·범위 이동 / Hub Navigate'
    bl_options = {'REGISTER', 'UNDO'}

    action: EnumProperty(
        items=[
            ('ZOOM_SCENE', '전체 풍경', '전체 풍경 개요로 이동'),
            ('ZOOM_VILLAGE', '마을 범위', '선택 마을 범위 보기로 이동'),
            ('ZOOM_BUILDING', '건물 전체', '건물 전체 편집 단위로 이동'),
            ('ZOOM_PART', '개별 부품', '건물 개별 부품 편집 단위로 전환'),
            ('STAGE', '단계 전환', '상단 제작 단계 전환'),
            ('SELECT_ENTITY', '대상 선택', '지정 환경·건물 요소 선택'),
        ],
        default='ZOOM_SCENE',
    )
    target_id: StringProperty(default='', options={'SKIP_SAVE'})
    stage: StringProperty(default='', options={'SKIP_SAVE'})

    def execute(self, context):
        from building_creator.operators.jobs import generation_running
        scene = getattr(context, 'scene', None)
        if scene is None:
            return {'CANCELLED'}
        if generation_running() or getattr(scene.bc_environment, 'busy', False):
            self.report({'WARNING'}, '진행 중인 작업을 먼저 완료하거나 취소하세요.')
            return {'CANCELLED'}

        settings = scene.bc_settings
        env_settings = scene.bc_environment

        if self.action == 'ZOOM_SCENE':
            _deselect_all_objects(context)
            settings.selection_zoom = 'BUILDING'
            env_settings.village_selection_id = 'SCENE'
            sel = classify_selection(context)
            settings.hub_stage = 'BIG_PICTURE' if sel.kind == 'EMPTY_SCENE' else 'REFINE'
            return {'FINISHED'}

        if self.action == 'ZOOM_VILLAGE':
            env_settings.village_selection_id = self.target_id or 'SCENE'
            _deselect_all_objects(context)
            settings.selection_zoom = 'BUILDING'
            settings.hub_stage = 'REFINE'
            return {'FINISHED'}

        if self.action == 'ZOOM_BUILDING':
            settings.selection_zoom = 'BUILDING'
            settings.hub_stage = 'REFINE'
            tid = self.target_id
            if tid:
                city = _safe_load_city(scene)
                if city and tid in city.data.get('placements', {}):
                    from building_creator.operators.city import select_root
                    select_root(context, tid)
                    return {'FINISHED'}
                city_pid = _resolve_city_placement_for_design(scene, city, tid)
                if city_pid:
                    from building_creator.operators.city import select_root
                    select_root(context, city_pid)
                    return {'FINISHED'}
                candidates = [o for o in scene.objects if o.get('bc_building_id') == tid]
                if candidates:
                    preferred = (
                        next((o for o in candidates if o.get('bc_semantic') == 'BUILDING.MASSING'), None)
                        or next((o for o in candidates if 'FACADE' in str(o.get('bc_semantic', ''))), None)
                        or candidates[0]
                    )
                    _select_single_object(context, preferred)
            return {'FINISHED'}

        if self.action == 'ZOOM_PART':
            settings.hub_stage = 'REFINE'
            if self.target_id and self.target_id != 'TOGGLE':
                settings.selection_zoom = 'PART'
                found = next(
                    (o for o in scene.objects if o.get('bc_component_id') == self.target_id),
                    None,
                )
                if found is not None:
                    _select_single_object(context, found)
            else:
                settings.selection_zoom = (
                    'BUILDING' if settings.selection_zoom == 'PART' else 'PART'
                )
            return {'FINISHED'}

        if self.action == 'STAGE':
            if self.stage in ('BIG_PICTURE', 'REFINE', 'LOOK_EXPORT'):
                settings.hub_stage = self.stage
            return {'FINISHED'}

        if self.action == 'SELECT_ENTITY':
            tid = self.target_id
            if not tid:
                return {'FINISHED'}
            settings.hub_stage = 'REFINE'
            city = _safe_load_city(scene)
            if city and tid in city.data.get('placements', {}):
                from building_creator.operators.city import select_root
                select_root(context, tid)
                return {'FINISHED'}
            plan = _safe_load_env_plan(scene)
            if plan is not None:
                matched_cid = ''
                if tid in plan.component_index:
                    matched_cid = tid
                else:
                    for comp in plan.components:
                        sem = comp.component.get('semantic', '')
                        if sem == tid or sem.startswith(tid + ':'):
                            matched_cid = comp.component_id
                            break
                if matched_cid:
                    target_obj = next(
                        (o for o in scene.objects if o.get('bc_environment_component') == matched_cid),
                        None,
                    )
                    if target_obj is not None:
                        _select_single_object(context, target_obj)
                        return {'FINISHED'}
            by_name = scene.objects.get(tid)
            if by_name is not None:
                _select_single_object(context, by_name)
            return {'FINISHED'}

        return {'FINISHED'}


def _tag_redraw_view3d(scene) -> None:
    wm = getattr(bpy.context, 'window_manager', None)
    if wm is None:
        return
    for window in wm.windows:
        if window.scene == scene:
            for area in window.screen.areas:
                if area.type == 'VIEW_3D':
                    area.tag_redraw()


def _sync_environment_selection(scene, env, sel: SelectionContext) -> None:
    s = scene.bc_environment
    data = env.data
    kind = sel.kind
    ids = sel.ids

    if kind == 'ROAD':
        rid = ids.get('road_id', '')
        road = data.get('roads', {}).get(rid)
        if not road:
            return
        from building_creator.core.frames import point
        from building_creator.core.road_curves import controls
        from building_creator.core.road_lanes import layout as lane_layout
        from building_creator.core.roads import identities

        s.road_selection_id = rid
        if road.get('region_id'):
            s.road_region_id = road['region_id']
        s.frontage_road_id = rid
        s.road_edit_width = road['width']
        s.road_edit_sidewalk = road.get('sidewalk', 0.0)
        pts, segs = identities(road, rid)
        lanes = lane_layout(road) or {'count': 2, 'forward': 1, 'forward_side': 'RIGHT'}
        s.road_lane_count = lanes['count']
        s.road_lane_forward = lanes['forward']
        s.road_lane_side = lanes['forward_side']
        frame = data['frames'][road['frame_id']]
        if pts:
            if s.road_point_id not in pts:
                s.road_point_id = pts[0]
            s.road_position = point(frame, road['points'][pts.index(s.road_point_id)])
        if segs:
            if s.road_segment_id not in segs:
                s.road_segment_id = segs[0]
            ha, hb = controls({**road, 'point_ids': pts, 'segment_ids': segs}, s.road_segment_id)
            s.road_handle_start = point(frame, ha)
            s.road_handle_end = point(frame, hb)
        if s.road_action == 'CREATE':
            s.road_action = 'DIMENSIONS'
        return

    if kind == 'PARCEL':
        pid = ids.get('parcel_id', '')
        parcel = data.get('parcels', {}).get(pid)
        if not parcel:
            return
        from building_creator.core.frames import point
        s.parcel_selection_id = pid
        if parcel.get('region_id'):
            s.region_selection_id = parcel['region_id']
        s.fence_parcel_id = pid
        s.yard_parcel_id = pid
        s.move_parcel_id = pid
        s.cultivation_id = pid
        if s.parcel_operation == 'CREATE':
            s.parcel_operation = 'MOVE'
        if parcel.get('polygon'):
            idx = min(max(1, s.parcel_index), len(parcel['polygon']))
            s.parcel_index = idx
            s.parcel_position = point(data['frames'][parcel['frame_id']], parcel['polygon'][idx - 1])[:2]
        has_fence = any(
            f.get('parcel_id') == pid and not f.get('shared')
            for f in data.get('fences', {}).values()
        )
        s.fence_shared = False
        s.fence_action = 'EDIT' if has_fence else 'CREATE'
        if not has_fence:
            sites = [k for k, v in data.get('sites', {}).items() if v.get('parcel_id') == pid]
            if len(sites) == 1:
                s.fence_site_id = sites[0]
        saved_msg = s.message
        try:
            from building_creator.blender import cultivation_editor
            from building_creator.core.cultivation import known as known_cult, record as cult_record
            s.cultivation_operation = 'EDIT' if known_cult(cult_record(parcel)) else 'CREATE'
            cultivation_editor.load(scene)
        except Exception:
            pass
        finally:
            s.message = saved_msg
        return

    if kind == 'FENCE':
        fid = ids.get('fence_id', '')
        pid = ids.get('parcel_id', '')
        part_id = ids.get('part_id', '')
        fence = data.get('fences', {}).get(fid)
        if not fence:
            return
        is_shared = bool(fence.get('shared'))
        s.fence_shared = is_shared
        if part_id:
            s.fence_asset_panel_id = part_id
        if is_shared:
            s.fence_shared_id = fid
            saved_msg = s.message
            try:
                from building_creator.blender import shared_fence_runtime
                shared_fence_runtime.load(scene)
            finally:
                s.message = saved_msg
            return
        parcel = data.get('parcels', {}).get(pid)
        if not parcel:
            return
        from building_creator.core.fences import ordered_edges
        s.fence_parcel_id = pid
        s.parcel_selection_id = pid
        if parcel.get('region_id'):
            s.region_selection_id = parcel['region_id']
        raw_edge = ids.get('edge_index', '')
        edge_idx = int(raw_edge) if raw_edge.isdigit() else s.fence_edge
        edge_idx = min(max(0, edge_idx), max(0, len(parcel['polygon']) - 1))
        s.fence_edge = edge_idx
        s.fence_action = 'EDIT'
        eid, edge = ordered_edges(parcel, fence)[edge_idx]
        for key in ('kit', 'material', 'height', 'inset', 'mode', 'omitted'):
            setattr(s, 'fence_' + key, edge[key])
        gate = fence.get('gate')
        if gate and gate.get('edge_id') == eid:
            s.fence_gate = gate['kind']
            s.fence_gate_width = gate['width']
            s.fence_gate_position = gate['position']
            s.fence_site_id = gate['site_id']
            s.fence_opened = gate['opened']
        else:
            s.fence_gate = 'KEEP'
        s.fence_joint_style = 'KEEP'
        return

    if kind == 'YARD':
        yid = ids.get('yard_id', '')
        pid = ids.get('parcel_id', '')
        parcel = data.get('parcels', {}).get(pid)
        if not parcel:
            return
        from building_creator.core.yards import patches
        s.yard_parcel_id = pid
        s.parcel_selection_id = pid
        s.yard_selection_id = yid
        s.yard_action = 'STYLE'
        patch = next((p for p in patches(parcel.get('yard')) if p.get('yard_id') == yid), None)
        if patch and patch.get('material') in ('sidewalk', 'retaining', 'rock'):
            s.yard_material = patch['material']
        return

    if kind == 'CULTIVATION':
        pid = ids.get('parcel_id', '')
        parcel = data.get('parcels', {}).get(pid)
        if not parcel:
            return
        s.cultivation_id = pid
        s.parcel_selection_id = pid
        if parcel.get('region_id'):
            s.region_selection_id = parcel['region_id']
        s.cultivation_operation = 'EDIT'
        saved_msg = s.message
        try:
            from building_creator.blender import cultivation_editor
            cultivation_editor.load(scene)
        finally:
            s.message = saved_msg
        return

    if kind in ('FACILITY', 'POLE'):
        fid = ids.get('facility_id', '')
        fac = data.get('facilities', {}).get(fid)
        if not fac:
            return
        from building_creator.core.facilities import known as known_facility
        from building_creator.core.frames import point
        if not known_facility(fac):
            return
        frame = data['frames'][fac['frame_id']]
        s.facility_selection_id = fid
        s.facility_region_id = fac['region_id']
        s.facility_action = 'MOVE'
        s.facility_upgrade_asset = False
        s.facility_kind = fac['asset_kind']
        s.facility_position = point(frame, fac['position'])[:2]
        s.facility_yaw = fac['yaw'] + frame['yaw']
        binding = fac.get('surface_binding')
        s.facility_mount_mode = binding['mode'] if binding else 'GROUND'
        if binding:
            s.facility_road_id = binding['road_id']
            s.facility_segment_id = binding['segment_id']
            s.facility_surface_side = binding['side']
            s.facility_surface_station = binding['station']
            s.facility_surface_inset = binding['inset']
            s.facility_surface_facing = binding['facing']
        if fac['asset_kind'] == 'STREETLIGHT' and 'lighting' in fac:
            light = fac['lighting']
            s.facility_light_enabled = light['enabled']
            s.facility_light_energy = light['energy']
            s.facility_light_color = light['color']
        if 'road_sign' in fac:
            for field in ('rule', 'travel', 'speed', 'arrow', 'junction_id', 'crossing_id', 'exit_road_id'):
                setattr(s, 'facility_sign_' + field, fac['road_sign'][field])
        if kind == 'POLE':
            if not s.utility_source_id or s.utility_source_id == 'NONE':
                s.utility_source_id = fid
            elif s.utility_source_id != fid and (not s.utility_target_id or s.utility_target_id == 'NONE'):
                s.utility_target_id = fid
        return

    if kind == 'WIRE':
        span_id = ids.get('span_id', '')
        span = data.get('utility_spans', {}).get(span_id)
        if not span:
            return
        from building_creator.core.utility_connections import CROSS_VILLAGE_VERSION, known as known_span
        if not known_span(span):
            return
        s.utility_selection_id = span_id
        s.utility_action = 'EDIT'
        s.utility_source_id = span['source_facility_id']
        s.utility_target_id = span['target_facility_id']
        s.utility_sag = span['sag']
        s.utility_ground_clearance = span['clearance']['ground']
        s.utility_road_clearance = span['clearance']['road']
        s.utility_cross_village = span['utility_span_version'] == CROSS_VILLAGE_VERSION
        return

    if kind == 'JUNCTION':
        jid = ids.get('junction_id', '')
        junc = data.get('road_junctions', {}).get(jid)
        if not junc:
            return
        s.junction_id = jid
        s.crossing_junction_id = jid
        s.junction_kind = junc['kind']
        s.junction_region_id = junc['region_id']
        if len(junc.get('members', ())) >= 2:
            m0, m1 = junc['members'][0], junc['members'][1]
            s.junction_road_a_id = m0['road_id']
            s.junction_road_b_id = m1['road_id']
            if m0.get('segment_id'):
                s.junction_segment_a_id = m0['segment_id']
            if m1.get('segment_id'):
                s.junction_segment_b_id = m1['segment_id']
            if m1.get('point_id'):
                s.junction_point_b_id = m1['point_id']
            ra = data['roads'].get(s.junction_road_a_id)
            rb = data['roads'].get(s.junction_road_b_id)
            if ra:
                s.junction_width_a = ra['width']
                s.junction_walk_a = ra.get('sidewalk', 0.0)
            if rb:
                s.junction_width_b = rb['width']
                s.junction_walk_b = rb.get('sidewalk', 0.0)
        s.junction_height = junc['center'][2] + data['frames'][junc['frame_id']]['origin'][2]
        return

    if kind == 'CROSSING':
        jid = ids.get('junction_id', '')
        xid = ids.get('crossing_id', '')
        crossing = data.get('road_junctions', {}).get(jid, {}).get('crossings', {}).get(xid)
        if not crossing:
            return
        from building_creator.core.road_crossings import known as known_crossing
        if not known_crossing(crossing):
            return
        s.crossing_junction_id = jid
        s.crossing_selection_id = xid
        s.crossing_action = 'EDIT'
        s.crossing_road_id = crossing['road_id']
        s.crossing_leg = str(crossing['leg'])
        s.crossing_offset = crossing['offset']
        s.crossing_band = crossing['band_width']
        s.crossing_ramp = crossing['ramp_length']
        s.crossing_rule = crossing['infrastructure_rule']
        return

    if kind == 'CONNECTION_HUB':
        hid = ids.get('hub_id', '')
        hub = data.get('connection_hubs', {}).get(hid)
        if not hub:
            return
        if hub.get('region_id'):
            s.region_selection_id = hub['region_id']
        s.hub_selection_id = hid
        if hub.get('style') in ('BRIDGEHEAD', 'PLAZA', 'ROUNDABOUT'):
            s.hub_style = hub['style']
        if isinstance(hub.get('radius'), (int, float)):
            s.hub_radius = float(hub['radius'])
        if hub.get('material') in ('sidewalk', 'asphalt', 'retaining'):
            s.hub_material = hub['material']
        s.hub_height_offset = 0.0
        return

    if kind == 'BRIDGE':
        bid = ids.get('bridge_id', '')
        bridge = data.get('bridges', {}).get(bid)
        if not bridge:
            return
        if bridge.get('region_id'):
            s.region_selection_id = bridge['region_id']
        s.bridge_id = bid
        s.bridge_action = 'EDIT'
        saved_msg = s.message
        try:
            from building_creator.blender import bridge_editor
            bridge_editor.load(scene)
        finally:
            s.message = saved_msg
        return

    if kind == 'WATER':
        rid = ids.get('region_id', '')
        if rid:
            s.region_selection_id = rid
        wmode = ids.get('water_mode', 'EDGE')
        s.water_mode = wmode
        if wmode == 'NODE':
            s.water_node_id = ids.get('water_node_id', '')
            s.water_node_action = 'EDIT'
        else:
            s.water_edge_id = ids.get('water_edge_id', '')
            s.water_edge_action = 'EDIT'
        saved_msg = s.message
        try:
            from building_creator.blender import water_editor
            water_editor.load(scene)
        finally:
            s.message = saved_msg
        return

    if kind == 'COAST':
        cid = ids.get('coast_id', '')
        coast = data.get('coasts', {}).get(cid)
        if not coast:
            return
        s.coast_id = cid
        if coast.get('region_id'):
            s.region_selection_id = coast['region_id']
        saved_msg = s.message
        try:
            from building_creator.blender import coast_editor
            coast_editor.load(scene)
        finally:
            s.message = saved_msg
        return

    if kind == 'REGION':
        rid = ids.get('region_id', '')
        region = data.get('regions', {}).get(rid)
        if not region:
            return
        s.region_selection_id = rid
        if s.region_operation == 'CREATE':
            s.region_operation = 'MOVE'
        if 'polygon' in region:
            from building_creator.core.frames import point
            from building_creator.core.regions import polygon
            poly = polygon(region)
            if poly:
                idx = min(max(1, s.region_index), len(poly))
                s.region_index = idx
                frame = data.get('frames', {}).get(region.get('frame_id'), {'origin': [0, 0, 0], 'yaw': 0})
                s.region_position = point(frame, [*poly[idx - 1], 0])[:2]
        return

    if kind in ('TERRAIN', 'VEGETATION'):
        gid = ids.get('ground_id', '')
        ground = data.get('grounds', {}).get(gid)
        if not ground:
            return
        if ground.get('kind') != 'EXTERNAL':
            s.veg_ground_id = gid
            if kind == 'TERRAIN':
                s.region_create_ground_id = gid
        if ground.get('owner_id') in data.get('villages', {}):
            s.village_selection_id = ground['owner_id']


class SelectionSyncRuntime:
    """Deferred main-thread selection synchronizer for Guided Hub mode."""
    _last_key: tuple | None = None

    @classmethod
    def _run_timer(cls):
        try:
            ctx = bpy.context
            scene = getattr(ctx, 'scene', None)
            if scene is None or not hasattr(scene, 'bc_settings') or not hasattr(scene, 'bc_environment'):
                return None
            if scene.bc_settings.ui_mode != 'GUIDED':
                return None
            from building_creator.operators.jobs import generation_running
            if (
                generation_running()
                or scene.bc_environment.busy
                or scene.get('bc_preview')
                or getattr(getattr(scene, 'bc_city', None), 'active', False)
                or active_draft_status(ctx).active
            ):
                return None

            sel = classify_selection(ctx)
            if sel.kind in ('EMPTY_SCENE', 'WORLD_OVERVIEW'):
                return None

            if scene.bc_settings.hub_stage == 'BIG_PICTURE':
                scene.bc_settings.hub_stage = 'REFINE'

            if sel.kind == 'STANDALONE_BUILDING' or (
                sel.kind == 'BUILDING_PART' and not sel.ids.get('placement_id')
            ):
                bid = sel.ids.get('building_id', '')
                bp = _safe_load_blueprint(bid)
                if bp is not None and not bp.read_only and scene.bc_settings.building_id != bid:
                    from building_creator.blender.property_groups.settings import synchronize
                    synchronize(scene.bc_settings, bp)
                _tag_redraw_view3d(scene)
                return None

            if sel.kind == 'CITY_BUILDING' or (
                sel.kind == 'BUILDING_PART' and sel.ids.get('placement_id')
            ):
                pid = sel.ids.get('placement_id', '')
                did = sel.ids.get('design_id') or sel.ids.get('building_id', '')
                city = _safe_load_city(scene)
                if pid:
                    scene.bc_environment.move_placement_id = pid
                if sel.ids.get('parcel_id'):
                    scene.bc_environment.move_parcel_id = sel.ids['parcel_id']
                if city and not city.read_only and sel.shared_count == 1 and did:
                    from building_creator.blender.design_edit_scope import _references
                    refs = _references(scene, city, did)
                    if len(refs) == 1 and refs[0]['placement_id'] == pid:
                        bp = _safe_load_blueprint(did)
                        if bp is not None and not bp.read_only:
                            scene.bc_city.edit_scope = 'ONE'
                            scene.bc_city.editing_placement = pid
                            if scene.bc_settings.building_id != did:
                                from building_creator.blender.property_groups.settings import synchronize
                                synchronize(scene.bc_settings, bp)
                _tag_redraw_view3d(scene)
                return None

            from building_creator.blender.adapters.environment import load_environment as auth_load_env
            env = auth_load_env(scene)
            if env is not None and not env.read_only:
                _sync_environment_selection(scene, env, sel)
                from building_creator.blender.live_apply import LiveAutoApplyRuntime
                LiveAutoApplyRuntime.record_current_baseline(scene)
                _tag_redraw_view3d(scene)
        except Exception:
            pass
        return None

    @classmethod
    def register(cls) -> None:
        cls._last_key = None
        if _on_depsgraph_update not in bpy.app.handlers.depsgraph_update_post:
            bpy.app.handlers.depsgraph_update_post.append(_on_depsgraph_update)
        for handler_name in ('load_pre', 'undo_post', 'redo_post'):
            handler_list = getattr(bpy.app.handlers, handler_name, None)
            if handler_list is not None and _on_state_reset not in handler_list:
                handler_list.append(_on_state_reset)

    @classmethod
    def unregister(cls) -> None:
        cls._last_key = None
        if bpy.app.timers.is_registered(cls._run_timer):
            bpy.app.timers.unregister(cls._run_timer)
        if _on_depsgraph_update in bpy.app.handlers.depsgraph_update_post:
            bpy.app.handlers.depsgraph_update_post.remove(_on_depsgraph_update)
        for handler_name in ('load_pre', 'undo_post', 'redo_post'):
            handler_list = getattr(bpy.app.handlers, handler_name, None)
            if handler_list is not None and _on_state_reset in handler_list:
                handler_list.remove(_on_state_reset)


@persistent
def _on_state_reset(*_unused):
    SelectionSyncRuntime._last_key = None
    _clear_read_caches()


@persistent
def _on_depsgraph_update(scene, *_unused):
    try:
        ctx = bpy.context
        active_scene = getattr(ctx, 'scene', None) or scene
        if active_scene is None or not hasattr(active_scene, 'bc_settings'):
            return
        if active_scene.bc_settings.ui_mode != 'GUIDED':
            return
        view_layer = getattr(ctx, 'view_layer', None) or (
            active_scene.view_layers[0] if active_scene.view_layers else None
        )
        active_obj = view_layer.objects.active if view_layer is not None else None
        active_name = active_obj.name if active_obj is not None else ''
        active_sel = (
            bool(active_obj.select_get(view_layer=view_layer))
            if (active_obj is not None and view_layer is not None)
            else False
        )
        key = (active_scene.as_pointer(), active_name, active_sel)
        if key == SelectionSyncRuntime._last_key:
            return
        SelectionSyncRuntime._last_key = key
        if not bpy.app.timers.is_registered(SelectionSyncRuntime._run_timer):
            bpy.app.timers.register(SelectionSyncRuntime._run_timer, first_interval=0.01)
    except Exception:
        pass


register = SelectionSyncRuntime.register
unregister = SelectionSyncRuntime.unregister

CLASSES = (BC_OT_hub_navigate,)
