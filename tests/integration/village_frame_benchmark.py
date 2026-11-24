"""Native 20-sample rigid-frame timing on a saved, private two-village scene.

This is the six-building foundation fixture, not a facility-complete F3 or M.
"""
from pathlib import Path
import sys,time,os,traceback
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'));sys.path.insert(0,str(Path(__file__).parent))
import bpy,building_creator
from building_creator.blender import runtime
from building_creator.blender.adapters.environment import load_environment
from building_creator.blender.adapters.city import load_city
from building_creator.blender.environment_runtime import generator
from building_creator.operators import village as operations
from performance_support import Run

run=Run('village-frame-6',quick='--quick' in sys.argv)
durations=[];original=operations.BC_OT_village.modal
def measured(self,context,event):
    start=time.perf_counter()
    try:return original(self,context,event)
    finally:
        if event.type=='TIMER':durations.append(time.perf_counter()-start)
operations.BC_OT_village.modal=measured
building_creator.register()
NAME=next(s.name for s in bpy.data.scenes if s.get('bc_environment_document'))
bpy.context.window.scene=bpy.data.scenes[NAME]
def scene():return bpy.data.scenes[NAME]
def state():return tuple(scene().get(k) for k in ('bc_environment_document','bc_environment_plan','bc_city_document'))
def drain():
    while runtime._inspection is not None or runtime._pending or runtime._pending_cities or runtime._pending_environments:
        runtime.inspect_pending()
def meshes():return {o['bc_environment_component']:o.data.as_pointer() for o in scene().objects if o.get('bc_environment_component')}
rows=[];cold=None
def journey():
    global cold
    runtime.lifecycle();drain()
    bpy.context.preferences.edit.use_global_undo=True;bpy.ops.ed.undo_push(message='Village frame baseline')
    vid=next(v for v,d in load_environment(scene()).data['villages'].items() if d['name']=='마을 A')
    run.ready()
    for i in range(run.count+1):
        run.probe.reset();env=load_environment(scene());city=load_city(scene())
        frame=env.data['frames'][env.data['villages'][vid]['frame_id']]
        before=state();before_meshes=meshes();durations.clear();start=time.perf_counter()
        position=[frame['origin'][0]+(.25 if i%2 else -.25),*frame['origin'][1:]]
        assert bpy.ops.building_creator.village(action='MOVE',village_id=vid,position=position,yaw=frame['yaw']+.005)=={'RUNNING_MODAL'}
        durations.append(time.perf_counter()-start);task=next(iter(operations._active))._task
        while operations._active:yield
        elapsed=time.perf_counter()-start;assert task.snapshot()['state']=='SUCCESS',task.snapshot()
        after=state();assert after!=before;assert before_meshes==meshes()
        work=dict(generator(env.building_id).metrics)
        for key in ('terrain_generated','scatter_generated','shared_buildings_compiled','tile_dependency_queries'):
            assert work[key]==0,(key,work)
        batches=list(durations)
        start=time.perf_counter();assert bpy.ops.ed.undo()=={'FINISHED'};drain();undo=time.perf_counter()-start;assert state()==before
        start=time.perf_counter();assert bpy.ops.ed.redo()=={'FINISHED'};drain();redo=time.perf_counter()-start;assert state()==after
        row={'move':elapsed,'undo':undo,'redo':redo,'batches':batches,'work':work,
             'phases':task.snapshot()['timings'],'active_calls':run.probe.snapshot()}
        if i==0:cold=row
        else:rows.append(row)
        print('VILLAGE_FRAME_SAMPLE',i,elapsed,undo,redo,max(batches),flush=True);yield
    run.write(rows,cold,{'buildings':len(load_city(scene()).data['placements']),'villages':2,
                         'moved_village_buildings':sum(p['owner_id']==vid for p in city.data['placements'].values()),
                         'fixture_contract':'Two-village/six-building foundation; not facility-complete F3/M. No cancellation timing in this driver.'})
steps=journey();deadline=time.monotonic()+600
def tick():
    try:
        if time.monotonic()>deadline:raise TimeoutError('Village frame benchmark timeout')
        next(steps);return .008
    except StopIteration:os._exit(0)
    except Exception:
        error=traceback.format_exc();run.path.with_suffix('.error.txt').write_text(error,encoding='utf8')
        print(error,flush=True);os._exit(1)
bpy.app.timers.register(tick,first_interval=1.)
