"""Render the actual archived generator and shader, not a recreated approximation."""
from pathlib import Path
import sys, json, hashlib
args=sys.argv[sys.argv.index('--')+1:]
SOURCE,OUT,STYLE=Path(args[0]).resolve(),Path(args[1]).resolve(),args[2]
import importlib.util
spec=importlib.util.spec_from_file_location('building_creator',SOURCE/'__init__.py',submodule_search_locations=[str(SOURCE)])
module=importlib.util.module_from_spec(spec);sys.modules['building_creator']=module;spec.loader.exec_module(module)
import bpy
from mathutils import Vector
import building_creator
from building_creator.blender.adapters.execution import BlenderExecutionAdapter
from building_creator.generators.vegetation import urban
if STYLE=='PAINTERLY':
    from building_creator.generators.vegetation import painterly
    geometry=painterly.geometry
else: geometry=urban.geometry
scene=bpy.context.scene
for obj in list(scene.objects): bpy.data.objects.remove(obj,do_unlink=True)
adapter=BlenderExecutionAdapter(scene)
for index,kind in enumerate(('TREE','SHRUB','GRASS')):
    import inspect
    kwargs={'variant':0,'quality':'STANDARD'}
    if 'planters' in inspect.signature(geometry).parameters:kwargs['planters']=True
    g=geometry(kind,**kwargs)
    mesh=bpy.data.meshes.new(kind); mesh.from_pydata(g['vertices'],[],g['faces']);mesh.update()
    for role in g['materials']:mesh.materials.append(adapter.material(role,{'material.foliage_palette':'GARDEN'}))
    for face,mi in zip(mesh.polygons,g['face_materials']): face.material_index=mi
    if 'smooth_faces' in g:
        for f,s in zip(mesh.polygons,g['smooth_faces']):f.use_smooth=s
    if 'corner_uvs' in g:
        uv=mesh.uv_layers.new()
        for face,values in zip(mesh.polygons,g['corner_uvs']):
            for li,v in zip(face.loop_indices,values):uv.data[li].uv=v
    if 'corner_normals' in g:mesh.normals_split_custom_set([v for face in g['corner_normals'] for v in face])
    obj=bpy.data.objects.new(kind,mesh);scene.collection.objects.link(obj);obj.location.x=index*3.5
mesh=bpy.data.meshes.new('Baseline ground');mesh.from_pydata([(-30,-30,0),(30,-30,0),(30,30,0),(-30,30,0)],[],[(0,1,2,3)])
obj=bpy.data.objects.new('Baseline ground',mesh);scene.collection.objects.link(obj)
world=bpy.data.worlds.new('Baseline daylight');world.use_nodes=True;scene.world=world
bg=next(n for n in world.node_tree.nodes if n.type=='BACKGROUND');bg.inputs['Color'].default_value=(.65,.75,.85,1);bg.inputs['Strength'].default_value=.6
ld=bpy.data.lights.new('Baseline sun','SUN');ld.energy=2.;ld.angle=.15
sun=bpy.data.objects.new('Baseline sun',ld);scene.collection.objects.link(sun);sun.rotation_euler=(.4,-.4,-.6)
cd=bpy.data.cameras.new('Baseline camera');cd.type='ORTHO';cd.ortho_scale=12
cam=bpy.data.objects.new('Baseline camera',cd);scene.collection.objects.link(cam);scene.camera=cam
cam.location=(10,-17,10);cam.rotation_euler=(Vector((3.5,0,1.4))-cam.location).to_track_quat('-Z','Y').to_euler()
scene.render.engine='CYCLES';scene.cycles.samples=16;scene.cycles.use_denoising=True
scene.render.resolution_x=1000;scene.render.resolution_y=600;scene.render.resolution_percentage=100
scene.render.image_settings.file_format='PNG';scene.render.filepath=str(OUT)+'.png'
files={str(p.relative_to(SOURCE)):hashlib.sha256(p.read_bytes()).hexdigest() for p in SOURCE.rglob('*.py')}
Path(str(OUT)+'.json').write_text(json.dumps({'source':str(SOURCE),'version':building_creator.bl_info['version'],
    'style':STYLE,'variant':0,'quality':'STANDARD','palette':'GARDEN','source_sha256':files},indent=2),encoding='utf8')
bpy.ops.wm.save_as_mainfile(filepath=str(OUT)+'.blend')
bpy.ops.render.render(write_still=True)
