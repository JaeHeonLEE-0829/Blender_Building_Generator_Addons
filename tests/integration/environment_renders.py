"""Same camera, separate-process expression/day/night and contact evidence."""
from pathlib import Path
import sys,json,time
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'src'))
import bpy,building_creator
from mathutils import Vector
from building_creator.blender.adapters.environment import EnvironmentAdapter,load_environment,load_environment_plan
from building_creator.blender.adapters.city import load_city
from building_creator.application.commands.environment import connect_placement
from building_creator.application.services.environment import EnvironmentService
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.blender.city_catalog import design_shapes
from building_creator.blender import runtime
OUT=ROOT/(sys.argv[sys.argv.index('--')+1] if '--' in sys.argv else '.local/environment-v1/renders');OUT.mkdir(parents=True,exist_ok=True)
building_creator.register();scene=next(s for s in bpy.data.scenes if s.get('bc_environment_document'));bpy.context.window.scene=scene
saved_env=load_environment(scene);saved_city=load_city(scene)
from building_creator.validation.reconciliation import reconcile
assert not reconcile(load_environment_plan(scene),EnvironmentAdapter(scene).bindings(saved_env.building_id))
from building_creator.blender.adapters.scene_look import load_look,SceneLookAdapter
saved_look=load_look(scene)
if saved_look:assert not reconcile(saved_look.plan(),SceneLookAdapter(scene).bindings(saved_look.building_id))
if scene.camera is None:
    data=bpy.data.cameras.new('Acceptance camera');data.type='ORTHO';data.ortho_scale=105
    camera=bpy.data.objects.new('Acceptance camera',data);scene.collection.objects.link(camera);scene.camera=camera
    camera.location=(68,-88,65);camera.rotation_euler=(Vector((0,5,3))-camera.location).to_track_quat('-Z','Y').to_euler()
scene.render.resolution_x=1280;scene.render.resolution_y=800
scene.render.engine='CYCLES';scene.cycles.samples=24
scene.render.threads_mode='FIXED';scene.render.threads=3
scene.use_nodes=False
for o in scene.objects:
    if o.type=='LIGHT' and not o.get('bc_scene_look_id'):o.hide_render=True
report={'compositor':False,'images':[],'reopened_environment_hash':saved_env.hash,'reopened_city_hash':saved_city.hash,'reopened_reconciled':True}
def realize(expression):
    previous=load_environment(scene);env=previous;city=load_city(scene);shapes=design_shapes(scene)
    for pid,p in city.data['placements'].items():
        env,_=connect_placement(env,city,pid,shapes[p['design_id']],p['environment_id'] and env.data['sites'][p['site_id']]['ground_id'])
    def resources(d):
        d.update(expression=expression,resource_version=4)
        for v in d['vegetation'].values():v['resource_version']=4
        for g in d['grounds'].values():
            if g['kind']=='TERRAIN':g['surface_version']=3
    env=env.edited(resources)
    start=time.perf_counter()
    with runtime.MutationGuard():
        for _ in EnvironmentService(EnvironmentAdapter(scene),Diagnostics()).execute_steps(previous,env,load_environment_plan(scene)):pass
    report[expression+'_update_seconds']=time.perf_counter()-start
def render(name,engine='CYCLES'):
    scene.render.engine=engine;scene.render.filepath=str(OUT/(name+'.png'))
    start=time.perf_counter();bpy.ops.render.render(write_still=True)
    report['images'].append({'name':name,'engine':engine,'seconds':time.perf_counter()-start})
    (OUT/'report.json').write_text(json.dumps(report,indent=2))
original_camera=(scene.camera.location.copy(),scene.camera.rotation_euler.copy(),scene.camera.data.ortho_scale)
for expression in ('ANIME','REALISTIC'):
    realize(expression)
    for look in ('DAY','NIGHT'):
        assert bpy.ops.building_creator.scene_look(preset=look)=={'FINISHED'}
        render(expression.lower()+'-'+look.lower(),'CYCLES' if expression=='REALISTIC' else 'BLENDER_EEVEE')
        if expression=='REALISTIC':render('realistic-eevee-'+look.lower(),'BLENDER_EEVEE')
    bpy.ops.building_creator.scene_look(preset='DAY')
    scene.camera.location=(8,-22,11);target=Vector((0,1,1.5))
    scene.camera.rotation_euler=(target-scene.camera.location).to_track_quat('-Z','Y').to_euler();scene.camera.data.ortho_scale=26
    render(expression.lower()+'-access','CYCLES' if expression=='REALISTIC' else 'BLENDER_EEVEE')
    scene.camera.location,scene.camera.rotation_euler,scene.camera.data.ortho_scale=original_camera
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/(expression.lower()+'.blend')))
    report[expression+'_saved_hash']=load_environment(scene).hash
(OUT/'report.json').write_text(json.dumps(report,indent=2));building_creator.unregister()
