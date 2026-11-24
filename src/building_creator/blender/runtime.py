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
_city_scopes={}
_pending_environments={}
_undo_before={}
_undo_pending=None
_boundary=False
last_restore_scope={}
_shading_bindings={}


def shading_binding(obj):
    # Observational values only. Names here detect binding edits; they are never
    # used to identify or mutate an object or resolve a persistent document ID.
    return (obj.hide_render,obj.hide_viewport,tuple(
        (slot.link,slot.material.name_full,slot.material.get('bc_material_key'),
         slot.material.library.filepath if slot.material.library else '') if slot.material else None
        for slot in obj.material_slots))
_busy=0
_inspection=None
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
            _diagnostics=Diagnostics(sink=sink,asynchronous_io=not bpy.app.background)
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


def retained_without_realization(bid):
    """An explicit scene reset can keep design documents without a live building."""
    from building_creator.blender.adapters.execution import text_for
    text=text_for(bid,'blueprint')
    return bool(text and text.get('bc_scene_clear_retained') and not any(
        o.get('bc_building_id')==bid and not o.get('bc_detached')
        for scene in bpy.data.scenes for o in scene.objects))


@persistent
def before_load(*args,preserve_pure=False):
    global plan_cache,_inspection
    from building_creator.operators.village import cancel_all as cancel_villages
    cancel_villages()
    from building_creator.operators.environment import cancel_all as cancel_environment
    from building_creator.blender.environment_runtime import clear as clear_environment
    cancel_environment()
    from building_creator.blender.property_groups.compositing import clear_ui
    clear_ui()
    if not preserve_pure:clear_environment()
    if _inspection is not None:
        _inspection.close(); _inspection=None
    from building_creator.operators.jobs import cancel_all
    from building_creator.ui.panels.tasks import cancel_history_reads
    cancel_all()
    from building_creator.operators.city import cancel_all as cancel_placement
    from building_creator.operators.city_jobs import cancel_all as cancel_city_jobs
    cancel_placement(); cancel_city_jobs()
    from building_creator.blender import city_catalog
    city_catalog.clear()
    from building_creator.blender.persistence import presets
    presets.clear()
    from building_creator.ui import preset_browser
    preset_browser.close_all()
    cancel_history_reads()
    from building_creator.operators.presets import clear_requests
    clear_requests()
    _pending.clear()
    _pending_cities.clear()
    _city_scopes.clear();_pending_environments.clear()
    # A cancelled worker may still finish pure computation. It can only populate
    # its old cache; no Blender IDs or results cross an undo/load boundary.
    if not preserve_pure:
        plan_cache=PlanCache()
        from building_creator.blender import undo_scope
        undo_scope.clear()


@persistent
def before_undo(*args):
    global _undo_before,_boundary,_undo_pending
    _boundary=True
    _undo_pending=(set(_pending),set(_pending_cities),dict(_city_scopes),dict(_pending_environments))
    before_load(preserve_pure=True)
    from building_creator.blender.undo_scope import scene_key,CURSOR
    _undo_before={scene_key(s):s.get(CURSOR,'') for s in bpy.data.scenes if scene_key(s)}


@persistent
def after_undo(*args):
    global _boundary,last_restore_scope
    from building_creator.blender import undo_scope
    from building_creator.blender.adapters.city import load_city
    try:
        current={undo_scope.scene_key(s):s for s in bpy.data.scenes if undo_scope.scene_key(s)}
        scopes=[]
        for key in set(current)|set(_undo_before):
            scene=current.get(key)
            previous=_undo_before.get(key,'')
            now=scene.get(undo_scope.CURSOR,'') if scene else ''
            if previous==now:continue
            changes=undo_scope.between(previous,now)
            if scene is None or changes is None:
                lifecycle();last_restore_scope={'full':True};return
            scopes.append((scene,changes))
        if not scopes:
            # No known transaction was crossed: native/external edits can touch
            # arbitrary data and must not be mistaken for a verified fast path.
            lifecycle();last_restore_scope={'full':True};return
        last_restore_scope={'full':False,'buildings':0,'city_components':0,'environment_components':0}
        for scene,changes in scopes:
            # Finish Blender's restore evaluation inside the boundary. Otherwise
            # the operator wrapper emits every restored source as an external
            # edit after undo_post, defeating the scoped reconciliation below.
            for layer in scene.view_layers:layer.update()
            for owner,families in changes:
                if 'BUILDING' in families:
                    _pending.add(owner);last_restore_scope['buildings']+=1
                if 'CITY' in families:
                    _pending_cities.add(scene.name)
                    _city_scopes.setdefault(scene.name,set()).update(families['CITY'])
                    last_restore_scope['city_components']+=len(families['CITY'])
                if 'ENVIRONMENT' in families:
                    _pending_environments.setdefault(scene.name,set()).update(families['ENVIRONMENT'])
                    last_restore_scope['environment_components']+=len(families['ENVIRONMENT'])
        # External observations queued before Undo still need checking. A known
        # transaction is never permission to discard an unrelated user's edit.
        if _undo_pending:
            buildings,cities,city_scopes,environments=_undo_pending
            _pending.update(buildings)
            for name in cities:
                _pending_cities.add(name)
                if name not in city_scopes:_city_scopes.pop(name,None)
                elif name in _city_scopes:_city_scopes[name].update(city_scopes[name])
            for name,ids in environments.items():
                if ids is None:_pending_environments[name]=None
                elif name not in _pending_environments:_pending_environments[name]=set(ids)
                elif _pending_environments[name] is not None:_pending_environments[name].update(ids)
    finally:
        _boundary=False
        from building_creator.blender.environment_observations import bump_scene_epoch
        bump_scene_epoch()
        if (_pending or _pending_cities or _pending_environments) and bpy.app.timers.is_registered(inspect_pending):
            bpy.app.timers.unregister(inspect_pending)
            bpy.app.timers.register(inspect_pending,first_interval=0.,persistent=True)


@persistent
def before_save(*args):
    from building_creator.operators.village import cancel_all as cancel_villages
    cancel_villages()
    # A .blend must never contain a transient preview or a half-applied job.
    # Cancellation uses each job's existing rollback boundary.
    from building_creator.operators.city import cancel_all as cancel_placement
    from building_creator.operators.environment import cancel_all as cancel_environment
    cancel_environment()
    from building_creator.operators.city_jobs import cancel_all as cancel_city_jobs
    from building_creator.operators.jobs import cancel_all
    cancel_placement(); cancel_city_jobs(); cancel_all()
    from building_creator.blender.compositor_runtime import cancel_all as cancel_compositing
    cancel_compositing()
    from building_creator.blender.compositor_resource import prepare_save
    try:prepare_save()
    except (ValueError,RuntimeError) as exc:
        # Preserve edited resources verbatim; saving is never permission to
        # re-adopt a user's node, image, socket or interpretation changes.
        print('Building Creator: 합성 입력 경로를 그대로 보존합니다: '+str(exc))


@persistent
def lifecycle(*args):
    from building_creator.blender.environment_observations import clear
    clear()
    global _inspection
    if _inspection is not None:
        _inspection.close(); _inspection=None
    from building_creator.blender import city_catalog
    from building_creator.operators.city import _placing
    if not _placing:
        # Transient presentation data may occur in older undo snapshots.
        for obj in list(bpy.data.objects):
            if obj.get('bc_city_preview'):
                bpy.data.objects.remove(obj,do_unlink=True)
        for scene in bpy.data.scenes:
            if hasattr(scene,'bc_city') and scene.bc_city.active:
                scene.bc_city.active=False
    # UI drawing can recreate icons between a pre-handler and undo/load itself.
    # Recreate those handles after the boundary as well.
    city_catalog.clear()
    _pending.clear()
    _pending_cities.clear()
    _city_scopes.clear();_pending_environments.clear()
    for scene in bpy.data.scenes:
        _pending.update(building_ids(scene))
        if scene.get('bc_city_document'):
            _pending_cities.add(scene.name)  # Ephemeral queue, never persistent identity.
        if scene.get('bc_environment_document'):_pending_environments[scene.name]=None
    _pending.update(t['bc_building_id'] for t in bpy.data.texts if t.get('bc_role')=='blueprint' and t.get('bc_building_id'))
    _shading_bindings.clear()
    _shading_bindings.update((o.get('bc_component_id'),shading_binding(o)) for o in bpy.data.objects if o.get('bc_building_id'))


@persistent
def depsgraph(scene,graph):
    if not _boundary:
        from building_creator.blender.environment_observations import updates
        updates(graph)
    if _busy or _boundary:
        return
    for update in graph.updates:
        item=update.id
        if isinstance(item,bpy.types.Object) and item.get('bc_building_id'):
            key=item.get('bc_component_id');binding=shading_binding(item)
            if update.is_updated_geometry or update.is_updated_transform or _shading_bindings.get(key)!=binding:
                _pending.add(item['bc_building_id'])
            _shading_bindings[key]=binding
        elif isinstance(item,bpy.types.Object) and item.get('bc_city_placement_id'):
            _pending_cities.add(scene.name);_city_scopes.pop(scene.name,None)
        elif isinstance(item,bpy.types.Object) and item.get('bc_environment_id'):
            name=scene.name
            if name not in _pending_environments:_pending_environments[name]=set()
            if _pending_environments[name] is not None:
                _pending_environments[name].add(item['bc_environment_component'])
        elif isinstance(item,(bpy.types.Mesh,bpy.types.Material,bpy.types.NodeTree)):
            # Discover actual users of a changed resource. Terrain meshes and
            # unrelated materials no longer enqueue every building in a scene.
            for obj in scene.objects:
                if not obj.get('bc_building_id'):continue
                used=obj.data==item if isinstance(item,bpy.types.Mesh) else any(
                    slot.material and (slot.material==item or slot.material.node_tree==item) for slot in obj.material_slots)
                if used:_pending.add(obj['bc_building_id'])


def _inspect_steps():
    """Observational checks, yielded between documents and bounded binding batches.

    Do not construct BuildingService here: asset realization snapshots are generation
    inputs and are unrelated to checking a saved plan. Never retain this iterator
    across an undo/load boundary.
    """
    from building_creator.blender.adapters.city import load_city,CityAdapter
    from building_creator.application.services.city import CityService
    from building_creator.core.contracts.generation import GenerationPlan
    from building_creator.validation.reconciliation import reconcile
    for name in tuple(_pending_cities):
        _pending_cities.discard(name)
        scene=bpy.data.scenes.get(name)
        if scene is None: continue
        try:
            city=load_city(scene)
            if city and not city.read_only:
                scope=_city_scopes.pop(name,None)
                from building_creator.blender.adapters.city import frames
                plan=city.plan(frames(scene))
                if scope is not None:plan=GenerationPlan(plan.building_id,plan.input_hash,tuple(c for c in plan.components if c.component_id in scope))
                issues=reconcile(plan,CityAdapter(scene).bindings(city.building_id,scope))
                if issues:
                    scene.bc_city.message='도시 연결 확인 필요: '+issues[0][0]
                    for code,cid,expected,actual in issues:
                        diagnostics().report(code,diagnostics().operation().child(component_id=cid),
                                             expected=expected,actual=actual)
        except (ValueError,KeyError,TypeError) as exc:
            scene.bc_city.message='도시 데이터 확인 필요: '+str(exc)
        yield
    from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
    for name in tuple(_pending_environments):
        scope=_pending_environments.pop(name)
        scene=bpy.data.scenes.get(name)
        if scene is None:continue
        document=load_environment(scene);plan=load_environment_plan(scene)
        if document and plan:
            if scope is not None:plan=GenerationPlan(plan.building_id,plan.input_hash,tuple(c for c in plan.components if c.component_id in scope))
            issues=reconcile(plan,EnvironmentAdapter(scene).bindings(document.building_id,scope))
            for code,cid,expected,actual in issues:
                scene.bc_environment.message='환경 연결 확인 필요: '+code
                diagnostics().report(code,diagnostics().operation().child(component_id=cid),expected=expected,actual=actual)
        yield
    pending=sorted(_pending)
    for bid in pending:
        _pending.discard(bid)
        if retained_without_realization(bid):continue
        scene=next((s for s in bpy.data.scenes if bid in building_ids(s)),None)
        if scene is None:
            scene=bpy.context.scene
        try:
            blueprint=load_blueprint(bid)
            yield
            plan=load_plan(bid)
            yield
            if blueprint and plan:
                from building_creator.validation.reconciliation import reconcile_steps
                bindings=yield from BlenderExecutionAdapter(scene).bindings_steps(bid,time_budget=.006)
                # A human edit between batches queues a fresh complete observation.
                if bid in _pending:continue
                issues=yield from reconcile_steps(plan,bindings)
                if bid in _pending:continue
                if blueprint.hash!=plan.input_hash or blueprint.building_id!=plan.building_id:
                    issues.insert(0,('BC.RECONCILIATION.SOURCE_MISMATCH',None,blueprint.hash,plan.input_hash))
                diag=diagnostics();ctx=diag.operation(bid)
                for code,cid,expected,actual in issues:
                    diag.report(code,ctx.child(component_id=cid),expected=expected,actual=actual)
                    yield
        except (ValueError,KeyError,TypeError) as exc:
            diag=diagnostics(); diag.report('BC.LIFECYCLE.STALE_BINDING',diag.operation(bid),actual=type(exc).__name__)
        yield


def inspect_pending():
    global _inspection
    if _busy:return .2
    if _inspection is None:
        if not _pending and not _pending_cities and not _pending_environments:return 1.
        _inspection=_inspect_steps()
    try:
        # view_layer.update during observation must not enqueue its own results.
        with MutationGuard():next(_inspection)
    except StopIteration:
        _inspection=None
    except (ReferenceError,RuntimeError):
        # An ID may have been removed by another operator between timer ticks.
        # Rebuild the queue from current scene identities, never a cached bpy ID.
        _inspection.close();_inspection=None
        lifecycle()
    return .02 if _inspection is not None or _pending or _pending_cities or _pending_environments else 1.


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
    from building_creator.blender.cache_runtime import initialize
    initialize()
    lifecycle()
    return None


def register():
    diagnostics()
    if before_save not in bpy.app.handlers.save_pre:
        bpy.app.handlers.save_pre.append(before_save)
    for name in ('load_pre',):
        handlers=getattr(bpy.app.handlers,name)
        if before_load not in handlers:
            handlers.append(before_load)
    for name in ('load_post',):
        handlers=getattr(bpy.app.handlers,name)
        if lifecycle not in handlers:
            handlers.append(lifecycle)
    for name,callback in (('undo_pre',before_undo),('redo_pre',before_undo),('undo_post',after_undo),('redo_post',after_undo)):
        handlers=getattr(bpy.app.handlers,name)
        if callback not in handlers:handlers.append(callback)
    if depsgraph not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(depsgraph)
    if not bpy.app.timers.is_registered(inspect_pending):
        bpy.app.timers.register(inspect_pending,first_interval=1.,persistent=True)
    if not bpy.app.timers.is_registered(_initial_lifecycle):
        bpy.app.timers.register(_initial_lifecycle,first_interval=0.,persistent=False)


def unregister():
    global _diagnostics,plan_cache,_inspection
    if _inspection is not None:
        _inspection.close();_inspection=None
    if before_save in bpy.app.handlers.save_pre:
        bpy.app.handlers.save_pre.remove(before_save)
    for name in ('load_pre',):
        handlers=getattr(bpy.app.handlers,name)
        if before_load in handlers:
            handlers.remove(before_load)
    for name in ('load_post',):
        handlers=getattr(bpy.app.handlers,name)
        if lifecycle in handlers:
            handlers.remove(lifecycle)
    for name,callback in (('undo_pre',before_undo),('redo_pre',before_undo),('undo_post',after_undo),('redo_post',after_undo)):
        handlers=getattr(bpy.app.handlers,name)
        if callback in handlers:handlers.remove(callback)
    if depsgraph in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(depsgraph)
    if bpy.app.timers.is_registered(inspect_pending):
        bpy.app.timers.unregister(inspect_pending)
    if bpy.app.timers.is_registered(_initial_lifecycle):
        bpy.app.timers.unregister(_initial_lifecycle)
    _pending.clear()
    if _diagnostics is not None:_diagnostics.close()
    _diagnostics=None
    _pending_cities.clear()
    plan_cache=PlanCache()
    from building_creator.blender import city_catalog
    city_catalog.clear()
    from building_creator.blender import thumbnail_jobs
    thumbnail_jobs.cancel_all()
    from building_creator.blender.persistence import presets
    presets.clear()
    from building_creator.ui import preset_browser
    preset_browser.close_all()
