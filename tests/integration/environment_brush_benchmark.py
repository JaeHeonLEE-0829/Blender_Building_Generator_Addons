"""20 isolated native height edits; report main-thread batches separately."""
from pathlib import Path
import sys,os,time,json,traceback
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'src'))
sys.path.insert(0,str(Path(__file__).resolve().parent))
import bpy,building_creator
from building_creator.blender import runtime
from building_creator.operators import environment as operations
from building_creator.blender.adapters.environment import load_environment
from building_creator.blender.environment_runtime import generator
OUT=ROOT/'.local/environment-v1';NAME='BC Environment Hillside Acceptance'
from performance_support import Run
label=sys.argv[sys.argv.index('--output')+1] if '--output' in sys.argv else 'brush'
run=Run(label,quick='--quick' in sys.argv)
durations=[];original=operations.BC_OT_environment.modal
def measured(self,context,event):
    start=time.perf_counter()
    try:return original(self,context,event)
    finally:
        if event.type=='TIMER':durations.append(time.perf_counter()-start)
operations.BC_OT_environment.modal=measured
building_creator.register()
NAME=next(s.name for s in bpy.data.scenes if s.get('bc_environment_document'))
bpy.context.window.scene=bpy.data.scenes[NAME]
def drain():
    while runtime._inspection is not None or runtime._pending or runtime._pending_cities or runtime._pending_environments:runtime.inspect_pending()
def state():
    s=bpy.data.scenes[NAME];return s.get('bc_environment_document'),s.get('bc_environment_plan'),s.get('bc_city_document')
rows=[];cold=None
def journey():
    global cold
    runtime.lifecycle();drain();bpy.context.preferences.edit.use_global_undo=True;bpy.ops.ed.undo_push(message='Brush timing baseline')
    run.ready()
    for i in range(run.count+1):
        run.probe.reset()
        scene=bpy.data.scenes[NAME];scene.cursor.location=(0,25,0);scene.bc_environment.radius=10;scene.bc_environment.amount=.1 if i%2 else -.1
        before=state();durations.clear();start=time.perf_counter()
        assert bpy.ops.building_creator.environment(action='HEIGHT')=={'RUNNING_MODAL'}
        durations.append(time.perf_counter()-start)
        while operations._active:yield
        elapsed=time.perf_counter()-start;after=state();assert after!=before,scene.bc_environment.message
        batches=list(durations);work=dict(generator(load_environment(scene).building_id).metrics)
        start=time.perf_counter();bpy.ops.ed.undo();drain();undo=time.perf_counter()-start;assert state()==before
        start=time.perf_counter();bpy.ops.ed.redo();drain();redo=time.perf_counter()-start;assert state()==after
        row={'brush':elapsed,'undo':undo,'redo':redo,'batches':batches,'work':work}
        row['active_calls']=run.probe.snapshot()
        run.checkpoint(i,row)
        if i==0:cold=row
        else:rows.append(row)
        print('BRUSH_SAMPLE',i,elapsed,undo,redo,max(batches),flush=True);yield
    from building_creator.blender.adapters.city import load_city
    run.write(rows,cold,{'radius_m':10,'buildings':len(load_city(bpy.data.scenes[NAME]).data['placements'])})
steps=journey();deadline=time.monotonic()+900
def tick():
    try:
        if time.monotonic()>deadline:raise TimeoutError('Brush timing timeout')
        next(steps);return .008
    except StopIteration:os._exit(0)
    except Exception:
        run.path.with_suffix('.error.txt').write_text(traceback.format_exc());print(traceback.format_exc(),flush=True);os._exit(1)
bpy.app.timers.register(tick,first_interval=1.)
