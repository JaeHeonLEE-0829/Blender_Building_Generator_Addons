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
    cancel_history_reads()
    from building_creator.operators.presets import clear_requests
    clear_requests()
    _pending.clear()
    # A cancelled worker may still finish pure computation. It can only populate
    # its old cache; no Blender IDs or results cross an undo/load boundary.
    plan_cache=PlanCache()


@persistent
def lifecycle(*args):
    _pending.clear()
    for scene in bpy.data.scenes:
        _pending.update(building_ids(scene))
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
    plan_cache=PlanCache()
