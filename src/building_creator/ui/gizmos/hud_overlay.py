"""Lightweight read-only 2D viewport HUD overlay for guided selection and draft status.

Draws via `POST_PIXEL` only when `bc_settings.ui_mode == 'GUIDED'`. Never mutates
Blender scene data, objects, or documents inside the draw callback.
"""
from __future__ import annotations

import math

import blf
import bpy
import gpu
from gpu_extras.batch import batch_for_shader

_handle = None


def _visible_bounds(context) -> tuple[float, float, float]:
    """Return `(left, right, top)` inside `WINDOW` excluding overlapping sidebars/headers."""
    region = context.region
    left = 0.0
    right = float(region.width)
    top = float(region.height)
    area = context.area
    if area is None:
        return (left, right, top)
    for other in area.regions:
        if other.width <= 1 or other.height <= 1:
            continue
        if other.type == 'TOOLS' and other.x <= region.x + region.width * 0.5:
            left = max(left, float(other.x - region.x + other.width))
        elif other.type == 'UI' and other.x > region.x + region.width * 0.5:
            right = min(right, float(other.x - region.x))
        elif other.type in ('HEADER', 'TOOL_HEADER') and other.y >= region.y + region.height * 0.5:
            rel_bottom = float(other.y - region.y)
            if rel_bottom < top:
                top = max(float(region.height) * 0.5, rel_bottom)
    return (left, max(left, right), top)


def _rounded_perimeter(x: float, y: float, w: float, h: float, radius: float, segments: int = 6) -> list[tuple[float, float]]:
    """Build counter-clockwise perimeter points for a 2D rounded rectangle."""
    r = max(0.0, min(radius, w * 0.5, h * 0.5))
    if r <= 0.5:
        return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
    corners = (
        (x + w - r, y + h - r, 0.0),
        (x + r, y + h - r, math.pi * 0.5),
        (x + r, y + r, math.pi),
        (x + w - r, y + r, math.pi * 1.5),
    )
    pts: list[tuple[float, float]] = []
    for cx, cy, start_angle in corners:
        for step in range(segments + 1):
            angle = start_angle + (math.pi * 0.5) * (step / segments)
            pts.append((cx + math.cos(angle) * r, cy + math.sin(angle) * r))
    return pts


def _draw_pill(
    shader,
    x: float,
    y: float,
    w: float,
    h: float,
    radius: float,
    fill_color: tuple[float, float, float, float],
    border_color: tuple[float, float, float, float],
    border_px: float,
) -> None:
    """Draw a filled rounded pill with a crisp quad-ring accent border."""
    if w <= 2.0 or h <= 2.0:
        return
    outer = _rounded_perimeter(x, y, w, h, radius)
    n = len(outer)
    if n < 3:
        return

    shader.bind()
    shader.uniform_float('color', fill_color)
    fill_indices = [(0, i, i + 1) for i in range(1, n - 1)]
    batch_for_shader(shader, 'TRIS', {'pos': outer}, indices=fill_indices).draw(shader)

    t = max(1.0, min(border_px, w * 0.25, h * 0.25))
    inner = _rounded_perimeter(x + t, y + t, w - 2.0 * t, h - 2.0 * t, max(0.0, radius - t))
    if len(inner) == n:
        ring_verts = outer + inner
        ring_indices = []
        for i in range(n):
            nxt = (i + 1) % n
            ring_indices.append((i, nxt, n + nxt))
            ring_indices.append((i, n + nxt, n + i))
        shader.uniform_float('color', border_color)
        batch_for_shader(shader, 'TRIS', {'pos': ring_verts}, indices=ring_indices).draw(shader)


def _draw_dot(shader, cx: float, cy: float, radius: float, color: tuple[float, float, float, float]) -> None:
    steps = 14
    verts = [(cx, cy)] + [
        (cx + math.cos(i * math.tau / steps) * radius, cy + math.sin(i * math.tau / steps) * radius)
        for i in range(steps + 1)
    ]
    indices = [(0, i, i + 1) for i in range(1, steps + 1)]
    shader.bind()
    shader.uniform_float('color', color)
    batch_for_shader(shader, 'TRIS', {'pos': verts}, indices=indices).draw(shader)


def _truncate_text(font_id: int, text: str, max_width: float) -> str:
    value = str(text)
    if max_width <= 8.0:
        return ''
    if blf.dimensions(font_id, value)[0] <= max_width:
        return value
    while value and blf.dimensions(font_id, value + '…')[0] > max_width:
        value = value[:-1]
    return (value + '…') if value else ''


def _draw_text(font_id: int, text: str, x: float, y: float, size: float, color: tuple[float, float, float, float], max_width: float) -> None:
    blf.size(font_id, size)
    clipped = _truncate_text(font_id, text, max_width)
    if not clipped:
        return
    blf.position(font_id, x, y, 0)
    blf.color(font_id, *color)
    blf.draw(font_id, clipped)


def _active_picker_for_scene(scene):
    try:
        from building_creator.operators import viewport_pick
    except ImportError:
        return None
    for op in tuple(getattr(viewport_pick, '_active', ())):
        if getattr(op, '_alive', True) and getattr(op, '_scene', None) == scene:
            return op
    return None


def _active_brush_pill_for_scene(scene) -> tuple[str, tuple[float, float, float, float]] | None:
    try:
        from building_creator.operators import environment_brush, vegetation_brush
    except ImportError:
        return None
    for b in tuple(getattr(environment_brush, '_brushes', ())):
        if getattr(b, 'alive', False) and getattr(b, 'scene', None) == scene:
            return (
                '지형 높낮이 브러시 · 좌클릭 드래그: 땅 높이기  |  Shift+드래그: 땅 파기(낮추기)  |  Esc: 종료',
                (0.22, 0.86, 1.0, 0.96),
            )
    for b in tuple(getattr(vegetation_brush, '_brushes', ())):
        if getattr(b, 'alive', False) and getattr(b, 'scene', None) == scene:
            act = getattr(getattr(scene, 'bc_environment', None), 'veg_action', 'ADD')
            if act == 'REMOVE':
                return (
                    '나무·조경 지우개 브러시 · 좌클릭 드래그: 걸리는 나무·수풀·바위 지우기  |  Esc: 종료',
                    (1.0, 0.48, 0.24, 0.96),
                )
            return (
                '나무·풀 심기 브러시 · 좌클릭 드래그: 식물 심기  |  Esc: 종료',
                (0.24, 0.90, 0.50, 0.96),
            )
    return None


def _draw_hud_inner() -> None:
    context = bpy.context
    if context is None or context.scene is None or context.region is None:
        return
    region = context.region
    if region.type != 'WINDOW' or region.width < 120 or region.height < 80:
        return
    scene = context.scene
    if not hasattr(scene, 'bc_settings') or scene.bc_settings.ui_mode != 'GUIDED':
        return

    try:
        from building_creator.ui.preset_browser import is_open as browser_open
    except ImportError:
        browser_open = lambda _ctx: False  # noqa: E731

    ui_scale = float(context.preferences.system.ui_scale)
    left, right, top = _visible_bounds(context)
    avail_w = max(80.0, right - left - 24.0 * ui_scale)
    center_x = (left + right) * 0.5
    font_id = 0

    picker = _active_picker_for_scene(scene)
    brush_info = _active_brush_pill_for_scene(scene) if picker is None else None
    if picker is not None or brush_info is not None:
        if picker is not None:
            prompt = (
                getattr(picker, 'hud_prompt', '')
                or '클릭 조작 중 · 좌클릭: 지점 선택  |  우클릭·Esc: 취소'
            )
            accent = (0.20, 0.85, 0.98, 0.95)
        else:
            prompt, accent = brush_info
        font_size = 12.5 * ui_scale
        blf.size(font_id, font_size)
        text_w, text_h = blf.dimensions(font_id, prompt)
        pad_x = 18.0 * ui_scale
        dot_space = 14.0 * ui_scale
        pill_h = 34.0 * ui_scale
        pill_w = min(avail_w, max(220.0 * ui_scale, text_w + pad_x * 2.0 + dot_space))
        pill_x = center_x - pill_w * 0.5
        pill_y = (260.0 if browser_open(context) else 28.0) * ui_scale

        shader = gpu.shader.from_builtin('UNIFORM_COLOR')
        old_blend = gpu.state.blend_get()
        try:
            gpu.state.blend_set('ALPHA')
            _draw_pill(
                shader,
                pill_x,
                pill_y,
                pill_w,
                pill_h,
                pill_h * 0.5,
                (0.06, 0.09, 0.13, 0.92),
                accent,
                1.6 * ui_scale,
            )
            _draw_dot(
                shader,
                pill_x + pad_x,
                pill_y + pill_h * 0.5,
                4.2 * ui_scale,
                (accent[0], accent[1], accent[2], 1.0),
            )
            _draw_text(
                font_id,
                prompt,
                pill_x + pad_x + dot_space,
                pill_y + (pill_h - text_h) * 0.5 + 1.0 * ui_scale,
                font_size,
                (0.95, 0.98, 1.0, 1.0),
                pill_w - pad_x * 2.0 - dot_space,
            )
        finally:
            gpu.state.blend_set(old_blend)
        return

    try:
        from building_creator.blender.selection_intent import active_draft_status, classify_selection
    except ImportError:
        return

    draft = active_draft_status(context)
    if draft is not None and draft.active:
        if not draft.blocked:
            line1 = f'미리보기 중: {draft.title_ko}'
            border_color = (0.16, 0.82, 0.52, 0.96)
            dot_color = (0.20, 0.90, 0.58, 1.0)
        else:
            reason = draft.friendly_reason_ko or draft.title_ko
            line1 = f'확인 필요: {reason}'
            border_color = (0.96, 0.42, 0.22, 0.96)
            dot_color = (1.0, 0.48, 0.25, 1.0)

        if draft.smart_fixes:
            line2 = '오른쪽 패널의 [자동 보정] 버튼으로 원클릭 해결 가능'
        elif not draft.blocked and draft.domain == 'ENVIRONMENT':
            line2 = '건물(주황) · 도로(회색/노랑) · 물(파랑) · 필지(황금) · 지형(연녹)  |  우측 [변경 확정]'
        else:
            line2 = '오른쪽 Building Creator 패널 상단에서 [변경 확정] 또는 [취소]를 누르세요'

        size1 = 12.5 * ui_scale
        size2 = 11.0 * ui_scale
        blf.size(font_id, size1)
        w1, h1 = blf.dimensions(font_id, line1)
        blf.size(font_id, size2)
        w2, h2 = blf.dimensions(font_id, line2)

        pad_x = 18.0 * ui_scale
        dot_space = 14.0 * ui_scale
        pill_h = 52.0 * ui_scale
        content_w = max(w1 + dot_space, w2)
        pill_w = min(avail_w, max(280.0 * ui_scale, content_w + pad_x * 2.0))
        pill_x = center_x - pill_w * 0.5
        pill_y = (260.0 if browser_open(context) else 28.0) * ui_scale

        shader = gpu.shader.from_builtin('UNIFORM_COLOR')
        old_blend = gpu.state.blend_get()
        try:
            gpu.state.blend_set('ALPHA')
            _draw_pill(
                shader,
                pill_x,
                pill_y,
                pill_w,
                pill_h,
                13.0 * ui_scale,
                (0.07, 0.09, 0.12, 0.92),
                border_color,
                1.8 * ui_scale,
            )
            line1_y = pill_y + pill_h - 14.0 * ui_scale - h1 * 0.65
            line2_y = pill_y + 10.0 * ui_scale + h2 * 0.1
            _draw_dot(
                shader,
                pill_x + pad_x,
                line1_y + h1 * 0.42,
                4.2 * ui_scale,
                dot_color,
            )
            _draw_text(
                font_id,
                line1,
                pill_x + pad_x + dot_space,
                line1_y,
                size1,
                (0.97, 0.98, 1.0, 1.0),
                pill_w - pad_x * 2.0 - dot_space,
            )
            _draw_text(
                font_id,
                line2,
                pill_x + pad_x,
                line2_y,
                size2,
                (0.78, 0.83, 0.89, 0.96),
                pill_w - pad_x * 2.0,
            )
        finally:
            gpu.state.blend_set(old_blend)
        return

    selection = classify_selection(context)
    if selection is None or selection.kind in ('EMPTY_SCENE', 'WORLD_OVERVIEW'):
        return

    title = selection.title_ko
    badge_text = title if title.endswith('선택됨') else f'선택됨: {title}'
    font_size = 11.5 * ui_scale
    blf.size(font_id, font_size)
    tw, th = blf.dimensions(font_id, badge_text)
    pad_x = 12.0 * ui_scale
    dot_space = 12.0 * ui_scale
    badge_h = 26.0 * ui_scale
    badge_w = min(avail_w, max(96.0 * ui_scale, tw + pad_x * 2.0 + dot_space))
    badge_x = left + max(8.0 * ui_scale, (avail_w - badge_w) * 0.5)
    badge_y = min(float(region.height) - 46.0 * ui_scale, top - 38.0 * ui_scale)
    if badge_y < 8.0 * ui_scale:
        return

    shader = gpu.shader.from_builtin('UNIFORM_COLOR')
    old_blend = gpu.state.blend_get()
    try:
        gpu.state.blend_set('ALPHA')
        _draw_pill(
            shader,
            badge_x,
            badge_y,
            badge_w,
            badge_h,
            badge_h * 0.5,
            (0.08, 0.10, 0.14, 0.84),
            (0.28, 0.68, 0.95, 0.72),
            1.3 * ui_scale,
        )
        _draw_dot(
            shader,
            badge_x + pad_x,
            badge_y + badge_h * 0.5,
            3.5 * ui_scale,
            (0.32, 0.78, 1.0, 0.95),
        )
        _draw_text(
            font_id,
            badge_text,
            badge_x + pad_x + dot_space,
            badge_y + (badge_h - th) * 0.5 + 1.0 * ui_scale,
            font_size,
            (0.94, 0.97, 1.0, 0.98),
            badge_w - pad_x * 2.0 - dot_space,
        )
    finally:
        gpu.state.blend_set(old_blend)


def draw_hud() -> None:
    """SpaceView3D `POST_PIXEL` draw callback guarded against any runtime failure."""
    if bpy.app.background:
        return
    try:
        _draw_hud_inner()
    except Exception:
        return


def register() -> None:
    """Register the 2D guided HUD draw handler on `SpaceView3D`."""
    global _handle
    if bpy.app.background or _handle is not None:
        return
    _handle = bpy.types.SpaceView3D.draw_handler_add(draw_hud, (), 'WINDOW', 'POST_PIXEL')


def unregister() -> None:
    """Remove the 2D guided HUD draw handler from `SpaceView3D`."""
    global _handle
    if _handle is not None:
        try:
            bpy.types.SpaceView3D.draw_handler_remove(_handle, 'WINDOW')
        except Exception:
            pass
        _handle = None
