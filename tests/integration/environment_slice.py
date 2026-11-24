"""Continuous isolated acceptance scene. Arguments after --: output directory."""
from pathlib import Path
import sys, json, time, math
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'src'))
import bpy
from mathutils import Vector
import building_creator
from building_creator.blender import runtime
from building_creator.operators.environment import _previews
from building_creator.generators.environment import hillside
from building_creator.blender.adapters.environment import load_environment, load_environment_plan
from building_creator.blender.adapters.city import load_city

OUT = (ROOT/Path(sys.argv[sys.argv.index('--')+1])).resolve() if '--' in sys.argv else ROOT/'.local/environment-v1'
OUT.mkdir(parents=True, exist_ok=True)
building_creator.register()
scene = bpy.data.scenes.new('BC Environment Hillside Acceptance')
bpy.context.window.scene = scene
scene.bc_environment.start = 'HILLSIDE'
_previews[scene.as_pointer()] = {'document': hillside()}
start = time.perf_counter()
result = bpy.ops.building_creator.environment(action='APPLY')
assert result == {'FINISHED'}, scene.bc_environment.message
city = load_city(scene); env = load_environment(scene)
assert len(city.data['placements']) == 3 and len(env.data['sites']) == 3
report = {'generation_seconds': time.perf_counter()-start, 'environment_hash':env.hash,
          'placements': len(city.data['placements']), 'scene_objects':len(scene.objects)}
pid = next(iter(city.data['placements']))
p = city.data['placements'][pid]
z = p['position'][2]
start = time.perf_counter()
assert bpy.ops.building_creator.city_change(action='MOVE',placement_id=pid,position=(p['position'][0]-2,p['position'][1]+3,99),yaw=.05)=={'FINISHED'}
report['move_seconds'] = time.perf_counter()-start
city = load_city(scene)
assert city.data['placements'][pid]['position'][2] == z
scene.cursor.location = (0,25,0)
start = time.perf_counter()
assert bpy.ops.building_creator.environment(action='HEIGHT')=={'FINISHED'}
report['brush_seconds'] = time.perf_counter()-start
protected = load_environment(scene).data['sites']
assert all(s['height'] == env.data['sites'][sid]['height'] for sid,s in protected.items())
scene.bc_environment.road_width = 30
assert bpy.ops.building_creator.environment(action='ROAD') == {'CANCELLED'}
assert load_environment(scene).data['sites'] == protected
report['road_conflict_blocked'] = True
scene.bc_environment.road_width = 6
world = bpy.data.worlds.new('Acceptance daylight'); world.use_nodes=True; scene.world=world
background = next(n for n in world.node_tree.nodes if n.type=='BACKGROUND')
background.inputs['Color'].default_value=(.63,.75,.9,1); background.inputs['Strength'].default_value=.5
data=bpy.data.lights.new('Acceptance sun','SUN'); data.energy=2.; data.angle=.12
sun=bpy.data.objects.new('Acceptance sun',data); scene.collection.objects.link(sun); sun.rotation_euler=(.45,-.5,-.6)
data=bpy.data.cameras.new('Acceptance camera'); data.type='ORTHO'; data.ortho_scale=105
camera=bpy.data.objects.new('Acceptance camera',data); scene.collection.objects.link(camera); scene.camera=camera
camera.location=(68,-88,65); target=Vector((0,5,3))
camera.rotation_euler=(target-camera.location).to_track_quat('-Z','Y').to_euler()
scene.render.engine='CYCLES'; scene.cycles.samples=16; scene.cycles.use_denoising=True
scene.render.resolution_x=1280; scene.render.resolution_y=800; scene.render.resolution_percentage=100
scene.render.image_settings.file_format='PNG'; scene.render.filepath=str(OUT/'hillside-initial.png')
bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'hillside-acceptance.blend'))
report['saved_environment_hash']=load_environment(scene).hash
(OUT/'hillside-initial.json').write_text(json.dumps(report,indent=2),encoding='utf8')
start=time.perf_counter(); bpy.ops.render.render(write_still=True)
report['render_seconds']=time.perf_counter()-start
(OUT/'hillside-initial.json').write_text(json.dumps(report,indent=2),encoding='utf8')
print(json.dumps(report),flush=True)
building_creator.unregister()
