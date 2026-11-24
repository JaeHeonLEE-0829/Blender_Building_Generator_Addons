"""Measure native Blender Undo plus targeted reconciliation on the saved slice."""
from pathlib import Path
import sys,time,json,statistics,cProfile,pstats
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'src'))
import bpy,building_creator
from building_creator.blender import runtime
from building_creator.blender.adapters.city import load_city
from building_creator.blender.adapters.environment import load_environment
from building_creator.blender.environment_runtime import generator
building_creator.register()
bpy.context.preferences.edit.use_global_undo=True
NAME='BC Environment Hillside Acceptance'
bpy.context.window.scene=bpy.data.scenes[NAME]
def drain():
    count=0
    while runtime._inspection is not None or runtime._pending or runtime._pending_cities or runtime._pending_environments:
        runtime.inspect_pending();count+=1
        if count>10000:raise RuntimeError('Inspection did not finish')
def state():
    scene=bpy.data.scenes[NAME]
    return (scene.get('bc_city_document'),scene.get('bc_environment_document'),scene.get('bc_environment_plan'))
runtime.lifecycle();drain()
bpy.ops.ed.undo_push(message='Hillside baseline')
rows=[]
for i in range(1 if '--profile' in sys.argv else 20):
    scene=bpy.data.scenes[NAME];city=load_city(scene);pid=next(iter(city.data['placements']));p=city.data['placements'][pid]
    before=state();start=time.perf_counter()
    assert bpy.ops.building_creator.city_change(action='MOVE',placement_id=pid,
        position=(p['position'][0]+(.25 if i%2 else -.25),p['position'][1],p['position'][2]),yaw=p['yaw'])=={'FINISHED'}
    move=time.perf_counter()-start;after=state()
    metrics=dict(generator(load_environment(scene).building_id).metrics)
    bpy.ops.ed.undo_push(message='Hillside move')
    profiler=cProfile.Profile()
    if '--profile' in sys.argv:profiler.enable()
    start=time.perf_counter();assert bpy.ops.ed.undo()=={'FINISHED'}
    native=time.perf_counter()-start
    print('PENDING_AFTER_UNDO',runtime._pending,len(runtime._pending_environments.get(NAME,set()) or []),flush=True)
    scope=dict(runtime.last_restore_scope);drain();undo=time.perf_counter()-start
    if '--profile' in sys.argv:
        profiler.disable()
        with (ROOT/'.local/environment-v1/undo-profile.txt').open('w') as stream:pstats.Stats(profiler,stream=stream).sort_stats('cumtime').print_stats(50)
    assert state()==before,'Undo documents differ'
    assert not scope['full'] and scope['buildings']==0,scope
    assert not any(o.get('bc_city_preview') for o in bpy.data.objects)
    start=time.perf_counter();assert bpy.ops.ed.redo()=={'FINISHED'}
    drain();redo=time.perf_counter()-start
    assert state()==after,'Redo documents differ'
    rows.append(dict(move=move,undo=undo,redo=redo,native_undo=native,scope=scope,metrics=metrics))
    print('UNDO_SAMPLE',i,move,undo,redo,flush=True)
result={'blender':bpy.app.version_string,'scale':'100m / 3 buildings / saved slice',
        'samples':rows,'p95':{key:sorted(r[key] for r in rows)[int((len(rows)-1)*.95)] for key in ('move','undo','redo')}}
(ROOT/'.local/environment-v1/undo-metrics.json').write_text(json.dumps(result,indent=2))
print(json.dumps(result['p95']),flush=True)
building_creator.unregister()
