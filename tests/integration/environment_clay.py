"""Grey structural comparison in a separate process; foliage hidden explicitly."""
from pathlib import Path
import sys,json,time
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'src'))
import bpy,building_creator
from mathutils import Vector
from building_creator.blender.adapters.environment import load_environment_plan
building_creator.register()
scene=next(s for s in bpy.data.scenes if s.get('bc_environment_document'));bpy.context.window.scene=scene
plan=load_environment_plan(scene)
hidden=[]
for obj in scene.objects:
    cid=obj.get('bc_environment_component')
    if cid and plan.by_id[cid].payload['geometry']['kind']=='ENV_SCATTER':obj.hide_render=True;hidden.append(cid)
gray=bpy.data.materials.new('Structural grey comparison');gray.use_nodes=True
shader=next(n for n in gray.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
shader.inputs['Base Color'].default_value=(.42,.42,.42,1);shader.inputs['Roughness'].default_value=.8
scene.view_layers[0].material_override=gray
scene.use_nodes=False;scene.render.engine='BLENDER_EEVEE'
bpy.ops.building_creator.scene_look(preset='DAY')
if not scene.camera:
    data=bpy.data.cameras.new('Grey comparison');data.type='ORTHO';data.ortho_scale=105
    camera=bpy.data.objects.new('Grey comparison',data);scene.collection.objects.link(camera);scene.camera=camera
    camera.location=(68,-88,65);camera.rotation_euler=(Vector((0,5,3))-camera.location).to_track_quat('-Z','Y').to_euler()
scene.render.resolution_x=1280;scene.render.resolution_y=800
out=ROOT/sys.argv[sys.argv.index('--')+1];out.parent.mkdir(parents=True,exist_ok=True)
scene.render.filepath=str(out);bpy.ops.render.render(write_still=True)
print('CLAY_COMPARISON',json.dumps({'foliage_hidden':True,'scatter_components':len(hidden),'gray':[.42,.42,.42,1],'compositor':False}),flush=True)
building_creator.unregister()
