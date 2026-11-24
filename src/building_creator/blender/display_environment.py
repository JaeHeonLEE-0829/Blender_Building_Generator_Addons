"""Display-only read scope. Commands/adapters always load fresh authority.

The scope covers synchronous panel poll/draw and nested enum label callbacks;
it never survives a yield or supplies a document to an operator.
"""
from contextvars import ContextVar
from functools import wraps
import bpy
from bpy.app.handlers import persistent
from building_creator.application.services.display_environment import DisplayReads

_reads = DisplayReads()
_scope = ContextVar('bc_display_environment', default=None)


def load_environment(scene):
    scoped = _scope.get()
    if scoped is not None and scoped[0] == scene.as_pointer():
        return scoped[1]
    from building_creator.blender.adapters.environment import load_environment as authoritative
    return authoritative(scene)


def _redraw():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == 'VIEW_3D':
                area.tag_redraw()


def _tick():
    # Main thread only. A deleted scene cannot retain a cache slot or native ID.
    live = {s.as_pointer() for s in bpy.data.scenes}
    for key in tuple(_reads.slots):
        if key not in live:
            _reads.discard(key)
    if _reads.poll():
        _redraw()
    return .05 if _reads.pending else None


def state(scene):
    result = _reads.request(scene.as_pointer(), scene.get('bc_environment_document'))
    if _reads.pending and not bpy.app.timers.is_registered(_tick):
        bpy.app.timers.register(_tick, first_interval=.05)
    return result


def display_panel(cls):
    """Gate existing widgets on exact current validated display data."""
    original_poll = cls.poll.__func__
    original_draw = cls.draw
    base = cls.__name__ == 'BC_PT_environment'

    @classmethod
    def poll(panel, context):
        if not context.scene or not context.region or context.region.type != 'UI':
            return False
        result = state(context.scene)
        if result.status in ('PENDING', 'ERROR'):
            return base
        if result.view is not None and result.view.read_only:
            return base
        token = _scope.set((context.scene.as_pointer(), result.view))
        try:
            return original_poll(panel, context)
        finally:
            _scope.reset(token)

    @wraps(original_draw)
    def draw(self, context):
        result = state(context.scene)
        if result.status in ('PENDING', 'ERROR'):
            self.layout.label(text='환경 문서 확인 중…' if result.status == 'PENDING' else '환경 문서 오류 · 편집 차단', icon='INFO' if result.status == 'PENDING' else 'ERROR')
            if result.error:
                from building_creator.ui.panels.parcel_layout import wrap
                wrap(self.layout, result.error, context.region.width)
            return
        if result.view is not None and result.view.read_only:
            self.layout.label(text='지원하지 않는 환경 문서 · 원문 보존 · 읽기 전용', icon='ERROR')
            return
        token = _scope.set((context.scene.as_pointer(), result.view))
        try:
            original_draw(self, context)
        finally:
            _scope.reset(token)

    cls.poll = poll
    cls.draw = draw
    return cls


@persistent
def clear(*unused):
    _reads.close()
    if bpy.app.timers.is_registered(_tick):
        bpy.app.timers.unregister(_tick)


def register():
    for name in ('load_pre', 'undo_pre', 'redo_pre'):
        handlers = getattr(bpy.app.handlers, name)
        if clear not in handlers:
            handlers.append(clear)


def unregister():
    clear()
    for name in ('load_pre', 'undo_pre', 'redo_pre'):
        handlers = getattr(bpy.app.handlers, name)
        if clear in handlers:
            handlers.remove(clear)
