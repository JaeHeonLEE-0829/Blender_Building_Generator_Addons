"""Native material-only edits in a saved private hillside scene, with phase timings."""
from pathlib import Path
import sys,os,time,json,traceback
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'src'))
sys.path.insert(0,str(Path(__file__).resolve().parent))
import bpy,building_creator
from building_creator.blender import runtime,thumbnail_jobs
from building_creator.blender.adapters.city import load_city,source_scene
from building_creator.blender.adapters.execution import load_blueprint,load_plan
from building_creator.blender.property_groups.settings import synchronize
from building_creator.operators import jobs
OUT=ROOT/'.local/environment-v1'
from performance_support import Run
label=sys.argv[sys.argv.index('--output')+1] if '--output' in sys.argv else 'material'
run=Run(label,quick='--quick' in sys.argv,profiled='--profile' in sys.argv or '--profile-worker' in sys.argv)
timing_trace=[]
if '--trace-io' in sys.argv:
    from building_creator.blender.persistence.diagnostics import RuntimeDiagnosticSink
    original_append=RuntimeDiagnosticSink.append
    def trace_append(self,record):
        start=time.perf_counter();cpu=time.thread_time()
        try:return original_append(self,record)
        finally:timing_trace.append({'type':record['record_type'],'state':record.get('state'),
                                    'wall':time.perf_counter()-start,'cpu':time.thread_time()-cpu})
    RuntimeDiagnosticSink.append=trace_append
    prepare_original=jobs._prepare
    def trace_prepare(*args,**kwargs):
        start=time.perf_counter();cpu=time.thread_time()
        try:return prepare_original(*args,**kwargs)
        finally:timing_trace.append({'type':'PREPARE','wall':time.perf_counter()-start,'cpu':time.thread_time()-cpu})
    jobs._prepare=trace_prepare
if '--profile-worker' in sys.argv:
    prepare_original=jobs._prepare
    def profile_prepare(*args,**kwargs):
        import cProfile,pstats
        profiler=cProfile.Profile();profiler.enable()
        try:return prepare_original(*args,**kwargs)
        finally:
            profiler.disable()
            with (OUT/'material-worker-profile.txt').open('w') as stream:pstats.Stats(profiler,stream=stream).sort_stats('cumtime').print_stats(40)
    jobs._prepare=profile_prepare
durations=[];original=jobs.BC_OT_generate.modal
profile_sample=0
if '--profile' in sys.argv:
    import cProfile,pstats
    main_profile=cProfile.Profile()
def measured(self,context,event):
    start=time.perf_counter();stage=self._task.snapshot()['stage']
    if '--profile' in sys.argv and profile_sample>0:main_profile.enable()
    try:return original(self,context,event)
    finally:
        if '--profile' in sys.argv and profile_sample>0:main_profile.disable()
        if event.type=='TIMER':durations.append((stage,time.perf_counter()-start))
jobs.BC_OT_generate.modal=measured
building_creator.register()
scene=next(s for s in bpy.data.scenes if s.get('bc_environment_document'))
city=load_city(scene)
if len(city.data['placements'])>3:
    bid=next(did for did in city.data['designs'] if load_blueprint(did).parameters.get('building.style')=='TOKYO_SHOWA')
else:
    bid=max(city.data['designs'],key=lambda did:len(load_plan(did).components))
pid,p=min(((pid,p) for pid,p in city.data['placements'].items() if p['design_id']==bid),key=lambda item:tuple(item[1]['position']))
def drain():
    while runtime._inspection is not None or runtime._pending or runtime._pending_cities or runtime._pending_environments:runtime.inspect_pending()
rows=[];cold=None
def journey():
    global scene,profile_sample,cold
    runtime.lifecycle();drain();source=source_scene(bid);bpy.context.window.scene=source
    synchronize(source.bc_settings,load_blueprint(bid))
    root=next(o for o in source.objects if o.get('bc_building_id')==bid and o.get('bc_semantic')=='BUILDING.MASSING')
    source.view_layers[0].objects.active=root;root.select_set(True)
    bpy.context.preferences.edit.use_global_undo=True;bpy.ops.ed.undo_push(message='Material baseline')
    env_before=scene.get('bc_environment_plan');city_before=scene.get('bc_city_document')
    run.ready()
    for i in range(run.count+1):
        run.probe.reset()
        profile_sample=i
        source=source_scene(bid);bpy.context.window.scene=source
        synchronize(source.bc_settings,load_blueprint(bid));source.bc_settings.color=(.35+i*.01,.48,.51,1)
        before=load_blueprint(bid).hash;old_plan=load_plan(bid)
        durations.clear();start=time.perf_counter()
        assert bpy.ops.building_creator.generate(new_building=False)=={'RUNNING_MODAL'}
        durations.append(('INVOKE',time.perf_counter()-start))
        task=next(iter(jobs._active))._task # Pure task data survives native operator disposal.
        while jobs._active:yield
        elapsed=time.perf_counter()-start
        assert load_blueprint(bid).hash!=before,(source.bc_settings.last_message,runtime.monitor.recent(),bpy.context.scene.name)
        new_plan=load_plan(bid)
        def shapes(plan):return {c.component_id:{k:v for k,v in c.payload['geometry'].items() if k!='appearance'} for c in plan.components}
        assert shapes(old_plan)==shapes(new_plan),'Material edit regenerated different geometry'
        assert scene.get('bc_environment_plan')==env_before and scene.get('bc_city_document')==city_before
        batches=list(durations)
        thumbnail_jobs.cancel_all() # Rendering is reported separately, outside material-apply latency.
        after=load_blueprint(bid).hash
        start=time.perf_counter();bpy.ops.ed.undo();drain();undo=time.perf_counter()-start
        assert load_blueprint(bid).hash==before
        start=time.perf_counter();bpy.ops.ed.redo();drain();redo=time.perf_counter()-start
        assert load_blueprint(bid).hash==after
        scene=next(s for s in bpy.data.scenes if s.get('bc_environment_document'))
        row={'apply':elapsed,'undo':undo,'redo':redo,'batches':batches,'component_count':len(new_plan.components),
             'phases':task.snapshot()['timings']}
        row['active_calls']=run.probe.snapshot()
        run.checkpoint(i,row)
        if i==0:cold=row
        else:rows.append(row)
        print('MATERIAL_SAMPLE',i,elapsed,undo,redo,max(t for _,t in batches),len(new_plan.components),flush=True);yield
    run.write(rows,cold,{'buildings':len(load_city(scene).data['placements']),'target_design_components':len(load_plan(bid).components),
                         'target_design_id':bid,'target_style':load_blueprint(bid).parameters.get('building.style'),
                         'selection':'Showa house in scale fixtures; most components in three-building starter',
                         'diagnostic_io_trace':timing_trace})
    if '--profile' in sys.argv:
        with run.path.with_suffix('.main-profile.txt').open('w') as stream:pstats.Stats(main_profile,stream=stream).sort_stats('cumtime').print_stats(55)
steps=journey();deadline=time.monotonic()+600
def tick():
    try:
        if time.monotonic()>deadline:raise TimeoutError('Material timing timeout')
        next(steps);return .008
    except StopIteration:os._exit(0)
    except Exception:
        if '--profile' in sys.argv:
            with run.path.with_suffix('.main-profile.txt').open('w') as stream:pstats.Stats(main_profile,stream=stream).sort_stats('cumtime').print_stats(55)
        run.path.with_suffix('.error.txt').write_text(traceback.format_exc());print(traceback.format_exc(),flush=True);os._exit(1)
bpy.app.timers.register(tick,first_interval=1.)
