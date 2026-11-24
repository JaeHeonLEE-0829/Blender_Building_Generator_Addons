"""Explicit persistent cache selection; registration never opens a file dialog."""
from pathlib import Path
import tempfile
import hashlib
import bpy
from building_creator.application.services.disk_cache import ManagedCache

_store = None
_temporary = None
_selected = None
_error = ''
_source_key = None
_fallback = None
_fallback_store = None
_migration = None


def _bind_plan_cache(cache=None):
    global _source_key
    from building_creator.application.services.cache import configure_default_disk
    from building_creator.blender import runtime
    if cache and _source_key is None:
        root=Path(__file__).resolve().parents[1];digest=hashlib.sha256()
        for path in sorted(root.rglob('*')):
            if path.suffix in ('.py','.json','.png') and '__pycache__' not in path.parts:
                digest.update(path.relative_to(root).as_posix().encode());digest.update(path.read_bytes())
        _source_key=digest.hexdigest()
    configure_default_disk(cache,_source_key or '')
    runtime.plan_cache.configure_disk(cache,_source_key or '')
    from building_creator.blender import environment_runtime
    environment_runtime.tile_cache.configure_disk(cache,_source_key or '')


def source_key():
    if _source_key is None:
        _bind_plan_cache(_store if _temporary is None else None)
    return _source_key or 'session'


def preferences():
    addon = bpy.context.preferences.addons.get('building_creator')
    return addon.preferences if addon else None


def store():
    global _store, _temporary, _selected, _error
    p = preferences()
    selected = p.cache_root if p and p.cache_enabled else ''
    if _store is not None and selected == _selected:
        if p and _temporary is None:
            _store.quota = int(p.cache_gib * 1024**3)
            _store.reserve = int(p.reserve_gib * 1024**3)
        return _store
    if _store is not None:
        # Browsers and jobs hold paths into this store. Changes are applied by
        # configure() only after they have released those paths.
        raise ValueError('캐시 작업을 종료한 뒤 경로 변경을 적용하세요.')
    _selected = selected
    if selected:
        try:
            _store = ManagedCache(bpy.path.abspath(selected), int(p.cache_gib * 1024**3), int(p.reserve_gib * 1024**3))
            _error = ''
            _bind_plan_cache(_store)
            return _store
        except (OSError, ValueError) as exc:
            _error = str(exc)
    _temporary = tempfile.TemporaryDirectory(prefix='bc-cache-session-')
    _store = ManagedCache(_temporary.name, reserve=0)
    return _store


def directory(category):
    cache = store()
    # path() validates the category and creates it, without registering a file.
    return cache.path(category, 'directory').parent


def temporary_store():
    global _fallback,_fallback_store
    if _fallback_store is None:
        _fallback=tempfile.TemporaryDirectory(prefix='bc-cache-fallback-')
        _fallback_store=ManagedCache(_fallback.name,reserve=0)
    return _fallback_store


def derived_store(incoming=0,*,require_space=False):
    """Keep the chosen root and live leases; disposable files can use a session."""
    global _error
    cache=store()
    try:
        if cache.collect(incoming):return cache
    except (OSError,ValueError) as exc:_error=str(exc)
    _error='선택한 캐시를 쓸 수 없어 미리보기를 임시 세션/RAM에서 처리합니다.'
    fallback=temporary_store()
    if require_space and not fallback.collect(incoming):
        raise OSError('미리보기용 임시 공간이 부족합니다. 캐시 공간을 확보한 뒤 다시 시도하세요.')
    return fallback


def record(path, key, category):
    cache = store()
    cache.record(Path(path), key, category)
    return cache.collect()


def status():
    p = preferences()
    return {'persistent': bool(_store and _temporary is None), 'error': _error,
            'path': str(_store.root) if _store else '', 'configured': bool(p and p.cache_enabled),
            'fallback':bool(_fallback_store)}


def shutdown():
    global _store, _temporary, _selected,_fallback,_fallback_store
    if _migration is not None:_migration.cancel(bpy.context)
    from building_creator.blender import thumbnail_jobs
    thumbnail_jobs.cancel_all()
    _store = None
    _bind_plan_cache()
    _selected = None
    if _temporary:
        _temporary.cleanup()
        _temporary = None
    _fallback_store=None
    if _fallback:_fallback.cleanup();_fallback=None


def configure(root=None):
    from building_creator.blender import thumbnail_jobs, preset_browser_index
    from building_creator.ui import preset_browser
    from building_creator.operators.jobs import generation_running
    if generation_running():raise ValueError('생성·편집 작업이 끝난 뒤 캐시 설정을 변경하세요.')
    from building_creator.blender import environment_runtime
    if environment_runtime.tile_cache.planning:raise ValueError('취소된 계획 작업의 정리가 끝난 뒤 캐시 설정을 변경하세요.')
    if thumbnail_jobs.busy():
        raise ValueError('썸네일 생성이 끝난 뒤 캐시 설정을 변경하세요.')
    if _migration is not None:raise ValueError('캐시 복사가 끝난 뒤 경로를 변경하세요.')
    # Verify the chosen root before changing the working configuration.
    if root:
        p = preferences()
        ManagedCache(root, int(p.cache_gib * 1024**3), int(p.reserve_gib * 1024**3))
    preset_browser.close_all()
    preset_browser_index.shutdown()
    shutdown()
    p = preferences()
    p.cache_root = str(Path(root).resolve()) if root else ''
    p.cache_enabled = bool(root)
    p.cache_setup_dismissed = True
    store()


def initialize():
    p=preferences()
    if p and p.cache_enabled:store()


class BCPreferences(bpy.types.AddonPreferences):
    bl_idname = 'building_creator'
    cache_root: bpy.props.StringProperty(name='캐시 폴더', subtype='DIR_PATH', default='')
    cache_enabled: bpy.props.BoolProperty(default=False, options={'HIDDEN'})
    cache_setup_dismissed: bpy.props.BoolProperty(default=False, options={'HIDDEN'})
    cache_gib: bpy.props.FloatProperty(name='최대 캐시 용량 (GiB)', default=10, min=.1, max=1024)
    reserve_gib: bpy.props.FloatProperty(name='남길 디스크 여유 (GiB)', default=2, min=0, max=1024)

    def draw(self, context):
        draw_setup(self.layout)


class BC_OT_cache_setup(bpy.types.Operator):
    bl_idname = 'building_creator.cache_setup'
    bl_label = '캐시 폴더 설정'
    directory: bpy.props.StringProperty(subtype='DIR_PATH', default='D:\\BuildingCreatorCache')
    action: bpy.props.EnumProperty(items=[('SELECT', '폴더 선택', ''), ('LATER', '나중에 설정', ''), ('CLEAN', '미사용 캐시 정리', '')])

    def invoke(self, context, event):
        if self.action == 'SELECT':
            context.window_manager.fileselect_add(self)
            return {'RUNNING_MODAL'}
        return self.execute(context)

    def execute(self, context):
        try:
            if self.action == 'SELECT':
                configure(bpy.path.abspath(self.directory))
            elif self.action == 'LATER':
                configure()
            else:
                if not store().collect():
                    raise ValueError('사용 중이거나 소유권이 불명확한 항목을 보호했습니다. 새 캐시 쓰기를 중단합니다.')
            if context.area:
                context.area.tag_redraw()
            return {'FINISHED'}
        except (OSError, ValueError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}


def draw_setup(layout):
    p = preferences()
    box = layout.box()
    state = status()
    box.label(text='파생 이미지·계획 캐시', icon='DISK_DRIVE')
    box.label(text='원본 프리셋·자원·복구 기록은 정리하지 않습니다.')
    if p:
        box.prop(p, 'cache_gib')
        box.prop(p, 'reserve_gib')
    box.label(text=state['path'] if state['persistent'] else '현재: 종료 시 지우는 임시 세션 저장소')
    if state['error']:
        box.label(text=state['error'][:100], icon='ERROR')
    row = box.row(align=True)
    row.operator('building_creator.cache_setup', text='폴더 선택').action = 'SELECT'
    row.operator('building_creator.cache_setup', text='나중에 설정').action = 'LATER'
    if state['persistent']:
        box.operator('building_creator.cache_setup', text='미사용 파생 캐시 정리').action = 'CLEAN'
        box.operator('building_creator.cache_migrate',text='기존 검증된 캐시에서 복사')
        box.label(text='소유권 없는 이전 폴더는 보존 · 복사 완료 파일은 취소해도 유지')


CLASSES = (BCPreferences, BC_OT_cache_setup)


class BC_OT_cache_migrate(bpy.types.Operator):
    bl_idname='building_creator.cache_migrate'
    bl_label='기존 검증된 캐시에서 복사'
    directory:bpy.props.StringProperty(subtype='DIR_PATH')

    def invoke(self,context,event):
        context.window_manager.fileselect_add(self);return {'RUNNING_MODAL'}

    def execute(self,context):
        global _migration
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        if _migration is not None or not status()['persistent']:
            self.report({'WARNING'},'먼저 대상 영구 캐시를 선택하고 기존 복사를 종료하세요.');return {'CANCELLED'}
        self._finished=False;self._result={'CANCELLED'};self._timer=None
        self._stop=Event();self._pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='bc-cache-copy')
        self._future=self._pool.submit(store().migrate_from,bpy.path.abspath(self.directory),cancelled=self._stop.is_set)
        _migration=self
        if bpy.app.background:return self._finish(context)
        self._timer=context.window_manager.event_timer_add(.1,window=context.window)
        context.window_manager.modal_handler_add(self);return {'RUNNING_MODAL'}

    def modal(self,context,event):
        if self._finished:return self._result
        if event.type=='ESC':self._stop.set()
        if event.type=='TIMER' and self._future.done():return self._finish(context)
        return {'RUNNING_MODAL'}

    def _finish(self,context):
        global _migration
        if self._finished:return self._result
        try:
            result=self._future.result()
            self.report({'INFO'},'검증된 파생 파일 복사: '+str(result))
            self._result={'CANCELLED'} if result['cancelled'] else {'FINISHED'}
            return self._result
        except (OSError,ValueError) as exc:
            self.report({'ERROR'},str(exc));return {'CANCELLED'}
        finally:
            self._finished=True
            if self._timer:context.window_manager.event_timer_remove(self._timer);self._timer=None
            self._pool.shutdown(wait=True)
            if _migration is self:_migration=None

    def cancel(self,context):
        self._stop.set();self._finish(context)


CLASSES=(*CLASSES,BC_OT_cache_migrate)
