# Adapted from the user-owned Anime VFX add-on; source SHA256: 4cd3f666720991a9bd51c7a30586a938308f0acd8931d87e69a9a4e809dc2955
"""Virtual-group preset browser drawn over the bottom of a 3D View.

No scene properties, temporary materials, or preview images are created here.
Drawing and picking share layout geometry; library I/O runs outside draw().
"""
from collections import OrderedDict
from array import array
import math
import time
import uuid

import blf
import bpy
from bpy.app.handlers import persistent
from bpy.props import EnumProperty, StringProperty, IntProperty
import gpu
from gpu_extras.batch import batch_for_shader

from ..blender import preset_browser_index as indexing
from ..core.preset_groups import ALL, UNASSIGNED
def report_operator(operator, level, text):
    operator.report(level, text)

_views = {}
_handle = None
_generation = uuid.uuid4().hex
_enum_items = []
_enum_cache = {}
_enum_numbers = {}
_cursor_owners = {}


def view_key(context):
    if context.window is None or context.area is None:
        return None
    return (context.window.as_pointer(), context.area.as_pointer())


def is_open(context):
    return view_key(context) in _views


def captures_event(context, event, area=None):
    """Let scene picking tools yield to this overlay, regardless of modal order."""
    area = area or context.area
    if context.window is None or area is None:
        return False
    view = _views.get((context.window.as_pointer(), area.as_pointer()))
    if view is None:
        return False
    if view.popup_active or view.press or view.drag or view.box or view.resizing:
        return True
    region = next((r for r in area.regions if r.type == 'WINDOW'), None)
    if region is None:
        return False
    with context.temp_override(area=area, region=region):
        left, right = _bounds(context)
        layout = build_browser_layout(view, region.width, region.height, context.preferences.system.ui_scale, left, right)
    return any(contains(pane.layout['panel'],event.mouse_x-region.x,event.mouse_y-region.y) for pane in _panes(view))


class BrowserView:
    def __init__(self, context, mode='DESIGN'):
        self.window, self.screen, self.area, self.space = (
            context.window, context.screen, context.area, context.space_data)
        self.key = view_key(context)
        self.library = indexing.get_library(mode, context.scene)
        self.mode = mode
        self.group_id = ALL
        self.selected = ''
        self.selected_ids = set()
        self.anchor_id = ''
        self.query = ''
        self.height = 240.
        self.tree_open = True
        self.collapsed = set()
        self.scroll = 0.
        self.tree_scroll = 0.
        self.drag = None
        self.box = None
        self.press = None
        self.last_click = None
        self.last_load = None
        self.resizing = False
        self.hover = None
        self.layout = None
        self.textures = OrderedDict()
        self.pixels = OrderedDict()
        self.message = ''
        self.message_until = 0.
        self.original_shelf = bool(self.space.show_region_asset_shelf)
        self.operator = None
        self.seen = -1
        self.last_external_check = 0.
        self.group_stamp = None
        self.popup_active = False
        self.cursor_mode = None
        self.reveal_id = ''
        self.inside = None
        self.visits = [(ALL, None)]
        self.visit_index = 0

    def notice(self, message):
        self.message = str(message)
        self.message_until = time.monotonic() + 8
        self.area.tag_redraw()

    def rows(self):
        return self.library.store.items(self.library.items, self.group_id, self.query)

    def folders(self):
        if self.group_id == UNASSIGNED or self.library.store.data is None:
            return []
        parent = None if self.group_id == ALL else self.group_id
        query = self.query.strip().casefold()
        return sorted((g for g in self.library.store.data['groups'] if g['parent_id'] == parent
                       and (not query or query in g['name'].casefold())), key=lambda g:g['name'].casefold())

    def select_group(self, identifier):
        self.group_id = identifier
        self.query = ''
        self.scroll = 0.
        self.selected = ''
        self.selected_ids = set()
        self.anchor_id = ''
        self.last_click = None
        self.cancel_drag()

    def cancel_drag(self):
        host = _host(self)
        if host.box:
            pane = next((p for p in _panes(host) if p.key==host.box['source_key']),None)
            if pane:
                pane.selected_ids = host.box['previous']
        self.box = None
        self.press = None
        self.drag = None
        self.resizing = False
        _set_cursor(self)

    def edit(self, action, **kwargs):
        store = self.library.store
        try:
            identifier = store.change(action, **kwargs)
            self.library.error = ''
            if action == 'CREATE':
                parent = kwargs.get('parent_id')
                if self is _host(self) and (parent or ALL) != self.group_id:
                    self.inside = None
                self.select_group(parent or ALL)
                self.query = ''
                self.selected = identifier
                self.reveal_id = identifier
                self.collapsed.discard(parent)
            self.library.generation += 1
            redraw_all()
            return True
        except (ValueError, OSError, TypeError) as exc:
            self.notice(exc)
            redraw_all()
            return False

    def prepare_pixels(self):
        """Called by the input timer, never from a draw callback."""
        if self.layout is None:
            return
        for identifier, _rect, _position in self.layout['tiles']:
            item = self.library.items.get(identifier)
            if not item or not item.get('preview'):
                continue
            key = item['preview']
            if key in self.pixels:
                self.pixels.move_to_end(key)
                continue
            if key in self.textures:
                continue
            try:
                name = item['preview']
                if '/' in name or '\\' in name or not name.endswith('.rgba'):
                    raise ValueError('썸네일 캐시 경로가 올바르지 않습니다.')
                width, height = item['preview_size']
                if not (0 < width <= 1024 and 0 < height <= 1024):
                    continue
                pixels = self.library.preview_bytes(name)
                if len(pixels) != width * height * 4:
                    raise ValueError('썸네일 크기가 올바르지 않습니다.')
                self.pixels[key] = array('f', (value / 255. for value in pixels))
                while len(self.pixels) > 64 or sum(len(p) * 4 for p in self.pixels.values()) > 32 * 1024**2:
                    self.pixels.popitem(last=False)
            except (OSError, ValueError) as exc:
                self.notice(exc)


class BrowserPane(BrowserView):
    """Independent folder contents; resources and modal capture belong to the host."""
    _shared = {'press', 'drag', 'box', 'resizing', 'height', 'popup_active', 'cursor_mode', 'last_load'}

    def __init__(self, host, identifier):
        self.host = host
        self.key = (*host.key, 'inside')
        self.group_id = identifier
        self.selected = self.query = self.reveal_id = ''
        self.selected_ids = set()
        self.anchor_id = ''
        self.scroll = self.tree_scroll = 0.
        self.tree_open = False
        self.collapsed = set()
        self.last_click = self.hover = self.layout = None

    def __getattr__(self, name):
        return getattr(self.host, name)

    def __setattr__(self, name, value):
        if name in self._shared:
            setattr(self.host, name, value)
        else:
            object.__setattr__(self, name, value)

    def notice(self, message):
        self.host.notice(message)


def _host(view):
    return view.host if isinstance(view, BrowserPane) else view


def _panes(view):
    host = _host(view)
    return (host, host.inside) if host.inside else (host,)


def _visit_state(view):
    return view.group_id, view.inside.group_id if view.inside else None


def _record_visit(view):
    view = _host(view)
    current = _visit_state(view)
    if view.visits[view.visit_index] != current:
        del view.visits[view.visit_index + 1:]
        view.visits.append(current)
        del view.visits[:-50]
        view.visit_index = len(view.visits) - 1


def _open_folder(view, identifier):
    host = _host(view)
    _record_visit(host)
    if view is not host:
        host.select_group(view.group_id)
    host.inside = BrowserPane(host, identifier)
    host.cancel_drag()
    _record_visit(host)
    redraw_all()


def _navigate(view, identifier):
    host = _host(view)
    _record_visit(host)
    if view is host or identifier in {ALL,UNASSIGNED}:
        host.select_group(identifier)
        host.inside = None
    else:
        host.select_group(host.library.store.group(identifier)['parent_id'] or ALL)
        view.select_group(identifier)
    _record_visit(host)


def _visit(view, direction):
    host = _host(view)
    _record_visit(host)
    index = host.visit_index + direction
    while 0 <= index < len(host.visits):
        outside, inside = host.visits[index]
        valid = lambda g: g in {ALL, UNASSIGNED, None} or host.library.store.group(g) is not None
        if valid(outside) and valid(inside):
            # A folder may have been reparented since the visit was recorded.
            if inside:
                outside = host.library.store.group(inside)['parent_id'] or ALL
            host.select_group(outside)
            host.inside = BrowserPane(host, inside) if inside else None
            host.visit_index = index
            host.visits[index] = _visit_state(host)
            redraw_all()
            return
        index += direction


def build_browser_layout(view, width, height, scale=1., left=0., right=None):
    right = width if right is None else right
    if view.inside:
        middle = (left + right) * .5
        view.layout = build_layout(view, width, height, scale, left, middle - 3 * scale)
        view.inside.layout = build_layout(view.inside, width, height, scale, middle + 3 * scale, right)
    else:
        view.layout = build_layout(view, width, height, scale, left, right)
    for pane in _panes(view):
        pane.scroll,pane.tree_scroll = pane.layout['scroll'],pane.layout['tree_scroll']
    return dict(panel=(left, 0., right - left, view.layout['panel'][3]))


def _pane_at(view, x, y):
    return next((pane for pane in _panes(view) if pane.layout and contains(pane.layout['panel'], x, y)), None)


def redraw_all():
    for view in tuple(_views.values()):
        try:
            view.area.tag_redraw()
        except ReferenceError:
            pass


def contains(rect, x, y):
    return rect[0] <= x < rect[0] + rect[2] and rect[1] <= y < rect[1] + rect[3]


def _set_cursor(view, mode=None):
    """Own the cursor only over this panel; always release it on every exit."""
    view = _host(view)
    try:
        _set_live_cursor(view, mode)
    except (ReferenceError, RuntimeError):
        for key,owner in tuple(_cursor_owners.items()):
            if owner == view.key:
                _cursor_owners.pop(key,None)
        view.cursor_mode = None


def _set_live_cursor(view, mode):
    key = view.window.as_pointer()
    owner = _cursor_owners.get(key)
    if mode is None:
        if owner == view.key:
            view.window.cursor_modal_restore()
            view.window.cursor_set('DEFAULT')
            _cursor_owners.pop(key, None)
        view.cursor_mode = None
    elif owner != view.key or getattr(view, 'cursor_mode', None) != mode:
        view.window.cursor_set('DEFAULT')
        view.window.cursor_modal_set(mode)
        view.cursor_mode = mode
        _cursor_owners[key] = view.key


def _creation_parent(view):
    return view.group_id if view.group_id not in {ALL, UNASSIGNED} else ''


def build_layout(view, width, height, scale=1., left=0., right=None):
    """Pure geometry also consumed by the windowed regression fixture."""
    right = width if right is None else right
    width = max(0., right - left)
    h = max(0., min(view.height * scale, height * .5))
    bar = min(h, 30 * scale)
    footer = min(max(0., h - bar), 22 * scale)
    path_h = min(26 * scale, max(0., h - bar - footer))
    body_top, body_bottom = h - bar - path_h, footer
    body_h = max(0., body_top - body_bottom)
    buttons = []
    specifications = [('back', '‹', 22), ('forward', '›', 22), ('tree', '폴더', 36), ('new', '새 폴더', 58), ('search', '검색', 38),
                      ('undo', '취소', 36), ('redo', '다시', 36), ('refresh', '갱신', 36),
                      ('close', '닫기', 36)]
    if width < 390 * scale:
        specifications = [b for b in specifications if b[0] not in {'undo', 'redo', 'refresh'}]
    if isinstance(view, BrowserPane):
        specifications = [b for b in specifications if b[0] not in {'tree', 'back', 'forward'}]
    # Keep controls within their pane at high UI scale / narrow viewports.
    total = sum(b[2] + 3 for b in specifications) + 4
    factor = min(1., width / max(1., total * scale))
    x = left + 4 * scale
    for name, label, logical_width in specifications:
        w = logical_width * scale * factor
        buttons.append((name, label, (x, h - bar + 3 * scale, w, max(0., bar - 6 * scale))))
        x += w + 3 * scale * factor
    buttons.append(('up', '↑', (left + 4 * scale, body_top + 2 * scale, 28 * scale, max(0., path_h - 4 * scale))))
    tree_width = 180 * scale if view.tree_open and width >= 420 * scale else 0.
    tree_rect = (left, body_bottom, tree_width, body_h)
    grid = (left + tree_width, body_bottom, max(0., width - tree_width), body_h)
    tree = []
    row_h = 23 * scale
    entries = [(ALL, '전체', 0, False), (UNASSIGNED, '미분류', 0, False)]
    entries += [(g['id'], g['name'], depth, children)
                for g, depth, children in view.library.store.tree(view.collapsed)]
    max_tree = max(0., len(entries) * row_h - body_h)
    tree_scroll = min(max(0., view.tree_scroll), max_tree)
    if tree_width:
        for index, (identifier, label, depth, children) in enumerate(entries):
            y = body_top - (index + 1) * row_h + tree_scroll
            rect = (left, y, tree_width, row_h)
            if y + row_h > body_bottom and y < body_top:
                tree.append((identifier, label, depth, children, rect))
    gap = 10 * scale
    tile_w = min(96 * scale, max(1., grid[2] - gap * 2))
    # Keep captions visible when a small viewport/high UI scale cannot fit a
    # full 96px preview beneath the toolbar and the half-height limit.
    tile_h = max(24 * scale, min(tile_w + 24 * scale, max(0., body_h - gap * 2)))
    columns = max(1, int((grid[2] - gap) / (tile_w + gap)))
    rows, folders = view.rows(), view.folders()
    entries = [('folder',g['id'],i) for i,g in enumerate(folders)] + [('preset',v['identity'],i) for i,v in enumerate(rows)]
    total_rows = math.ceil(len(entries) / columns)
    max_scroll = max(0., gap + total_rows * (tile_h + gap) - body_h)
    scroll = min(max(0., view.scroll), max_scroll)
    tiles, folder_tiles, all_tiles = [], [], []
    if body_h and grid[2] >= 20 * scale:
        for position, (kind, identifier, item_position) in enumerate(entries):
            row, column = divmod(position, columns)
            x = grid[0] + gap + column * (tile_w + gap)
            y = body_top - gap - tile_h - row * (tile_h + gap) + scroll
            rect = (x, y, tile_w, tile_h)
            if kind == 'preset':
                all_tiles.append((identifier,rect,item_position))
            if y + tile_h > body_bottom and y < body_top:
                (folder_tiles if kind == 'folder' else tiles).append((identifier, rect, item_position))
    return dict(panel=(left, 0., width, h), header=(left, h - bar, width, bar),
                resize=(left, max(0., h - 4 * scale), width, 4 * scale),
                pathbar=(left + 36 * scale, body_top, max(0.,width - 40 * scale), path_h),
                footer=(left, 0., width, footer), buttons=buttons, tree=tree,
                tree_rect=tree_rect, grid=grid, tiles=tiles, all_tiles=all_tiles, columns=columns,
                folders=folder_tiles, folder_rows=folders, tile_height=tile_h, gap=gap,
                rows=rows, max_scroll=max_scroll, max_tree_scroll=max_tree,
                scroll=scroll, tree_scroll=tree_scroll, scale=scale)


def hit(layout, x, y):
    if contains(layout['resize'], x, y):
        return ('resize', '')
    for name, _label, rect in layout['buttons']:
        if contains(rect, x, y):
            return ('button', name)
    if contains(layout['tree_rect'], x, y):
        for identifier, _label, _depth, _children, rect in layout['tree']:
            if contains(rect, x, y):
                return ('group', identifier)
    if contains(layout['grid'], x, y):
        for identifier, rect, _position in layout['folders']:
            if contains(rect, x, y):
                return ('folder', identifier)
        for identifier, rect, _position in layout['tiles']:
            if contains(rect, x, y):
                return ('preset', identifier)
    return None


def insertion(layout, x, y):
    if not contains(layout['grid'], x, y):
        return None
    if any(contains(rect,x,y) for _id,rect,_pos in layout['folders']):
        return None
    tiles = layout['tiles']
    if not tiles:
        return None
    # Choose the nearest tile; the half of that tile determines before/after.
    identifier, rect, position = min(tiles, key=lambda tile:
        (max(tile[1][1] - y, 0., y - tile[1][1] - tile[1][3]) ** 2 * 4 +
         (tile[1][0] + tile[1][2] * .5 - x) ** 2))
    after = x >= rect[0] + rect[2] * .5
    if y < rect[1]:
        after = True
    index = position + int(after)
    before = layout['rows'][index]['identity'] if index < len(layout['rows']) else None
    line = (rect[0] + (rect[2] + 4 * layout['scale'] if after else -4 * layout['scale']),
            rect[1], 2 * layout['scale'], rect[3])
    return before, line


def _bounds(context):
    region = context.region
    left, right = 0., float(region.width)
    for other in context.area.regions:
        if other.width <= 1:
            continue
        if other.type == 'TOOLS' and other.x <= region.x + region.width / 2:
            left = max(left, other.x - region.x + other.width)
        if other.type == 'UI' and other.x > region.x + region.width / 2:
            right = min(right, other.x - region.x)
    return left, max(left, right)


def _theme():
    widget = bpy.context.preferences.themes[0].user_interface.wcol_tool
    def rgba(value):
        return (*tuple(value)[:3], 1.)
    return dict(back=rgba(widget.inner), text=rgba(widget.text),
                selected=rgba(widget.inner_sel), selected_text=rgba(widget.text_sel),
                line=rgba(widget.outline))


def _rect(shader, rect, color):
    x, y, w, h = rect
    if w <= 0 or h <= 0:
        return
    shader.bind()
    shader.uniform_float('color', color)
    batch_for_shader(shader, 'TRIS', {'pos': [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]},
                     indices=[(0, 1, 2), (0, 2, 3)]).draw(shader)


def _text(value, x, y, size, color, width):
    if width <= 0:
        return
    value = str(value)
    blf.size(0, size)
    if blf.dimensions(0, value)[0] > width:
        while value and blf.dimensions(0, value + '…')[0] > width:
            value = value[:-1]
        value += '…' if value else ''
    blf.position(0, x, y, 0)
    blf.color(0, *color)
    blf.draw(0, value)


def _clip(rect, region):
    x, y, w, h = rect
    # POST_PIXEL's GPU viewport already has the region origin applied.
    gpu.state.scissor_set(int(x), int(y), max(0, int(w)), max(0, int(h)))


def _draw_texture(view, item, rect):
    key = item.get('preview')
    if not key:
        return
    if key not in view.textures and key in view.pixels:
        width, height = item['preview_size']
        buffer = gpu.types.Buffer('FLOAT', len(view.pixels[key]), view.pixels[key])
        view.textures[key] = gpu.types.GPUTexture((width, height), format='RGBA8', data=buffer)
        view.pixels.pop(key)
        while len(view.textures) > 64:
            view.textures.popitem(last=False)
    texture = view.textures.get(key)
    if texture is None:
        return
    view.textures.move_to_end(key)
    x, y, w, h = rect
    shader = gpu.shader.from_builtin('IMAGE')
    batch = batch_for_shader(shader, 'TRI_FAN',
        {'pos': [(x, y), (x + w, y), (x + w, y + h), (x, y + h)],
         'texCoord': [(0, 0), (1, 0), (1, 1), (0, 1)]})
    shader.bind()
    shader.uniform_sampler('image', texture)
    batch.draw(shader)


def _group_path(view):
    if view.group_id in {ALL, UNASSIGNED}:
        return '전체' if view.group_id == ALL else '미분류'
    names, identifier = [], view.group_id
    while identifier:
        group = view.library.store.group(identifier) if view.library.store.data else None
        if group is None:
            break
        names.append(group['name'])
        identifier = group['parent_id']
    return '전체 / ' + ' / '.join(reversed(names))


def _draw():
    context = bpy.context
    view = _views.get(view_key(context))
    if view is None or context.region.type != 'WINDOW':
        return
    scale = context.preferences.system.ui_scale
    left, right = _bounds(context)
    build_browser_layout(view, context.region.width, context.region.height, scale, left, right)
    for pane in _panes(view):
        _draw_pane(pane, context)
    _draw_interaction(view,context)


def _draw_pane(view, context):
    layout = view.layout
    scale = layout['scale']
    left, _bottom, width, _height = layout['panel']
    right = left + width
    palette = _theme()
    shader = gpu.shader.from_builtin('UNIFORM_COLOR')
    old_scissor = gpu.state.scissor_get()
    old_blend = gpu.state.blend_get()
    gpu.state.blend_set('ALPHA')
    gpu.state.scissor_test_set(True)
    try:
        _clip(layout['panel'], context.region)
        _rect(shader, layout['panel'], palette['back'])
        _rect(shader, layout['resize'], palette['line'])
        for name, label, rect in layout['buttons']:
            _rect(shader, rect, palette['selected'] if view.hover == ('button', name) else palette['line'])
            _text(label, rect[0] + 4 * scale, rect[1] + 5 * scale, 11 * scale,
                  palette['text'], rect[2] - 8 * scale)
        path = layout['pathbar']
        label = ('안쪽 · ' if isinstance(view, BrowserPane) else '바깥 · ' if view.inside else '') + _group_path(view)
        _text(label, path[0], path[1] + 6 * scale, 11 * scale, palette['text'], path[2])
        _clip(layout['tree_rect'], context.region)
        for identifier, label, depth, children, rect in layout['tree']:
            target = view.drag and view.hover == ('group', identifier)
            if identifier == view.group_id or target:
                _rect(shader, rect, palette['selected'])
            indent = min(depth * 12 * scale, rect[2] * .55)
            prefix = ('▸ ' if identifier in view.collapsed else '▾ ') if children else '  '
            _text(prefix + label, rect[0] + 5 * scale + indent, rect[1] + 6 * scale,
                  11 * scale, palette['text'], rect[2] - indent - 10 * scale)
        _clip(layout['grid'], context.region)
        for identifier, rect, _position in layout['folders']:
            group = view.library.store.group(identifier)
            x,y,w,h = rect
            highlight = view.selected == identifier or view.hover == ('folder',identifier)
            _rect(shader, (x - 2 * scale,y - 2 * scale,w + 4 * scale,h + 4 * scale),
                  palette['selected'] if highlight else palette['line'])
            size = min(w,max(0.,h - 24 * scale))
            if size:
                fx,fy = x + w * .15, y + 24 * scale + size * .16
                _rect(shader,(fx,fy,w * .7,size * .58),(.78,.58,.17,1.))
                _rect(shader,(fx,fy + size * .58,w * .3,size * .13),(.88,.69,.29,1.))
            _text(group['name'],x + 3 * scale,y + 6 * scale,11 * scale,palette['text'],w - 6 * scale)
        for identifier, rect, _position in layout['tiles']:
            item = view.library.items[identifier]
            x, y, w, h = rect
            _rect(shader, (x - 2 * scale, y - 2 * scale, w + 4 * scale, h + 4 * scale),
                  palette['selected'] if identifier in view.selected_ids else palette['line'])
            if identifier in view.selected_ids:
                _outline(shader,(x-2*scale,y-2*scale,w+4*scale,h+4*scale),(.25,.65,1.,1.),2*scale)
            image_size = min(w, max(0., h - 24 * scale))
            if image_size:
                _draw_texture(view, item, (x + (w - image_size) * .5, y + 24 * scale, image_size, image_size))
            _text(item['name'], x + 3 * scale, y + 6 * scale, 11 * scale,
                  palette['text'], w - 6 * scale)
        if not layout['rows'] and not layout['folder_rows']:
            label = '목록 읽는 중…' if view.library.process else '이 그룹에 프리셋이 없습니다.'
            _text(label, layout['grid'][0] + 12 * scale, layout['grid'][1] + 18 * scale,
                  12 * scale, palette['text'], layout['grid'][2] - 24 * scale)
        _clip(layout['panel'], context.region)
        caption = '폴더 %d개 · 프리셋 %d개' % (len(layout['folder_rows']),len(layout['rows']))
        if view.selected_ids:
            caption += ' · 선택 %d개' % len(view.selected_ids)
        if view.query:
            caption += ' · 검색: ' + view.query + ' (정렬하려면 검색 해제)'
        if view.library.process:
            caption += ' · 목록 읽는 중…'
        if view.library.error:
            caption = view.library.error
        elif view.message and time.monotonic() < view.message_until:
            caption = view.message
        elif view.library.warnings:
            caption += ' · 읽기 주의: ' + view.library.warnings[0]
        if view.drag:
            caption = _drop_caption(view)
        _text(caption, left + 6 * scale, 6 * scale, 11 * scale, palette['text'], right - left - 12 * scale)
    finally:
        gpu.state.scissor_set(*old_scissor)
        gpu.state.scissor_test_set(False)
        gpu.state.blend_set(old_blend)


def _outline(shader,rect,color,thickness):
    x,y,w,h = rect
    for edge in [(x,y,w,thickness),(x,y+h-thickness,w,thickness),
                 (x,y,thickness,h),(x+w-thickness,y,thickness,h)]:
        _rect(shader,edge,color)


def _ghost_cards(host,width,height):
    drag = host.drag
    scale = host.layout['scale']
    size = min(76*scale,max(24.,min(width,height)*.3))
    x,y = drag['mouse']
    x = max(0.,min(width-size-20*scale,x+16*scale))
    y = max(28*scale,min(height-size-36*scale,y+16*scale))
    ids = drag.get('ids') or [drag['id']]
    ids = [drag['id']] + [i for i in ids if i!=drag['id']]
    return [(i,(x+offset*5*scale,y+offset*5*scale,size,size)) for offset,i in reversed(list(enumerate(ids[:3])))]


def _draw_interaction(host,context):
    if not host.drag and not host.box:
        return
    scale = host.layout['scale']
    shader = gpu.shader.from_builtin('UNIFORM_COLOR')
    old_scissor,old_blend = gpu.state.scissor_get(),gpu.state.blend_get()
    gpu.state.blend_set('ALPHA');gpu.state.scissor_test_set(True)
    try:
        if host.box:
            pane = next((p for p in _panes(host) if p.key==host.box['source_key']),None)
            if pane:
                _clip(pane.layout['grid'],context.region)
                rect = _box_rect(pane)
                _rect(shader,rect,(.18,.48,.9,.22))
                _outline(shader,rect,(.3,.7,1.,1.),scale)
        if host.drag:
            _clip((0,0,context.region.width,context.region.height),context.region)
            target = _drop_target(host,*host.drag['mouse'])
            color = (.3,.8,1.,1.) if target else (.9,.3,.25,1.)
            if target:
                _clip(target['view'].layout['panel'],context.region)
                if target['action']=='REORDER':
                    _rect(shader,target['rect'],color)
                else:
                    _outline(shader,target['rect'],color,3*scale)
            _clip((0,0,context.region.width,context.region.height),context.region)
            cards = _ghost_cards(host,context.region.width,context.region.height)
            for identifier,rect in cards:
                _rect(shader,(rect[0]-3*scale,rect[1]-3*scale,rect[2]+6*scale,rect[3]+6*scale),(.08,.08,.08,.94))
                _rect(shader,rect,(.25,.25,.25,1.))
                if host.drag['kind']=='preset':
                    item = host.library.items.get(identifier)
                    if item:
                        _draw_texture(host,item,rect)
                else:
                    _rect(shader,(rect[0]+rect[2]*.1,rect[1]+rect[3]*.15,rect[2]*.8,rect[3]*.65),(.83,.62,.2,1.))
                _outline(shader,rect,color,2*scale)
            rect = cards[-1][1]
            count = len(host.drag.get('ids') or [host.drag['id']])
            label = ('%d개 · ' % count) + (dict(ADD='추가',TAKE_OUT='꺼내기',REORDER='순서',REPARENT='이동')[target['action']] if target else '취소 위치')
            badge = (rect[0]-3*scale,rect[1]-25*scale,max(rect[2]+6*scale,110*scale),22*scale)
            _rect(shader,badge,(.07,.07,.07,.98))
            _text(label,badge[0]+4*scale,badge[1]+6*scale,11*scale,color,badge[2]-8*scale)
    finally:
        gpu.state.scissor_set(*old_scissor)
        gpu.state.scissor_test_set(False)
        gpu.state.blend_set(old_blend)


def _close(view, restore=True):
    _views.pop(view.key, None)
    view.cancel_drag()
    if view.operator:
        view.operator.stop_timer()
        view.operator = None
    view.textures.clear()
    view.pixels.clear()
    try:
        if (restore and view.original_shelf and view.window.screen == view.screen
                and view.area.type == 'VIEW_3D' and view.area.spaces.active == view.space
                and not view.space.show_region_asset_shelf):
            with bpy.context.temp_override(window=view.window, area=view.area):
                bpy.ops.screen.region_toggle(region_type='ASSET_SHELF')
        view.area.tag_redraw()
    except (ReferenceError, RuntimeError):
        pass
    if not _views:
        indexing.shutdown()


def _current(context, key=''):
    return next((p for v in _views.values() for p in _panes(v) if str(p.key) == key), None) if key else _views.get(view_key(context))


def _popup(view, operator, **props):
    region = next((r for r in view.area.regions if r.type == 'WINDOW'), None)
    with bpy.context.temp_override(window=view.window, area=view.area, region=region):
        return getattr(bpy.ops.building_creator, operator)('INVOKE_DEFAULT', browser_key=str(view.key), **props)


def _popup_done(operator, context):
    view = _current(context, operator.browser_key)
    if view:
        view.popup_active = False
        view.cancel_drag()
        view.area.tag_redraw()
    return view


def _asset_operator(view, operator, identifier):
    item = view.library.items.get(identifier)
    if item is None:
        view.notice('프리셋이 변경되었습니다. 목록을 갱신하세요.')
        return
    with bpy.context.temp_override(window=view.window, area=view.area):
        try:
            indexing.activate(view.library, item, bpy.context)
        except (ValueError, RuntimeError) as exc:
            view.notice(exc)



def _load_once(view, identifier):
    now = time.monotonic()
    interval = getattr(bpy.context.preferences.inputs, 'mouse_double_click_time', 350) / 1000.
    if view.last_load and view.last_load[0] == identifier and now - view.last_load[1] < interval:
        return
    view.last_load = (identifier, now)
    view.last_click = None
    _asset_operator(view, 'load_preset_asset', identifier)


def _history(view, redo=False):
    try:
        if view.library.store.history(redo):
            view.library.generation += 1
            redraw_all()
    except (ValueError, OSError) as exc:
        view.notice(exc)


def _button(view, name):
    if name == 'close':
        host = _host(view)
        if view is host:
            _close(host)
        else:
            host.cancel_drag()
            host.inside = None
            _record_visit(host)
    elif name in {'back', 'forward'}:
        _visit(view, -1 if name == 'back' else 1)
    elif name == 'tree':
        if view.layout['panel'][2] < 420 * view.layout['scale']:
            _popup(view, 'preset_browser_pick_group')
        else:
            view.tree_open = not view.tree_open
    elif name == 'new':
        _popup(view, 'preset_browser_folder', action='CREATE',group_id=_creation_parent(view) or ALL)
    elif name == 'up':
        group = view.library.store.group(view.group_id) if view.library.store.data else None
        parent = (group['parent_id'] or ALL) if group else ALL
        host = _host(view)
        if view is not host:
            if parent == ALL:
                _navigate(host, ALL)
            else:
                outer = view.library.store.group(parent)['parent_id'] or ALL
                host.select_group(outer)
                host.inside = BrowserPane(host, parent)
                _record_visit(host)
        else:
            _navigate(view, parent)
    elif name == 'search':
        _popup(view, 'preset_browser_search')
    elif name in {'undo', 'redo'}:
        _history(view, name == 'redo')
    elif name == 'refresh':
        view.library.refresh()
    redraw_all()


def _context_menu(view, target):
    kind, identifier = target or ('background', '')
    view.cancel_drag()

    def draw(menu, context):
        layout = menu.layout
        layout.operator_context = 'INVOKE_DEFAULT'
        if kind == 'background' or kind == 'group' and identifier in {ALL, UNASSIGNED}:
            op = layout.operator('building_creator.preset_browser_folder', text='새 폴더 만들기', icon='NEWFOLDER')
            op.browser_key, op.action, op.group_id = str(view.key), 'CREATE', _creation_parent(view) or ALL
        elif kind in {'group','folder'}:
            for action, text in [('CREATE', '하위 폴더 만들기'), ('RENAME', '이름 변경'),
                                 ('ROOT', '최상위로 이동'), ('DELETE', '폴더와 하위 폴더 삭제…')]:
                op = layout.operator('building_creator.preset_browser_folder', text=text)
                op.browser_key, op.action, op.group_id = str(view.key), action, identifier
        elif kind == 'preset':
            item = view.library.items.get(identifier)
            if item is None:
                return
            if view.mode=='LAYOUT':
                op=layout.operator('building_creator.preset_browser_layout_list',text='선택한 프리셋 목록을 자동배치에 추가')
                op.browser_key=str(view.key);op.identity=identifier
            op = layout.operator('building_creator.preset_browser_apply', text='자동배치 목록에 이 프리셋 추가' if view.mode=='LAYOUT' else '설계 전환…' if view.mode=='DESIGN' else
                                 '시작 장면의 선택한 건물로 사용' if view.mode=='STARTER' else '조명 프리셋 입력 읽기' if view.mode=='LIGHT' else '선택 환경 추가 미리보기' if view.mode=='ENVIRONMENT' else '선택 마을 추가 미리보기' if view.mode=='VILLAGE' else '이 건물 배치')
            op.browser_key, op.identity = str(view.key), identifier
            op = layout.operator('building_creator.preset_browser_pick_group', text='그룹에 추가…')
            op.browser_key, op.preset_id = str(view.key), identifier
            if view.group_id not in {ALL, UNASSIGNED}:
                op = layout.operator('building_creator.preset_browser_remove_member', text='이 그룹에서 제외')
                op.browser_key, op.group_id, op.preset_id = str(view.key), view.group_id, identifier


    bpy.context.window_manager.popup_menu(draw, title='프리셋' if kind == 'preset' else '프리셋 그룹')


def _begin_drag(view, x, y):
    """Also check release: native mouse moves can be coalesced by Blender."""
    if view.drag or view.box or not view.press:
        return
    px, py = view.press['mouse']
    if math.hypot(x-px,y-py) < 6*view.layout['scale']:
        return
    if not view.press['target']:
        if view.press.get('in_grid'):
            view.box = dict(source_key=view.key,origin=(px,py-view.scroll),mouse=(x,y),
                            previous=set(view.press['selection_before']),additive=view.press['additive'])
            view.last_click = None
            _update_box(view,x,y)
        return
    kind, identifier = view.press['target']
    if (kind in {'preset', 'group','folder'} and identifier not in {ALL, UNASSIGNED}
            and math.hypot(x - px, y - py) >= 6 * view.layout['scale']):
        view.last_click = None
        view.drag = dict(kind='group' if kind == 'folder' else kind, id=identifier, mouse=(x, y),
                         ids=[r['identity'] for r in view.rows() if r['identity'] in view.selected_ids]
                             if kind=='preset' else [],
                         source_key=view.press.get('source_key',view.key),
                         source_group=view.press.get('source_group',view.group_id))


def _select_press(view, identifier, event):
    if event.shift and view.anchor_id:
        ids = [r['identity'] for r in view.rows()]
        if view.anchor_id in ids and identifier in ids:
            a,b = sorted((ids.index(view.anchor_id),ids.index(identifier)))
            view.selected_ids = (view.selected_ids if event.ctrl else set()) | set(ids[a:b+1])
        else:
            view.selected_ids = {identifier}
            view.anchor_id = identifier
    elif event.ctrl or identifier not in view.selected_ids:
        view.selected_ids = (view.selected_ids if event.ctrl else set()) | {identifier}
        view.anchor_id = identifier
    view.selected = identifier


def _box_rect(view):
    box = view.box
    gx,gy,gw,gh = view.layout['grid']
    x0,y0 = box['origin'];y0 += view.scroll
    x1,y1 = box['mouse']
    x1 = min(gx+gw,max(gx,x1));y1 = min(gy+gh,max(gy,y1))
    return min(x0,x1),min(y0,y1),abs(x1-x0),abs(y1-y0)


def _overlaps(a,b):
    return a[0]<b[0]+b[2] and b[0]<a[0]+a[2] and a[1]<b[1]+b[3] and b[1]<a[1]+a[3]


def _update_box(view,x,y):
    view.box['mouse'] = (x,y)
    rect = _box_rect(view)
    delta = view.scroll-view.layout['scroll']
    selected = {i for i,r,_p in view.layout['all_tiles'] if _overlaps(rect,(r[0],r[1]+delta,r[2],r[3]))}
    view.selected_ids = selected | (view.box['previous'] if view.box['additive'] else set())
    view.selected = next(iter(view.selected_ids),'')


def _drop_target(host,x,y):
    drag = host.drag
    view = _pane_at(host,x,y)
    if not drag or view is None:
        return None
    target = hit(view.layout,x,y)
    destination = None if view.group_id==ALL else view.group_id
    action, rect, before = None, None, None
    if target and target[0] in {'folder','group'} and target[1] not in {ALL,UNASSIGNED}:
        destination = target[1]
        entries = view.layout['folders'] if target[0]=='folder' else [(e[0],e[4],0) for e in view.layout['tree']]
        rect = next(r for i,r,_p in entries if i==destination)
        action = 'ADD' if drag['kind']=='preset' else 'REPARENT'
    elif contains(view.layout['grid'],x,y):
        rect = view.layout['grid']
        if drag['source_key'] != view.key and view.group_id!=UNASSIGNED:
            outward = view is host and host.inside and drag['source_key']==host.inside.key
            action = 'REPARENT' if drag['kind']=='group' else 'TAKE_OUT' if outward else 'ADD' if destination else None
        elif drag['kind']=='preset' and view.group_id not in {ALL,UNASSIGNED} and not view.query.strip():
            place = insertion(view.layout,x,y)
            if place:
                action, before, rect = 'REORDER', place[0], place[1]
    if not action:
        return None
    if drag['kind']=='group':
        group = view.library.store.group(drag['id'])
        parent = destination
        while parent:
            if parent==drag['id']:
                return None
            ancestor = view.library.store.group(parent)
            if ancestor is None:
                return None
            parent = ancestor['parent_id']
        if group is None or any(g['id']!=group['id'] and g['parent_id']==destination
                and g['name'].casefold()==group['name'].casefold() for g in view.library.store.data['groups']):
            return None
    else:
        ids = drag.get('ids') or [drag['id']]
        if any(i not in view.library.items for i in ids):
            return None
        if action in {'TAKE_OUT','REORDER'}:
            source = view.library.store.group(drag['source_group'])
            if source is None or any(i not in source['preset_ids'] for i in ids):
                return None
        if action=='REORDER' and before in ids:
            return None
    return dict(view=view,action=action,destination=destination,rect=rect,before=before)


def _drop_caption(view):
    host = _host(view)
    drag = host.drag
    destination = _drop_target(host,*drag['mouse'])
    if not destination:
        return '여기에는 놓을 수 없습니다 · Esc 취소'
    count = len(drag.get('ids') or [drag['id']])
    action = destination['action']
    if action=='ADD':
        return '%d개 그룹에 추가 · 기존 소속 유지' % count
    if action=='TAKE_OUT':
        return '%d개 꺼내기 · 다른 소속·원본 유지' % count
    if action=='REORDER':
        return '%d개 순서 변경 · Esc 취소' % count
    return '폴더 이동 · Esc 취소'


def _drop(view,x,y):
    host = _host(view)
    drag = host.drag
    target = _drop_target(host,x,y)
    if target is None:
        return False
    destination, action = target['destination'], target['action']
    pane = target['view']
    if action=='REPARENT':
        success = pane.edit(action,group_id=drag['id'],parent_id=destination)
        if success:
            pane.notice('폴더를 이동했습니다.')
        return success
    ids = drag.get('ids') or [drag['id']]
    args = dict(preset_ids=ids,group_id=destination)
    if action=='TAKE_OUT':
        args.update(group_id=drag['source_group'],destination_id=destination)
    elif action=='REORDER':
        args['before_id'] = target['before']
    if not pane.edit(action,**args):
        return False
    pane.selected_ids = set(ids)
    pane.selected = drag['id']
    messages = {'ADD':'%d개 추가 · 기존 소속 유지',
                'TAKE_OUT':'%d개 꺼냄 · 다른 소속·원본 유지',
                'REORDER':'%d개 순서 변경'}
    pane.notice(messages[action] % len(ids))
    return True


def _tick(host, scale):
    dirty = host.library.poll()
    now = time.monotonic()
    if host.message and now >= host.message_until:
        host.message = ''
        dirty = True
    if now - host.last_external_check >= 1.:
        host.last_external_check = now
        path = host.library.store.path
        stat = path.stat() if path.exists() else None
        stamp = (stat.st_mtime_ns, stat.st_size) if stat else None
        if host.group_stamp is not None and stamp != host.group_stamp:
            try:
                if host.library.store.read() != host.library.store.data:
                    host.library.store.reload()
                    host.cancel_drag()
                    dirty = True
            except (ValueError,OSError) as exc:
                host.notice(exc)
        host.group_stamp = stamp
    for pane in _panes(host):
        if pane.group_id not in {ALL,UNASSIGNED} and (
                not host.library.store.data or host.library.store.group(pane.group_id) is None):
            if pane is host:
                host.select_group(ALL)
            else:
                host.inside = None
            host.cancel_drag()
            dirty = True
    if host.inside:
        parent = host.library.store.group(host.inside.group_id)['parent_id'] or ALL
        if host.group_id != parent:
            host.select_group(parent)
            dirty = True
    before = len(host.pixels)
    for pane in _panes(host):
        layout = pane.layout
        if layout is None:
            dirty = True
            continue
        pane.prepare_pixels()
        pane.selected_ids.intersection_update(r['identity'] for r in pane.rows())
        if pane.reveal_id:
            index = next((i for i,g in enumerate(layout['folder_rows']) if g['id']==pane.reveal_id),None)
            if index is not None:
                bottom = (index//layout['columns']+1)*(layout['tile_height']+layout['gap'])
                pane.scroll = min(layout['max_scroll'],max(0.,bottom-layout['grid'][3]))
            pane.reveal_id = ''
            dirty = True
        if host.drag or host.box and host.box['source_key']==pane.key:
            mx,my = (host.drag or host.box)['mouse']
            for key,rect,maximum in [('scroll',layout['grid'],layout['max_scroll']),
                                     ('tree_scroll',layout['tree_rect'],layout['max_tree_scroll'])]:
                if contains(rect,mx,my) or host.box and rect[0]<=mx<rect[0]+rect[2]:
                    delta = -22*scale if my>rect[1]+rect[3]-20*scale else 22*scale if my<rect[1]+20*scale else 0.
                    setattr(pane,key,min(maximum,max(0.,getattr(pane,key)+delta)))
                    dirty |= bool(delta)
            if host.box:
                # Geometry is updated on the next event/draw after scrolling.
                _update_box(pane,mx,my)
    _record_visit(host)
    if dirty or before != len(host.pixels) or host.seen != host.library.generation:
        host.seen = host.library.generation
        host.area.tag_redraw()


class BCB_OT_TogglePresetBrowser(bpy.types.Operator):
    bl_idname = 'building_creator.preset_browser'
    bl_label = '이미지로 건물 선택 / Browse building designs'
    bl_description = '하단에서 프리셋을 그룹에 추가하고 그룹별 순서를 정리합니다'

    mode: EnumProperty(items=[('DESIGN','건물 프리셋',''),('CITY','도시 배치 목록',''),('STARTER','시작 장면 건물 선택',''),('LAYOUT','필지 자동배치 프리셋 목록','Ctrl/Shift 다중 선택 후 우클릭으로 목록 추가'),('LIGHT','조명 프리셋','HDRI/독립 태양 값을 읽고 실제 미리보기 후 확정'),('VILLAGE','마을 프리셋','선택한 원본과 3D 커서 위치로 추가 미리보기; 기존 World 유지'),('ENVIRONMENT','환경 프리셋','거주지·계곡·바다·산·시골·상업지·공단·녹지 환경과 건물 없는 저장 묶음; 기존 World 유지')], default='DESIGN')
    starter_slot: IntProperty(default=0,min=0,max=2)

    def invoke(self, context, event):
        return self.execute(context)

    @classmethod
    def poll(cls, context):
        return context.area is not None and context.area.type == 'VIEW_3D'

    def execute(self, context):
        previous_slot=context.scene.bc_environment.starter_slot
        if self.mode=='STARTER':context.scene.bc_environment.starter_slot=self.starter_slot
        view = _views.get(view_key(context))
        if view:
            same = view.mode == self.mode and (self.mode!='STARTER' or previous_slot==self.starter_slot)
            _close(view)
            if same: return {'FINISHED'}
        try:
            view = BrowserView(context, self.mode)
            _views[view.key] = view
            if view.original_shelf:
                bpy.ops.screen.region_toggle(region_type='ASSET_SHELF')
            region = next(r for r in context.area.regions if r.type == 'WINDOW')
            with context.temp_override(region=region):
                bpy.ops.building_creator.preset_browser_input('INVOKE_DEFAULT')
        except Exception as exc:
            if view is not None:
                _close(view)
            report_operator(self, {'ERROR'}, str(exc))
            return {'CANCELLED'}
        context.area.tag_redraw()
        return {'FINISHED'}


class BCB_OT_PresetBrowserInput(bpy.types.Operator):
    bl_idname = 'building_creator.preset_browser_input'
    bl_label = '프리셋 브라우저 입력'
    bl_options = {'INTERNAL'}

    def invoke(self, context, event):
        view = _views.get(view_key(context))
        if view is None or view.operator:
            return {'CANCELLED'}
        self.key, self.generation = view.key, _generation
        self.wm = context.window_manager
        self.timer = self.wm.event_timer_add(.1, window=context.window)
        view.operator = self
        self.wm.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def stop_timer(self):
        if getattr(self, 'timer', None) is not None:
            self.wm.event_timer_remove(self.timer)
            self.timer = None

    def cancel(self, context):
        view = _views.get(self.key)
        if view:
            _close(view)
        self.stop_timer()

    def modal(self, context, event):
        host = _views.get(self.key)
        if host is None or self.generation != _generation:
            self.stop_timer()
            return {'CANCELLED'}
        try:
            if (host.window.screen != host.screen or host.area.type != 'VIEW_3D'
                    or host.area.spaces.active != host.space):
                _close(host, restore=False)
                return {'CANCELLED'}
            region = next((r for r in host.area.regions if r.type == 'WINDOW'), None)
            if region is None:
                _close(host, restore=False)
                return {'CANCELLED'}
            scale = context.preferences.system.ui_scale
            with context.temp_override(window=host.window, area=host.area, region=region):
                left, right = _bounds(context)
                composite = build_browser_layout(host, region.width, region.height, scale, left, right)
            x, y = event.mouse_x - region.x, event.mouse_y - region.y
            inside = contains(composite['panel'], x, y)
            if event.type == 'WINDOW_DEACTIVATE':
                host.cancel_drag()
                return {'PASS_THROUGH'}
            if event.type == 'TIMER':
                _tick(host, scale)
                return {'PASS_THROUGH'}
            if host.popup_active:
                _set_cursor(host)
                return {'PASS_THROUGH'}
            if not inside and not host.press and not host.drag and not host.resizing:
                _set_cursor(host)
                for pane in _panes(host):
                    if pane.hover is not None:
                        pane.hover = None
                        host.area.tag_redraw()
                return {'PASS_THROUGH'}
            pointer = _pane_at(host, x, y)
            source = _current(context, str(host.press['source_key'])) if host.press else None
            view = pointer or source or host
            layout = view.layout
            target = hit(layout, x, y) if pointer else None
            if event.type in {'MOUSEMOVE','INBETWEEN_MOUSEMOVE','LEFTMOUSE','RIGHTMOUSE'}:
                _set_cursor(host,'MOVE_Y' if host.resizing or target and target[0]=='resize' else 'DEFAULT')
            for pane in _panes(host):
                hover = target if pane is pointer else None
                if pane.hover != hover:
                    pane.hover = hover
                    host.area.tag_redraw()
            if event.type in {'BUTTON4MOUSE','BUTTON5MOUSE'}:
                if event.value == 'PRESS':
                    host.cancel_drag()
                    _visit(host, -1 if event.type=='BUTTON4MOUSE' else 1)
                return {'RUNNING_MODAL'}
            if event.type == 'ESC' and event.value == 'PRESS':
                host.cancel_drag()
                host.area.tag_redraw()
                return {'RUNNING_MODAL'}
            if event.type == 'Z' and event.ctrl and event.value == 'PRESS':
                host.cancel_drag()
                _history(host, event.shift)
                return {'RUNNING_MODAL'}
            if event.type == 'A' and event.ctrl and event.value == 'PRESS' and not host.drag and not host.box:
                view.selected_ids = {r['identity'] for r in view.rows()}
                view.selected = next(iter(view.selected_ids),'')
                view.last_click = None
                host.area.tag_redraw()
                return {'RUNNING_MODAL'}
            if event.type in {'WHEELUPMOUSE','WHEELDOWNMOUSE'}:
                key = 'tree_scroll' if contains(layout['tree_rect'],x,y) else 'scroll'
                maximum = layout['max_tree_scroll'] if key=='tree_scroll' else layout['max_scroll']
                delta = (-1 if event.type=='WHEELUPMOUSE' else 1) * 46 * scale
                setattr(view,key,min(maximum,max(0.,getattr(view,key)+delta)))
                if host.box and source:
                    _update_box(source,x,y)
                host.area.tag_redraw()
                return {'RUNNING_MODAL'}
            if event.type == 'RIGHTMOUSE' and event.value == 'PRESS':
                host.cancel_drag()
                _context_menu(view,target)
                return {'RUNNING_MODAL'}
            if event.type == 'LEFTMOUSE':
                if event.value == 'DOUBLE_CLICK' and not(event.ctrl or event.shift) and target and target[0] in {'preset','folder'}:
                    host.cancel_drag()
                    if target[0]=='preset':
                        _load_once(view,target[1])
                    else:
                        _open_folder(view,target[1])
                elif event.value == 'PRESS' or event.value=='DOUBLE_CLICK' and (event.ctrl or event.shift):
                    host.press = dict(target=target,mouse=(x,y),source_key=view.key,source_group=view.group_id,
                                      in_grid=contains(layout['grid'],x,y),selection_before=set(view.selected_ids),
                                      additive=event.ctrl or event.shift,ctrl=event.ctrl,shift=event.shift)
                    if target and target[0]=='resize':
                        host.resizing = True
                    elif target and target[0]=='preset':
                        _select_press(view,target[1],event)
                    elif target and target[0]=='folder':
                        view.selected_ids = set()
                        view.selected = target[1]
                    elif target is None and host.press['in_grid'] and not host.press['additive']:
                        view.selected_ids = set()
                        view.selected = ''
                        view.last_click = None
                elif event.value == 'CLICK_DRAG':
                    _begin_drag(source or view,x,y)
                elif event.value == 'RELEASE':
                    _begin_drag(source or view,x,y)
                    if host.box:
                        if source:
                            _update_box(source,x,y)
                        host.box = None
                    elif host.drag:
                        if pointer:
                            _drop(pointer,x,y)
                    elif (host.press and pointer and pointer.key==host.press['source_key']
                          and target==host.press['target'] and target):
                        kind, identifier = target
                        if kind=='button':
                            view.last_click = None
                            _button(view,identifier)
                        elif kind=='group':
                            view.last_click = None
                            entry = next(e for e in layout['tree'] if e[0]==identifier)
                            arrow_x = entry[4][0]+5*scale+min(entry[2]*12*scale,entry[4][2]*.55)
                            if entry[3] and x < arrow_x+16*scale:
                                if identifier in view.collapsed:
                                    view.collapsed.remove(identifier)
                                else:
                                    view.collapsed.add(identifier)
                            else:
                                _navigate(view,identifier)
                        elif kind in {'preset','folder'}:
                            if kind=='preset':
                                if host.press['ctrl'] and identifier in host.press['selection_before']:
                                    view.selected_ids.discard(identifier)
                                elif not host.press['additive']:
                                    view.selected_ids = {identifier}
                                    view.anchor_id = identifier
                            now = time.monotonic()
                            interval = getattr(context.preferences.inputs,'mouse_double_click_time',350)/1000.
                            previous = view.last_click
                            if (not host.press['additive'] and previous and previous[:2]==(kind,identifier) and now-previous[2]<=interval
                                    and math.hypot(x-previous[3],y-previous[4])<6*scale):
                                if kind=='preset':
                                    _load_once(view,identifier)
                                else:
                                    _open_folder(view,identifier)
                            else:
                                view.last_click = (kind,identifier,now,x,y)
                    host.cancel_drag()
                host.area.tag_redraw()
                return {'RUNNING_MODAL'}
            if event.type in {'MOUSEMOVE','INBETWEEN_MOUSEMOVE'}:
                if host.resizing:
                    host.height = min(region.height*.5/scale,max(80.,y/scale))
                elif host.press:
                    _begin_drag(source or view,x,y)
                    if host.box and source:
                        _update_box(source,x,y)
                if host.drag:
                    host.drag['mouse'] = (x,y)
                host.area.tag_redraw()
                return {'RUNNING_MODAL'}
            return {'RUNNING_MODAL'} if inside else {'PASS_THROUGH'}
        except (ReferenceError,RuntimeError,OSError,ValueError) as exc:
            host.notice(exc)
            host.cancel_drag()
            return {'RUNNING_MODAL'}


class BCB_OT_PresetBrowserFolder(bpy.types.Operator):
    bl_idname = 'building_creator.preset_browser_folder'
    bl_label = '프리셋 폴더'
    browser_key: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    group_id: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    action: EnumProperty(items=[(i, i, '') for i in ('CREATE', 'RENAME', 'ROOT', 'DELETE')])
    name: StringProperty(name='폴더 이름', maxlen=64)

    def invoke(self, context, event):
        view = _current(context, self.browser_key)
        if view is None:
            return {'CANCELLED'}
        group = view.library.store.group(self.group_id) if view.library.store.data else None
        if self.action == 'ROOT':
            return self.execute(context)
        if self.action == 'CREATE':
            self.group_id = self.group_id or _creation_parent(view) or ALL
        self.name = group['name'] if group and self.action == 'RENAME' else ''
        view.cancel_drag()
        view.popup_active = True
        return context.window_manager.invoke_props_dialog(self, width=360)

    def cancel(self, context):
        _popup_done(self, context)

    def draw(self, context):
        if self.action == 'DELETE':
            view = _current(context, self.browser_key)
            group = view.library.store.group(self.group_id) if view and view.library.store.data else None
            self.layout.label(text=(group['name'] if group else '선택한 폴더') + ' 및 모든 하위 폴더를 삭제합니다.')
            self.layout.label(text='프리셋 원본 파일은 보존됩니다.', icon='INFO')
        else:
            row = self.layout.row()
            row.activate_init = True
            row.prop(self, 'name')

    def execute(self, context):
        view = _popup_done(self, context)
        if view is None:
            return {'CANCELLED'}
        args = dict(group_id=self.group_id)
        action = self.action
        if action == 'CREATE':
            parent = self.group_id or _creation_parent(view)
            args = dict(name=self.name, parent_id=None if parent in {'',ALL,UNASSIGNED} else parent)
        elif action == 'RENAME':
            args['name'] = self.name
        elif action == 'ROOT':
            action = 'REPARENT'
            args['parent_id'] = None
        return {'FINISHED'} if view.edit(action, **args) else {'CANCELLED'}


class BCB_OT_PresetBrowserSearch(bpy.types.Operator):
    bl_idname = 'building_creator.preset_browser_search'
    bl_label = '프리셋 검색'
    browser_key: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    query: StringProperty(name='이름 검색', description='비우면 검색을 해제합니다')

    def invoke(self, context, event):
        view = _current(context, self.browser_key)
        if view is None:
            return {'CANCELLED'}
        self.query = view.query
        view.cancel_drag()
        view.popup_active = True
        return context.window_manager.invoke_props_dialog(self, width=360)

    def cancel(self, context):
        _popup_done(self, context)

    def execute(self, context):
        view = _popup_done(self, context)
        if view is None:
            return {'CANCELLED'}
        view.query, view.scroll = self.query.strip(), 0.
        view.cancel_drag()
        view.area.tag_redraw()
        return {'FINISHED'}


def _folder_choices(self, context):
    global _enum_items
    view = _current(context, self.browser_key)
    items = [] if self.preset_id else [(ALL, '전체', ''), (UNASSIGNED, '미분류', '')]
    if view:
        for group, depth, children in view.library.store.tree():
            names, identifier = [], group['id']
            while identifier:
                parent = view.library.store.group(identifier)
                names.append(parent['name'])
                identifier = parent['parent_id']
            items.append((group['id'], ' / '.join(reversed(names)), ''))
    numbered = []
    for identifier, label, description in items:
        if identifier in {ALL, UNASSIGNED}:
            number = 0 if identifier == ALL else 1
        else:
            number = _enum_numbers.setdefault(identifier, len(_enum_numbers) + 2)
        numbered.append((identifier, label, description, 0, number))
    items = numbered
    if _enum_items != items:
        _enum_items = _enum_cache.setdefault(tuple(items), items)
    return _enum_items


class BCB_OT_PresetBrowserPickGroup(bpy.types.Operator):
    bl_idname = 'building_creator.preset_browser_pick_group'
    bl_label = '폴더 선택'
    bl_property = 'group'
    browser_key: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    preset_id: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    group: EnumProperty(items=_folder_choices)

    def invoke(self, context, event):
        if not _folder_choices(self, context):
            report_operator(self, {'INFO'}, '먼저 폴더를 만드세요.')
            return {'CANCELLED'}
        view = _current(context, self.browser_key)
        if view:
            view.cancel_drag()
            # Enum search owns a native UI block and has no Python cancel
            # notification. Do not leave an input shield waiting for cancel().
            view.popup_active = False
        context.window_manager.invoke_search_popup(self)
        return {'RUNNING_MODAL'}

    def cancel(self, context):
        _popup_done(self, context)

    def execute(self, context):
        view = _popup_done(self, context)
        if view is None:
            return {'CANCELLED'}
        if self.preset_id:
            success = view.edit('ADD', group_id=self.group, preset_id=self.preset_id)
            if success:
                view.notice('폴더에 추가했습니다. 기존 소속은 유지됩니다.')
            return {'FINISHED'} if success else {'CANCELLED'}
        _navigate(view, self.group)
        view.area.tag_redraw()
        return {'FINISHED'}


class BCB_OT_PresetBrowserRemoveMember(bpy.types.Operator):
    bl_idname = 'building_creator.preset_browser_remove_member'
    bl_label = '이 그룹에서 제외'
    browser_key: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    group_id: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    preset_id: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        view = _current(context, self.browser_key)
        if view is None:
            return {'CANCELLED'}
        return {'FINISHED'} if view.edit('REMOVE', group_id=self.group_id, preset_id=self.preset_id) else {'CANCELLED'}


@persistent
def _browser_load_pre(*args):
    close_all(restore=False)


def close_all(restore=True):
    for view in tuple(_views.values()):
        _close(view, restore)
    indexing.shutdown()


def register_runtime():
    global _handle
    unregister_runtime()
    if not bpy.app.background:
        _handle = bpy.types.SpaceView3D.draw_handler_add(_draw, (), 'WINDOW', 'POST_PIXEL')
    bpy.app.handlers.load_pre.append(_browser_load_pre)


def unregister_runtime():
    global _handle, _generation
    close_all()
    _generation = uuid.uuid4().hex
    _enum_cache.clear()
    _enum_numbers.clear()
    if _handle is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_handle, 'WINDOW')
        _handle = None
    for callback in list(bpy.app.handlers.load_pre):
        if getattr(callback, '__name__', '') == '_browser_load_pre' and getattr(callback, '__module__', '') == __name__:
            bpy.app.handlers.load_pre.remove(callback)


class BCB_OT_PresetBrowserApply(bpy.types.Operator):
    bl_idname = 'building_creator.preset_browser_apply'
    bl_label = '선택한 이미지 적용'
    browser_key: StringProperty()
    identity: StringProperty()
    def execute(self, context):
        view = _current(context, self.browser_key)
        if view: _asset_operator(view, 'apply', self.identity)
        return {'FINISHED'}


class BCB_OT_LayoutList(bpy.types.Operator):
    bl_idname='building_creator.preset_browser_layout_list';bl_label='선택 프리셋 자동배치 목록에 추가'
    browser_key:StringProperty();identity:StringProperty()
    def execute(self,context):
        view=_current(context,self.browser_key)
        if view is None or view.mode!='LAYOUT':return {'CANCELLED'}
        try:
            ids=set(view.selected_ids) if self.identity in view.selected_ids else {self.identity}
            from building_creator.blender.parcel_layout import add_presets
            add_presets(context.scene,[view.library.items[k] for k in sorted(ids)])
            view.notice(str(len(ids))+'개 프리셋을 자동배치 목록에 추가했습니다. 가중치·시드를 지정하세요.')
            return {'FINISHED'}
        except (ValueError,KeyError) as exc:view.notice(str(exc));return {'CANCELLED'}

CLASSES = (BCB_OT_LayoutList,BCB_OT_PresetBrowserApply, BCB_OT_TogglePresetBrowser, BCB_OT_PresetBrowserInput, BCB_OT_PresetBrowserFolder,
           BCB_OT_PresetBrowserSearch, BCB_OT_PresetBrowserPickGroup, BCB_OT_PresetBrowserRemoveMember)
