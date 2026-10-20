"""Render isolated authored design samples, without touching an open user scene.

blender --background --factory-startup --python design_gallery.py -- OUTPUT_DIR
"""
from pathlib import Path
import sys
import math
import json
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
import bpy
from mathutils import Vector
import building_creator
from building_creator.blender import runtime
from building_creator.profiles.authoring import create_blueprint
from building_creator.generators.geometry import box

OUTPUT=Path(sys.argv[sys.argv.index('--')+1])
if not OUTPUT.is_absolute():
    OUTPUT=ROOT/OUTPUT
OUTPUT.mkdir(parents=True,exist_ok=True)
building_creator.register()


def presentation(scene,camera_location,target,scale):
    bpy.context.window.scene=scene
    scene.render.engine='CYCLES'
    scene.cycles.samples=32
    scene.cycles.use_denoising=True
    scene.cycles.transparent_max_bounces=16
    scene.render.resolution_x=1100; scene.render.resolution_y=780; scene.render.resolution_percentage=100
    scene.world=bpy.data.worlds.new('Gallery sky')
    scene.world.use_nodes=True
    background=next(n for n in scene.world.node_tree.nodes if n.type=='BACKGROUND')
    background.inputs['Color'].default_value=(.65,.73,.8,1)
    background.inputs['Strength'].default_value=.5
    camera=bpy.data.cameras.new('Gallery camera'); obj=bpy.data.objects.new('Gallery camera',camera)
    scene.collection.objects.link(obj); obj.location=camera_location
    obj.rotation_euler=(Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()
    camera.type='ORTHO'; camera.ortho_scale=scale; scene.camera=obj
    light=bpy.data.lights.new('Gallery sun','SUN'); light.energy=2.0; light.angle=.25
    lamp=bpy.data.objects.new('Gallery sun',light); scene.collection.objects.link(lamp)
    lamp.rotation_euler=(.48,-.5,-.45)
    ground=bpy.data.meshes.new('Gallery ground')
    ground.from_pydata([(-80,-80,-.025),(80,-80,-.025),(80,80,-.025),(-80,80,-.025)],[],[(0,1,2,3)])
    obj=bpy.data.objects.new('Gallery ground',ground); scene.collection.objects.link(obj)
    material=bpy.data.materials.new('Warm grey ground'); material.use_nodes=True
    shader=next(n for n in material.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
    shader.inputs['Base Color'].default_value=(.32,.35,.32,1)
    shader.inputs['Roughness'].default_value=.9
    ground.materials.append(material)
    scene.view_settings.view_transform='Standard'
    scene.render.image_settings.file_format='PNG'
    return scene.camera


def render(scene,name):
    scene.render.filepath=str(OUTPUT/(name+'.png'))
    bpy.ops.render.render(write_still=True)


for profile in ('APARTMENT','HOUSE','FACTORY','TRADITIONAL'):
    scene=bpy.data.scenes.new('Entrance '+profile)
    bpy.context.window.scene=scene
    source=create_blueprint(profile,parameters={
        'site.width':8,'site.depth':6,'building.floor_count':1,'facade.bays':1,
        'building.floor_height':5.4 if profile=='FACTORY' else 3.2,
        'vegetation.count':0,'roof.design':'MINIMAL','entrance.canopy':False,
        'material.color':[.56,.58,.52,1],'material.frame_color':[.08,.11,.12,1],
        'balcony.enabled':False,'aging.strength':.05,'door.design':'PROFILE'})
    with runtime.MutationGuard():
        bp,plan,_=runtime.service(scene).generate(source)
    door=next(c for c in bp.to_dict()['components'].values() if c['component_type']=='OPENING')
    z=door['transform']['position'][2]
    presentation(scene,(4,-11,z+2),(0,-3,z),7.8 if profile=='FACTORY' else 4.5)
    render(scene,'entrance-'+profile.lower())

scene=bpy.data.scenes.new('Painterly planting samples'); bpy.context.window.scene=scene
source=create_blueprint(parameters={'vegetation.count':10,'vegetation.style':'PAINTERLY',
                                   'vegetation.palette':'CITY','vegetation.wind':.06})
def gallery(d):
    d['parameters']['authoring.mode']='EXACT'
    plants=[c for c in d['components'].values() if c['component_type']=='VEGETATION'][:5]
    footprint=next(c for c in d['components'].values() if c['component_type']=='FOOTPRINT')
    for i,c in enumerate(plants):
        c['parameters'].update(plant_kind='TREE' if i<3 else ('SHRUB' if i==3 else 'GRASS'),variant=i%3)
        c['semantic']='VEGETATION.'+c['parameters']['plant_kind']
        c['transform'].update(position=[(i-1)*3.2 if i<3 else (i-3.5)*3.2,-3 if i>=3 else 0,0],
                              scale=[1,1,1],rotation_quaternion=[1,0,0,0])
    d['components']={c['component_id']:c for c in [footprint,*plants]}
    d['asset_bindings']={}
source=source.edited(gallery)
with runtime.MutationGuard():
    bp,plan,_=runtime.service(scene).generate(source)
camera=presentation(scene,(5,-13,7),(0,-.5,1.8),12.4)
render(scene,'painterly-front')
camera.location=(-7,10,6)
camera.rotation_euler=(Vector((0,-.5,1.8))-camera.location).to_track_quat('-Z','Y').to_euler()
render(scene,'painterly-reverse')
bpy.ops.wm.save_as_mainfile(filepath=str(OUTPUT/'design-gallery.blend'))
(OUTPUT/'manifest.json').write_text(json.dumps({'blender':bpy.app.version_string,
    'samples':['APARTMENT','HOUSE','FACTORY','TRADITIONAL','PAINTERLY'],
    'foliage_vertices':sum(len(c.payload['geometry'].get('vertices',[])) for c in plan.components),
    'live_wind':True,'editable_bevels':True},indent=2),encoding='utf-8')
building_creator.unregister()
