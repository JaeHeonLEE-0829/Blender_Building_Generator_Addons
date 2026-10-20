"""Runtime services are rebuilt at lifecycle boundaries; no cached Blender IDs."""
import bpy
from bpy.app.handlers import persistent
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.blender.persistence.diagnostics import RuntimeDiagnosticSink
from building_creator.blender.adapters.execution import BlenderExecutionAdapter,load_blueprint,load_plan
from building_creator.application.services.building import BuildingService
from building_creator.application.jobs.monitor import TaskMonitor
from building_creator.application.services.cache import PlanCache

_diagnostics=None
_pending=set()
_pending_cities=set()
_busy=0
monitor=TaskMonitor()
plan_cache=PlanCache()


def diagnostics():
    global _diagnostics
    if _diagnostics is None:
        try:
            sink=RuntimeDiagnosticSink()
        except (OSError,ValueError) as exc:
            _diagnostics=Diagnostics()
            _diagnostics.report('BC.DIAGNOSTICS.STORAGE_UNAVAILABLE',_diagnostics.operation(),actual=type(exc).__name__,severity='WARNING')
        else:
            _diagnostics=Diagnostics(sink=sink)
    return _diagnostics


def service(scene=None):
    from building_creator.blender.adapters.assets import registry,source_snapshots
    assets=registry()
    return BuildingService(BlenderExecutionAdapter(scene),diagnostics(),assets=assets,
                           asset_realizations=source_snapshots(assets),monitor=monitor,cache=plan_cache)


def building_ids(scene):
    if scene.get('bc_preview'):
        return []
    result={o.get('bc_building_id') for o in scene.objects if o.get('bc_building_id')}
    if hasattr(scene,'bc_settings') and scene.bc_settings.building_id:
        result.add(scene.bc_settings.building_id)
    return sorted(result)


@persistent
def before_load(*args):
    global plan_cache
    from building_creator.operators.jobs import cancel_all
    from building_creator.ui.panels.tasks import cancel_history_reads
    cancel_all()
    from building_creator.operators.city import cancel_all as cancel_placement
    from building_creator.operators.city_jobs import cancel_all as cancel_city_jobs
    cancel_placement(); cancel_city_jobs()
    from building_creator.blender import city_catalog
    city_catalog.clear()
    cancel_history_reads()
    from building_creator.operators.presets import clear_requests
    clear_requests()
    _pending.clear()
    _pending_cities.clear()
    # A cancelled worker may still finish pure computation. It can only populate
    # its old cache; no Blender IDs or results cross an undo/load boundary.
    plan_cache=PlanCache()


@persistent
def before_save(*args):
    # A .blend must never contain a transient preview or a half-applied job.
    # Cancellation uses each job's existing rollback boundary.
    from building_creator.operators.city import cancel_all as cancel_placement
    from building_creator.operators.city_jobs import cancel_all as cancel_city_jobs
    from building_creator.operators.jobs import cancel_all
    cancel_placement(); cancel_city_jobs(); cancel_all()


@persistent
def lifecycle(*args):
    from building_creator.blender import city_catalog
    from building_creator.operators.city import _placing
    if not _placing:
        # Transient presentation data may occur in older undo snapshots.
        for obj in list(bpy.data.objects):
            if obj.get('bc_city_preview'):
                bpy.data.objects.remove(obj,do_unlink=True)
        for scene in bpy.data.scenes:
            if hasattr(scene,'bc_city'): scene.bc_city.active=False
    # UI drawing can recreate icons between a pre-handler and undo/load itself.
    # Recreate those handles after the boundary as well.
    city_catalog.clear()
    _pending.clear()
    _pending_cities.clear()
    for scene in bpy.data.scenes:
        _pending.update(building_ids(scene))
        if scene.get('bc_city_document'):
            _pending_cities.add(scene.name)  # Ephemeral queue, never persistent identity.
    _pending.update(t['bc_building_id'] for t in bpy.data.texts if t.get('bc_role')=='blueprint' and t.get('bc_building_id'))


@persistent
def depsgraph(scene,graph):
    if _busy:
        return
    for update in graph.updates:
        item=update.id
        if isinstance(item,bpy.types.Object) and item.get('bc_building_id'):
            _pending.add(item['bc_building_id'])
        elif isinstance(item,(bpy.types.Mesh,bpy.types.Material,bpy.types.NodeTree)):
            # Discover candidates only; expensive hashing remains in the deferred health check.
            _pending.update(building_ids(scene))


def inspect_pending():
    if _busy:
        return 1.
    from building_creator.blender.adapters.city import load_city,CityAdapter
    from building_creator.application.services.city import CityService
    for name in tuple(_pending_cities):
        _pending_cities.discard(name)
        scene=bpy.data.scenes.get(name)
        if scene is None: continue
        try:
            city=load_city(scene)
            if city and not city.read_only:
                issues=CityService(CityAdapter(scene),diagnostics()).health(city)
                if issues:
                    scene.bc_city.message='도시 연결 확인 필요: '+issues[0][0]
                    for code,cid,expected,actual in issues:
                        diagnostics().report(code,diagnostics().operation().child(component_id=cid),
                                             expected=expected,actual=actual)
        except (ValueError,KeyError,TypeError) as exc:
            scene.bc_city.message='도시 데이터 확인 필요: '+str(exc)
    pending=list(_pending); _pending.clear()
    for bid in pending[:8]:
        scene=next((s for s in bpy.data.scenes if bid in building_ids(s)),None)
        if scene is None:
            scene=bpy.context.scene
        try:
            blueprint,plan=load_blueprint(bid),load_plan(bid)
            if blueprint and plan:
                service(scene).health(blueprint,plan)
        except (ValueError,KeyError,TypeError) as exc:
            diag=diagnostics(); diag.report('BC.LIFECYCLE.STALE_BINDING',diag.operation(bid),actual=type(exc).__name__)
    _pending.update(pending[8:])
    return 1.


class MutationGuard:
    def __enter__(self):
        global _busy
        _busy+=1
        return self

    def __exit__(self,*exc):
        global _busy
        _busy-=1


def _initial_lifecycle():
    """Run the first scene scan only after add-on registration leaves RestrictData."""
    data=getattr(bpy,'data',None)
    if data is None or not hasattr(data,'scenes'):
        return .1
    lifecycle()
    return None


def register():
    diagnostics()
    if before_save not in bpy.app.handlers.save_pre:
        bpy.app.handlers.save_pre.append(before_save)
    for name in ('load_pre','undo_pre','redo_pre'):
        handlers=getattr(bpy.app.handlers,name)
        if before_load not in handlers:
            handlers.append(before_load)
    for name in ('load_post','undo_post','redo_post','save_post'):
        handlers=getattr(bpy.app.handlers,name)
        if lifecycle not in handlers:
            handlers.append(lifecycle)
    if depsgraph not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(depsgraph)
    if not bpy.app.timers.is_registered(inspect_pending):
        bpy.app.timers.register(inspect_pending,first_interval=1.,persistent=True)
    if not bpy.app.timers.is_registered(_initial_lifecycle):
        bpy.app.timers.register(_initial_lifecycle,first_interval=0.,persistent=False)


def unregister():
    global _diagnostics,plan_cache
    if before_save in bpy.app.handlers.save_pre:
        bpy.app.handlers.save_pre.remove(before_save)
    for name in ('load_pre','undo_pre','redo_pre'):
        handlers=getattr(bpy.app.handlers,name)
        if before_load in handlers:
            handlers.remove(before_load)
    for name in ('load_post','undo_post','redo_post','save_post'):
        handlers=getattr(bpy.app.handlers,name)
        if lifecycle in handlers:
            handlers.remove(lifecycle)
    if depsgraph in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(depsgraph)
    if bpy.app.timers.is_registered(inspect_pending):
        bpy.app.timers.unregister(inspect_pending)
    if bpy.app.timers.is_registered(_initial_lifecycle):
        bpy.app.timers.unregister(_initial_lifecycle)
    _pending.clear(); _diagnostics=None
    _pending_cities.clear()
    plan_cache=PlanCache()
    from building_creator.blender import city_catalog
    city_catalog.clear()
