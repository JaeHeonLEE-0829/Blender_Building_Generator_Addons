from pathlib import Path
import sys,json,time,cProfile,pstats
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'src'))
import bpy
import building_creator
from building_creator.blender.adapters.city import load_city
from building_creator.blender.environment_runtime import generator
from building_creator.blender.adapters.environment import load_environment
building_creator.register()
scene=bpy.data.scenes['BC Environment Hillside Acceptance'];bpy.context.window.scene=scene
pid=next(iter(load_city(scene).data['placements']))
data=[]
profile=cProfile.Profile();profile.enable()
for i in range(5):
    p=load_city(scene).data['placements'][pid]
    start=time.perf_counter()
    result=bpy.ops.building_creator.city_change(action='MOVE',placement_id=pid,
        position=(p['position'][0]+(.25 if i%2 else -.25),p['position'][1],p['position'][2]),yaw=p['yaw'])
    data.append({'seconds':time.perf_counter()-start,'result':str(result),'metrics':generator(load_environment(scene).building_id).metrics})
profile.disable();profile.dump_stats(str(ROOT/'.local/environment-v1/move.prof'))
with (ROOT/'.local/environment-v1/move-profile.txt').open('w') as stream:pstats.Stats(profile,stream=stream).sort_stats('cumtime').print_stats(45)
(ROOT/'.local/environment-v1/move-metrics.json').write_text(json.dumps(data,indent=2))
print(data)
building_creator.unregister()
