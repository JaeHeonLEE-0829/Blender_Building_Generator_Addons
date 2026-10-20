"""Render a saved user-scene copy plus six independent surface swatches.

blender --background --factory-startup before.blend --python surface_gallery.py -- OUTPUT
"""
import json
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
import bpy
from mathutils import Vector
import building_creator
from building_creator.blender import runtime
from building_creator.blender.adapters.execution import load_blueprint,load_plan,BlenderExecutionAdapter
from building_creator.operators.design import PRESETS
from building_creator.blender.property_groups.settings import PARAMETERS,synchronize

OUT=Path(sys.argv[sys.argv.index('--')+1]).resolve()
ONLY=set(sys.argv[sys.argv.index('--')+2:])
rendered=[]
OUT.mkdir(parents=True,exist_ok=True)
source=json.loads((OUT/'before.json').read_text(encoding='utf-8'))
building_creator.register()
scene=bpy.data.scenes[source['scene']]
bpy.context.window.scene=scene
bid=source['building_id']
bp=load_blueprint(bid); previous=load_plan(bid)
values={PARAMETERS[key]:value for key,value in PRESETS['SURFACE_BRICK'].items()}
with runtime.MutationGuard():
    bp,plan,receipt=runtime.service(scene).generate(bp.edited(lambda d:d['parameters'].update(values)),previous)
assert runtime.service(scene).health(bp,plan)==[]
synchronize(scene.bc_settings,bp)
bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'candidate.blend'),copy=True)


def setup(scene):
    bpy.context.window.scene=scene
    scene.render.engine='CYCLES'
    scene.cycles.samples=16; scene.cycles.use_denoising=True
    scene.cycles.transparent_max_bounces=20
    scene.render.resolution_x=1100; scene.render.resolution_y=780
    scene.render.resolution_percentage=100; scene.render.image_settings.file_format='PNG'
    scene.world=bpy.data.worlds.new('Surface gallery daylight'); scene.world.use_nodes=True
    bg=next(n for n in scene.world.node_tree.nodes if n.type=='BACKGROUND')
    bg.inputs['Color'].default_value=(.67,.75,.84,1); bg.inputs['Strength'].default_value=.65
    data=bpy.data.lights.new('Surface gallery sun','SUN'); data.energy=2.2; data.angle=.2
    obj=bpy.data.objects.new('Surface gallery sun',data); scene.collection.objects.link(obj)
    obj.rotation_euler=(.5,-.55,-.42)
    data=bpy.data.cameras.new('Surface gallery camera'); data.type='ORTHO'
    camera=bpy.data.objects.new('Surface gallery camera',data); scene.collection.objects.link(camera)
    scene.camera=camera
    mesh=bpy.data.meshes.new('Presentation ground')
    mesh.from_pydata([(-100,-100,-.03),(100,-100,-.03),(100,100,-.03),(-100,100,-.03)],[],[(0,1,2,3)])
    obj=bpy.data.objects.new('Presentation ground',mesh); scene.collection.objects.link(obj)
    mat=bpy.data.materials.new('Neutral ground'); mat.use_nodes=True
    shader=next(n for n in mat.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
    shader.inputs['Base Color'].default_value=(.32,.35,.34,1); shader.inputs['Roughness'].default_value=.95
    mesh.materials.append(mat)
    scene.view_settings.view_transform='Standard'
    return camera


def render(scene,camera,name,position,target,scale):
    if ONLY and name not in ONLY:
        return
    camera.location=position
    camera.rotation_euler=(Vector(target)-camera.location).to_track_quat('-Z','Y').to_euler()
    camera.data.ortho_scale=scale
    scene.render.filepath=str(OUT/(name+'.png'))
    bpy.ops.render.render(write_still=True)
    rendered.append(name+'.png')
    print('RENDERED',name,flush=True)


camera=setup(scene)
render(scene,camera,'01-building',(32,-44,26),(0,0,6.4),36)
render(scene,camera,'02-wall-detail',(6,-15,5.5),(2.25,-5.1,2.3),9)
render(scene,camera,'03-foliage',(20,-14,8),(12.6,0,2.3),10.7)
render(scene,camera,'05-shrubs',(-21,-13,6),(-12.6,0,.7),8.3)

swatches=bpy.data.scenes.new('Surface swatches')
camera=setup(swatches)
adapter=BlenderExecutionAdapter(swatches)
names=('BRICK','PLASTER','CONCRETE','STONE','WOOD','TILE')
colors=((.52,.23,.12,1),(.65,.61,.46,1),(.35,.4,.41,1),(.33,.38,.42,1),(.45,.25,.1,1),(.16,.42,.38,1))
for index,(finish,color) in enumerate(zip(names,colors)):
    x=(index%3-1)*3.4; y=(1-index//3)*3.5-1.5
    mesh=bpy.data.meshes.new(finish)
    mesh.from_pydata([(-1.5,-1.25,0),(1.5,-1.25,0),(1.5,1.25,0),(-1.5,1.25,0)],[],[(0,1,2,3)])
    uv=mesh.uv_layers.new(name='BC Surface')
    for item,point in zip(uv.data,mesh.vertices):
        item.uv=(point.co.x,point.co.y)
    mat=adapter.material('wall',{'material.surface_version':2,'material.wall_texture':finish,
        'material.color':color,'material.texture_width':.6 if finish!='WOOD' else .35,
        'material.texture_height':.24 if finish in ('BRICK','TILE','STONE') else 1.,
        'material.texture_contrast':.8,'material.texture_variation':.3,'material.texture_relief':.012})
    mesh.materials.append(mat)
    obj=bpy.data.objects.new(finish,mesh); swatches.collection.objects.link(obj); obj.location=(x,y,.03)
    text=bpy.data.curves.new(finish+' label','FONT'); text.body=finish; text.align_x='CENTER'; text.size=.24
    label=bpy.data.objects.new(finish+' label',text); swatches.collection.objects.link(label); label.location=(x,y-1.58,.04)
swatches.render.resolution_x=1280; swatches.render.resolution_y=1000
render(swatches,camera,'04-surface-swatches',(0,-.2,20),(0,.1,0),11.2)
(OUT/'candidate-verification.json').write_text(json.dumps({'building_id':bid,'receipt':receipt['outcome'],
    'health':[],'parameters':bp.to_dict()['parameters'],'rendered_files':rendered},indent=2),encoding='utf-8')
building_creator.unregister()
