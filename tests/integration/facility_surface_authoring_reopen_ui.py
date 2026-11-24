"""Native File Open of the actual UI save, with observational verification."""
from pathlib import Path
import bpy,sys,json,hashlib,os,traceback,tempfile
R=Path(__file__).resolve().parents[2];O=Path(sys.argv[sys.argv.index('--')+1]).resolve();installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator'
assert Path(tempfile.gettempdir()).resolve()==(O/'private-temp').resolve()
sys.path.insert(0,str(installed.parent));import building_creator
if not building_creator._registered:building_creator.register()
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city,CityAdapter,source_scene
from building_creator.blender.adapters.execution import load_blueprint,load_plan,BlenderExecutionAdapter
from building_creator.blender.facility_runtime import contacts
from building_creator.generators.environment import EnvironmentGenerator
from building_creator.validation.reconciliation import reconcile
last_observed=None
sample=O.parent/'ui-road-surface/Untitled.blend';saved=json.loads((sample.parent/'saved-raw.json').read_text(encoding='utf-8-sig'));sequence=0
bpy.context.preferences.view.show_splash=False;bpy.context.preferences.view.filebrowser_display_type='SCREEN'
def tick():
 global sequence,last_observed
 try:
  request=O/'request.json'
  if request.exists():
   q=json.loads(request.read_text(encoding='utf-8-sig'));request.unlink();sequence=q['sequence']
   if q.get('quit'):os._exit(0)
   for event in q.get('events',[]):bpy.context.window.event_simulate(**event)
   return .8
  marker=(sequence,bpy.data.filepath)
  if marker==last_observed:return .5
  state={'sequence':sequence,'file':bpy.data.filepath,'preserved':True,'reopened':False}
  if bpy.data.filepath:
   assert Path(bpy.data.filepath).resolve()==sample.resolve()
   scene=next(s for s in bpy.data.scenes if load_environment(s));e,c=load_environment(scene),load_city(scene);plan=load_environment_plan(scene)
   raw={key:hashlib.sha256((scene.get(key) or '').encode()).hexdigest() for key in saved};assert raw==saved
   assert not reconcile(plan,EnvironmentAdapter(scene).bindings(e.building_id));assert not reconcile(c.plan(e.data['frames']),CityAdapter(scene).bindings(c.building_id))
   for bid in c.data['designs']:
    assert load_blueprint(bid).hash==load_plan(bid).input_hash;assert not reconcile(load_plan(bid),BlenderExecutionAdapter(source_scene(bid)).bindings(bid))
   contacts(scene,e,plan);assert EnvironmentGenerator().generate(e).hash==plan.hash
   origin={name:m.__file__ for name,m in sys.modules.items() if name.startswith('building_creator') and getattr(m,'__file__',None)};assert all(Path(p).resolve().is_relative_to(installed) for p in origin.values())
   expected=json.loads((sample.parent/'final-state.json').read_text(encoding='utf-8-sig'));assert e.data['facilities']==expected['facilities'];assert len(e.data['facilities'])==8 and len([v for v in e.data['facilities'].values() if v.get('surface_binding')])==3
   from building_creator.core.access import validate_document
   validate_document(e)
   from building_creator.blender.environment_lights import verify as verify_light
   lights={}
   for entry in plan.components:
    if entry.geometry_value('kind')=='ENV_LIGHT':
     obj=next(o for o in scene.objects if o.get('bc_environment_component')==entry.component_id);verify_light(obj,entry.payload['geometry']);lights[entry.component_id]={'energy':obj.data.energy,'color':list(obj.data.color),'position':list(obj.location)}
   assert len(lights)==2 and all(v['energy']==300 for v in lights.values())
   state.update(reopened=True,native_lights=lights,version=building_creator.bl_info['version'],loaded_path=building_creator.__file__,loaded_modules=origin,all_loaded_modules_installed=True,raw_hashes=raw,all_reconciliations_empty=True,fresh_plan_equals_saved=True,facilities=e.data['facilities'],parcels=len(e.data['parcels']),placements=len(c.data['placements']),designs=len(c.data['designs']),source_sha256=json.loads((O.parent/'road-surface-source.json').read_text())['source_sha256'])
   (O/'reopen.json').write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf8')
  last_observed=marker
  bpy.ops.screen.screenshot(filepath=str(O/f'ui-{sequence}.png'));(O/'state.json').write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf8');return .8
 except BaseException:(O/'error.txt').write_text(traceback.format_exc(),encoding='utf8');os._exit(1)
bpy.app.timers.register(tick,first_interval=1,persistent=True)
