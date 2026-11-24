"""Separate GUI Blender: monitored move, cancellation, native Undo/Redo timings."""
from pathlib import Path
import sys,time,json,os,traceback
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'src'))
sys.path.insert(0,str(Path(__file__).resolve().parent))
import bpy,building_creator
from building_creator.blender import runtime
from building_creator.blender.adapters.city import load_city
from building_creator.blender.adapters.environment import load_environment,load_environment_plan
from building_creator.operators import city as operations
NAME='BC Environment Hillside Acceptance';OUT=ROOT/'.local/environment-v1'
from performance_support import Run
label=sys.argv[sys.argv.index('--output')+1] if '--output' in sys.argv else 'move'
profile_invoke='--profile-invoke' in sys.argv
run=Run(label,quick='--quick' in sys.argv,profiled='--profile-worker' in sys.argv or profile_invoke)
invoke_profiles=[]
if '--profile-worker' in sys.argv:
    from building_creator.blender import environment_runtime
    prepare_original=environment_runtime.prepare_linked
    def profile_prepare(*args,**kwargs):
        import cProfile,pstats
        profile=cProfile.Profile();profile.enable()
        try:return prepare_original(*args,**kwargs)
        finally:
            profile.disable()
            with (OUT/'environment-plan-profile.txt').open('w') as stream:pstats.Stats(profile,stream=stream).sort_stats('cumtime').print_stats(45)
    environment_runtime.prepare_linked=profile_prepare
durations=[]
original=operations.BC_OT_city_change.modal
observed=runtime.depsgraph
def observe_updates(scene,graph):
    before=set(runtime._pending)
    observed(scene,graph)
    if runtime._pending-before:
        print('QUEUED_SOURCE',scene.name,[(u.id.name,u.is_updated_geometry,u.is_updated_transform,u.is_updated_shading) for u in graph.updates if isinstance(u.id,bpy.types.Object) and u.id.get('bc_building_id')][:4],flush=True)
runtime.depsgraph=observe_updates
def measured(self,context,event):
    start=time.perf_counter()
    stage=self._task.snapshot()['stage']
    try:return original(self,context,event)
    finally:
        if event.type=='TIMER':
            elapsed=time.perf_counter()-start;durations.append(elapsed)
            if elapsed>.025:print('LONG_SEGMENT',stage,self._task.snapshot()['stage'],elapsed,flush=True)
operations.BC_OT_city_change.modal=measured
building_creator.register()
NAME=next(s.name for s in bpy.data.scenes if s.get('bc_environment_document'))
bpy.context.window.scene=bpy.data.scenes[NAME]
bpy.context.preferences.edit.use_global_undo=True
def state():
    s=bpy.data.scenes[NAME]
    return s.get('bc_city_document'),s.get('bc_environment_document'),s.get('bc_environment_plan')
def drain():
    while runtime._inspection is not None or runtime._pending or runtime._pending_cities or runtime._pending_environments:runtime.inspect_pending()
def placements(scene,document):
    if run.fixed:
        return document.world_placements(load_environment(scene).data['frames'])
    return document.data['placements']
rows=[];cold=None
def journey():
    global cold
    runtime.lifecycle();drain();bpy.ops.ed.undo_push(message='Async baseline')
    run.ready()
    initial=bpy.data.scenes[NAME]
    entries=placements(initial,load_city(initial))
    pid=min(entries,key=lambda key:(sum(v*v for v in entries[key]['position'][:2]),*entries[key]['position'][:2]))
    for i in range(run.count+1):
        run.probe.reset()
        scene=bpy.data.scenes[NAME];document=load_city(scene)
        p=placements(scene,document)[pid]
        before=state();start=time.perf_counter();durations.clear()
        from building_creator.blender import environment_observations as observed_env
        observed_env.metrics.update(read=0,reused=0)
        print('VERIFICATION_CACHE',len(observed_env._verified),flush=True)
        if profile_invoke:
            import cProfile,gc,threading
            profile=cProfile.Profile();collections=[];gc_started={}
            def gc_event(phase,info):
                key=(threading.get_ident(),info['generation'])
                if phase=='start':gc_started[key]=time.perf_counter()
                elif key in gc_started:collections.append({'thread':key[0],'generation':key[1],
                    'seconds':time.perf_counter()-gc_started.pop(key),'collected':info['collected']})
            gc.callbacks.append(gc_event);profile.enable()
        result=bpy.ops.building_creator.city_change(action='MOVE',placement_id=pid,
            position=(p['position'][0]+(.25 if i%2 else -.25),p['position'][1],p['position'][2]),yaw=p['yaw'])
        if profile_invoke:
            profile.disable();gc.callbacks.remove(gc_event)
            profile_path=run.path.with_suffix('.invoke-'+str(i)+'.prof');profile.dump_stats(str(profile_path))
            invoke_profiles.append({'sample':i,'seconds':time.perf_counter()-start,'gc':collections,'profile':str(profile_path)})
        durations.append(time.perf_counter()-start)
        assert result=={'RUNNING_MODAL'},result
        task=next(iter(operations._changing))._task
        while operations._changing:yield
        elapsed=time.perf_counter()-start
        assert operations._change_results[scene.as_pointer()][0]=='SUCCESS',scene.bc_city.message
        after=state();assert before!=after
        if run.fixed:
            actual=placements(scene,load_city(scene))[pid]['position']
            assert abs(actual[0]-(p['position'][0]+(.25 if i%2 else -.25)))<1e-4 and abs(actual[1]-p['position'][1])<1e-4
        print('BEFORE_UNDO',list(runtime._pending),runtime._busy,flush=True)
        batch=list(durations)
        start=time.perf_counter();assert bpy.ops.ed.undo()=={'FINISHED'};drain();undo=time.perf_counter()-start
        assert before==state(),'Undo mismatch'
        start=time.perf_counter();assert bpy.ops.ed.redo()=={'FINISHED'};drain();redo=time.perf_counter()-start
        assert after==state(),'Redo mismatch'
        from building_creator.blender.environment_runtime import generator
        work=dict(generator(env.building_id).metrics) if (env:=load_environment(bpy.data.scenes[NAME])) else {}
        row=dict(move=elapsed,undo=undo,redo=redo,batches=batch,scope=dict(runtime.last_restore_scope),
                 observation=dict(observed_env.metrics),invalidations=list(observed_env.invalidations),work=work,
                 phases=task.snapshot()['timings'])
        row['active_calls']=run.probe.snapshot()
        run.checkpoint(i,row)
        if i==0:cold=row
        else:rows.append(row)
        print('ASYNC_SAMPLE',i,elapsed,undo,redo,max(batch),flush=True)
        if profile_invoke:run.path.with_suffix('.invocations.json').write_text(json.dumps(invoke_profiles,indent=2),encoding='utf8')
        yield
    # Cancel before publish, and during APPLY, through the monitor's actual API.
    cancellation=[]
    for phase in (() if run.fixed else ('PLAN','APPLY')):
        scene=bpy.data.scenes[NAME];document=load_city(scene);p=document.data['placements'][pid];before=state()
        durations.clear();started=time.perf_counter()
        bpy.ops.building_creator.city_change(action='MOVE',placement_id=pid,position=(p['position'][0]+.2,p['position'][1],p['position'][2]),yaw=p['yaw'])
        durations.append(time.perf_counter()-started)
        job=next(iter(operations._changing))
        if phase=='APPLY':
            while operations._changing and job._task.snapshot()['stage']!='APPLY':yield
        requested=time.perf_counter()
        if job in operations._changing:job._task.request_cancel()
        while operations._changing:yield
        restored=time.perf_counter()
        assert state()==before,'Cancel failed '+phase
        cancellation.append({'phase':phase,'batches':list(durations),'request_to_restored':restored-requested,
                             'start_to_request':requested-started})
    document=load_city(bpy.data.scenes[NAME])
    env=load_environment(bpy.data.scenes[NAME]);plan=load_environment_plan(bpy.data.scenes[NAME])
    plants=sum(sum(len(v) for v in c.payload['geometry'].get('groups',{}).values()) for c in plan.components)
    run.write(rows,cold,{'cancellation':cancellation,'buildings':len(document.data['placements']),
                        'plant_instances':plants,'stress_only':len(document.data['placements'])>100,
                        'target_placement':pid,'selection':'Closest to origin; XY tie break, independent of random UUID order'})
steps=journey()
def tick():
    try:next(steps);return .008
    except StopIteration:os._exit(0)
    except Exception:
        error=traceback.format_exc();print(error,flush=True)
        run.path.with_suffix('.error.txt').write_text(error);os._exit(1)
bpy.app.timers.register(tick,first_interval=.5)
