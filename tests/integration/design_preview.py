"""Generate isolated visual QA artifacts; does not operate on the user's scene."""
from pathlib import Path
import json
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
import bpy
from mathutils import Vector
import building_creator
from building_creator.blender import runtime
from building_creator.blender.property_groups.settings import synchronize
from building_creator.profiles.authoring import create_blueprint

output=Path(sys.argv[sys.argv.index('--')+1]); output.mkdir(parents=True,exist_ok=True)
building_creator.register()
scene=bpy.context.scene
for obj in list(scene.objects):
    bpy.data.objects.remove(obj,do_unlink=True)
start=time.monotonic()
with runtime.MutationGuard():
    bp,plan,receipt=runtime.service(scene).generate(create_blueprint(parameters={
        'building.floor_count':3,'vegetation.count':10,'material.color':[.68,.66,.57,1],
        'material.frame_color':[.09,.14,.16,1],'aging.strength':.08}))
synchronize(scene.bc_settings,bp)
report={'generation_seconds':time.monotonic()-start,'components':len(plan.components),
        'vertices':sum(len(c.payload['geometry'].get('vertices',[])) for c in plan.components)}
ground=bpy.data.meshes.new('QA ground')
ground.from_pydata([(-70,-70,-.03),(70,-70,-.03),(70,70,-.03),(-70,70,-.03)],[],[(0,1,2,3)])
obj=bpy.data.objects.new('QA ground',ground); scene.collection.objects.link(obj)
mat=bpy.data.materials.new('QA ground'); mat.diffuse_color=(.15,.19,.21,1); mat.use_nodes=True
next(n for n in mat.node_tree.nodes if n.type=='BSDF_PRINCIPLED').inputs['Base Color'].default_value=(.15,.19,.21,1)
ground.materials.append(mat)
world=bpy.data.worlds.new('QA daylight'); world.use_nodes=True
next(n for n in world.node_tree.nodes if n.type=='BACKGROUND').inputs[0].default_value=(.65,.76,.88,1)
next(n for n in world.node_tree.nodes if n.type=='BACKGROUND').inputs[1].default_value=.65
scene.world=world
sun=bpy.data.lights.new('QA sun','SUN'); sun.energy=2.5; sun.angle=.12
light=bpy.data.objects.new('QA sun',sun); scene.collection.objects.link(light)
light.rotation_euler=(.45,-.4,-.65)
area=bpy.data.lights.new('QA softbox','AREA'); area.energy=2000; area.shape='DISK'; area.size=15
light=bpy.data.objects.new('QA softbox',area); scene.collection.objects.link(light); light.location=(-8,-12,18)
light.rotation_euler=(Vector((0,0,4))-light.location).to_track_quat('-Z','Y').to_euler()
camera=bpy.data.cameras.new('QA camera'); camera.type='ORTHO'; camera.ortho_scale=31
obj=bpy.data.objects.new('QA camera',camera); scene.collection.objects.link(obj); scene.camera=obj
obj.location=(25,-32,25); obj.rotation_euler=(Vector((0,0,4))-obj.location).to_track_quat('-Z','Y').to_euler()
scene.render.engine='CYCLES'; scene.cycles.samples=32; scene.cycles.use_denoising=True
scene.render.resolution_x=1400; scene.render.resolution_y=1100; scene.render.resolution_percentage=100
scene.render.image_settings.file_format='PNG'
scene.render.filepath=str(output/'urban-apartment.png')
bpy.ops.render.render(write_still=True)
obj.location=(20,-25,25); obj.rotation_euler=(Vector((0,0,9))-obj.location).to_track_quat('-Z','Y').to_euler()
camera.ortho_scale=23
scene.render.filepath=str(output/'rooftop.png')
bpy.ops.render.render(write_still=True)
plants=[o for o in scene.objects if o.get('bc_semantic')=='VEGETATION.TREE']
tree=min(plants,key=lambda o:o.location.y)
target=tree.location+Vector((0,0,1.7))
obj.location=target+Vector((7,-10,6))
obj.rotation_euler=(target-obj.location).to_track_quat('-Z','Y').to_euler(); camera.ortho_scale=7
scene.render.filepath=str(output/'landscape.png')
bpy.ops.render.render(write_still=True)
(output/'result.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
obj.location=(25,-32,25); obj.rotation_euler=(Vector((0,0,4))-obj.location).to_track_quat('-Z','Y').to_euler(); camera.ortho_scale=31
bpy.ops.wm.save_as_mainfile(filepath=str(output/'urban-apartment.blend'))
print(json.dumps(report),flush=True)
