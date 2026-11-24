"""Private, real native event input; prepared sample is not UI authoring evidence."""
try:
 from pathlib import Path
 from copy import deepcopy
 import bpy,sys,os,json,hashlib,traceback,tempfile
 R=Path(__file__).resolve().parents[2];O=Path(sys.argv[sys.argv.index('--')+1]).resolve();O.mkdir(parents=True,exist_ok=True)
 assert Path(tempfile.gettempdir()).resolve()==(O/'private-temp').resolve()
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path.insert(0,str(installed.parent))
 import building_creator
 if not building_creator._registered:building_creator.register()
 from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
 from building_creator.blender.adapters.city import load_city,CityAdapter,source_scene
 from building_creator.blender.adapters.execution import load_blueprint,load_plan,BlenderExecutionAdapter
 from building_creator.operators.jobs import generation_running
 from building_creator.operators.parcel_movement import _drafts
 from building_creator.validation.reconciliation import reconcile
 from building_creator.core.access import metadata
 sample=O.parent/'ui-yards-verified/Untitled.blend';fixture=json.loads((sample.parent/'fixture.json').read_text());p,s,k=(fixture[n] for n in ('parcel_id','site_id','placement_id'))
 with bpy.data.libraries.load(str(sample),link=False) as (src,dst):dst.scenes=src.scenes;dst.texts=src.texts
 for text in dst.texts:
  if text:text.use_fake_user=True
 scene=next(t for t in dst.scenes if load_environment(t));bpy.context.window.scene=scene;scene.name='BC full goal access authoring';NAME=scene.name;scene.view_layers[0].update()
 from building_creator.blender.parcel_movement import proposal
 from building_creator.blender.village_runtime import commit_steps
 from building_creator.blender import runtime
 import time
 settings=scene.bc_environment;settings.move_mode='ACCESS';settings.move_parcel_id=p;settings.reconnect_site_id=s;settings.access_action='ADD'
 for index,y in [(2,8.5),(3,9.25),(4,10.)]:
  settings.access_index=index;settings.access_position=(1091,y,0);draft=proposal(scene);assert not draft['blocked'],draft['report']['reasons']
  with runtime.MutationGuard():
   for value in commit_steps(scene,load_environment(scene),draft['environment'],load_city(scene),draft['city'],input_validator=draft['validate']):
    if value=='WAIT':time.sleep(.001)
 baseline=load_environment(scene).to_dict();city_baseline=load_city(scene).dumps();designs={bid:load_blueprint(bid).hash for bid in load_city(scene).data['designs']}
 plan=load_environment_plan(scene);allowed={entry.component_id for entry in plan.components if entry.component['semantic']=='site:'+s or entry.component['semantic'].startswith('terrain:'+baseline['sites'][s]['ground_id']+':')}
 physical={obj['bc_environment_component']:facts(obj) for obj in scene.objects if obj.get('bc_environment_component') not in allowed and obj.get('bc_environment_component')}
 (O/'fixture.json').write_text(json.dumps(dict(fixture,sample=str(sample),allowed_changed_component_ids=sorted(allowed),prepared_not_UI=True),indent=2),encoding='utf8')
 for cls in list(building_creator._registered):
  if isinstance(cls,type) and issubclass(cls,bpy.types.Panel) and cls.bl_space_type=='VIEW_3D' and cls.__name__!='BC_PT_parcel_movement' and cls.is_registered:bpy.utils.unregister_class(cls)
 bpy.context.preferences.edit.use_global_undo=True;bpy.context.preferences.view.show_splash=False;bpy.context.preferences.view.filebrowser_display_type='SCREEN'
 area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D');area.spaces.active.show_region_ui=True;rv=area.spaces.active.region_3d;rv.view_location=(1091,10,0);rv.view_rotation=(.91,.4,0,0);rv.view_distance=30;rv.view_perspective='ORTHO'
 bpy.ops.ed.undo_push(message='Private access authoring baseline');first=True;sequence=0;last_observed=None
 def without_tokens(value):
  result=deepcopy(value)
  if isinstance(result,dict):
   result.pop('support_token',None)
   if isinstance(result.get('yard'),dict):result['yard'].pop('support_token',None)
  return result
 def tick():
  global first,sequence,last_observed
  try:
   current=bpy.data.scenes.get(NAME)
   if current is None:return .5
   area=next((a for a in bpy.context.screen.areas if a.type=='VIEW_3D'),None)
   if first and area:first=False;next(r for r in area.regions if r.type=='UI').active_panel_category='Building Creator';area.tag_redraw();return 1.
   windows=[w for w in bpy.context.window_manager.windows if w.scene==current];assert len(windows)==1;window=windows[0]
   request=O/'request.json'
   if request.exists():
    q=json.loads(request.read_text(encoding='utf-8-sig'));request.unlink();sequence=q['sequence']
    if q.get('quit'):os._exit(0)
    if q.get('mark_saved'):
     assert Path(bpy.data.filepath).resolve()==(O/'Untitled.blend').resolve();(O/'saved-raw.json').write_text(json.dumps({key:hashlib.sha256((current.get(key) or '').encode()).hexdigest() for key in ('bc_environment_document','bc_city_document','bc_environment_plan')},indent=2),encoding='utf8')
    for ev in q.get('events',[]):window.event_simulate(**ev)
    return .5
   if generation_running() or current.bc_environment.busy:return .1
   if last_observed==sequence:return .2
   env,c=load_environment(current),load_city(current);assert not reconcile(load_environment_plan(current),EnvironmentAdapter(current).bindings(env.building_id));assert not reconcile(c.plan(env.data['frames']),CityAdapter(current).bindings(c.building_id))
   for bid in c.data['designs']:
    assert load_blueprint(bid).hash==designs[bid]==load_plan(bid).input_hash;assert not reconcile(load_plan(bid),BlenderExecutionAdapter(source_scene(bid)).bindings(bid))
   assert all(env.data[key]==baseline[key] for key in ('grounds','regions','roads','vegetation','strokes','frames','villages','road_junctions')) and c.dumps()==city_baseline
   assert all(value==env.data['sites'][key] for key,value in baseline['sites'].items() if key!=s)
   assert all(without_tokens(value)==without_tokens(env.data['parcels'][key]) for key,value in baseline['parcels'].items())
   assert all(without_tokens(value)==without_tokens(env.data['fences'][key]) for key,value in baseline['fences'].items())
   for cid,value in physical.items():
    objects=[o for o in current.objects if o.get('bc_environment_component')==cid];assert len(objects)==1;assert facts(objects[0])==value,cid
   raw={key:hashlib.sha256((current.get(key) or '').encode()).hexdigest() for key in ('bc_environment_document','bc_city_document','bc_environment_plan')};draft=_drafts.get(current.as_pointer());settings=current.bc_environment
   from building_creator.blender.property_groups.parcel_movement import options,connection_options
   state={'sequence':sequence,'context_scene':bpy.context.scene.name,'window_scene':window.scene.name,'window_size':[window.width,window.height],'preserved':True,'file':bpy.data.filepath,'version':building_creator.bl_info['version'],'loaded_path':building_creator.__file__,'all_loaded_modules_installed':all(Path(m.__file__).resolve().is_relative_to(installed) for n,m in sys.modules.items() if n.startswith('building_creator') and getattr(m,'__file__',None)),'source_sha256':json.loads((O.parent/'access-source.json').read_text())['source_sha256'],'busy':settings.busy,'preview':bool(draft),'report':draft['report'] if draft else None,'blocked':bool(draft and draft['blocked']),'raw_hashes':raw,'site':env.data['sites'][s],'access_metadata':metadata(env.data['sites'][s]),'settings':{'mode':settings.move_mode,'operation':settings.access_action,'index':settings.access_index,'position':list(settings.access_position),'parcel':settings.move_parcel_id,'site':settings.reconnect_site_id},'message':settings.message,'parcel_options':options(settings,'parcel'),'site_options':connection_options(settings,'site'),'fixed_geometry_unchanged':True,'all_reconciliations_empty':True}
   with bpy.context.temp_override(window=window):
    bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP',iterations=1)
    bpy.ops.screen.screenshot(filepath=str(O/f'ui-{sequence}.png'))
   last_observed=sequence;(O/'state.json').write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf8');return .7
  except BaseException:(O/'error.txt').write_text(traceback.format_exc(),encoding='utf8');os._exit(1)
 bpy.app.timers.register(tick,first_interval=1,persistent=True)
except BaseException:
 import os,sys,traceback
 from pathlib import Path
 taskRoot=Path(sys.argv[sys.argv.index('--')+1]);(taskRoot/'startup-error.txt').write_text(traceback.format_exc(),encoding='utf8');sys.stdout.flush();sys.stderr.flush();os._exit(1)
