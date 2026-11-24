"""Render shipping start cards from actual recipes in a disposable Blender."""
from pathlib import Path
import sys,json,hashlib
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'src'))
import bpy,building_creator
from building_creator.generators.environment import hillside
from building_creator.blender.adapters.environment import EnvironmentAdapter
from building_creator.application.services.environment import EnvironmentService
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.blender import runtime
OUT=ROOT/'src/building_creator/resources/environments';OUT.mkdir(parents=True,exist_ok=True)
building_creator.register();scene=bpy.data.scenes['BC Environment Hillside Acceptance'];bpy.context.window.scene=scene
scene.render.engine='BLENDER_EEVEE';scene.render.resolution_x=640;scene.render.resolution_y=480
scene.render.filepath=str(OUT/'HILLSIDE.png');bpy.ops.render.render(write_still=True)
single=bpy.data.scenes.new('Single residential card');bpy.context.window.scene=single
single.world=scene.world;single.camera=scene.camera
single.collection.objects.link(scene.camera)
for obj in scene.objects:
    if obj.type=='LIGHT' and obj.get('bc_scene_look_id'):single.collection.objects.link(obj)
doc=hillside()
with runtime.MutationGuard():
    for _ in EnvironmentService(EnvironmentAdapter(single),Diagnostics()).execute_steps(None,doc):pass
single.render.engine='BLENDER_EEVEE';single.render.resolution_x=640;single.render.resolution_y=480
single.render.image_settings.file_format='PNG';single.render.filepath=str(OUT/'SINGLE.png');bpy.ops.render.render(write_still=True)
(OUT/'provenance.json').write_text(json.dumps({'recipe':'hillside','size_m':100,'seed':42,'renderer':bpy.app.version_string,
    'images':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in OUT.glob('*.png')}},indent=2))
building_creator.unregister()
