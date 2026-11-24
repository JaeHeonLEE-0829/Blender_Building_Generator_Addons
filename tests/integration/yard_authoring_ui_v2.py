try:
 """Private native yard UI; prepared roads/buildings are not UI authoring evidence."""
 from pathlib import Path
 from copy import deepcopy
 import bpy,sys,os,time,json,hashlib,traceback,tempfile
 R=Path(__file__).resolve().parents[2];O=Path(sys.argv[sys.argv.index('--')+1]).resolve();O.mkdir(parents=True,exist_ok=True)
 assert Path(tempfile.gettempdir()).resolve()==(O/'private-temp').resolve()
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path[:0]=[str(installed.parent),str(R/'tests')]
 import building_creator
 if not building_creator._registered:building_creator.register()
 from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
 from building_creator.blender.adapters.city import load_city,CityAdapter,source_scene
 from building_creator.blender.adapters.execution import load_blueprint,load_plan,BlenderExecutionAdapter
 from building_creator.blender.village_runtime import commit_steps
 from building_creator.blender import runtime
 from building_creator.operators.jobs import generation_running
 from building_creator.operators.yards import _drafts
 from building_creator.validation.reconciliation import reconcile
 from building_creator.core.environment import EnvironmentDocument
 from building_creator.core.city import CityDocument
 from parcel_movement_fixture import fixture
 sample=R/'.local/environment-v1/full-goal-20261025/ui-regions/Untitled.blend'
 with bpy.data.libraries.load(str(sample),link=False) as (src,dst):dst.scenes=src.scenes;dst.texts=src.texts
 for text in dst.texts:
  if text:text.use_fake_user=True
 scene=next(s for s in dst.scenes if load_environment(s));bpy.context.window.scene=scene;scene.view_layers[0].update();original=load_environment(scene);town=load_city(scene)
 e,c,p,s,k,b=fixture(False);extra=e.to_dict();fid=extra['parcels'][p]['frame_id'];extra['frames'][fid]['origin']=[1100,0,0];d=original.to_dict();city=town.to_dict()
 for category in ('grounds','regions','roads','sites','parcels','vegetation','villages','fences'):
  assert not set(d.get(category,{})).intersection(extra.get(category,{}));d.setdefault(category,{}).update(extra.get(category,{}))
 d['frames'].update({key:f for key,f in extra['frames'].items() if f['owner_id'] in extra['villages']});d['revision']+=1
 city['designs'].update(c.data['designs']);city['placements'].update(c.data['placements']);city['placements'][k]['environment_id']=original.building_id;city['revision']+=1
 with runtime.MutationGuard():
  for value in commit_steps(scene,original,EnvironmentDocument(d),town,CityDocument(city),blueprints={b.building_id:b}):
   if value=='WAIT':time.sleep(.001)
 settings=scene.bc_environment;settings.fence_parcel_id=p;settings.fence_site_id=s;settings.fence_gate='SWING';settings.fence_action='CREATE';settings.fence_edge=0;settings.fence_shared=False;settings.fence_scope='ALL';settings.fence_kit='CONCRETE';settings.fence_material='LIGHT';settings.fence_height=1.5;settings.fence_inset=.3;settings.fence_mode='FOLLOW';settings.fence_gate_width=3;settings.fence_gate_position=.5;settings.fence_opened=True;settings.fence_omitted=False
 from building_creator.blender.fence_runtime import proposal as fence
 q=fence(scene);assert not q['blocked'],q['report']['reasons']
 with runtime.MutationGuard():
  for value in commit_steps(scene,load_environment(scene),q['environment'],load_city(scene),q['city'],input_validator=q['validate']):
   if value=='WAIT':time.sleep(.001)
 scene.name='BC full goal yard authoring';NAME=scene.name;initial_pointer=scene.as_pointer();baseline=load_environment(scene).to_dict();city_baseline=load_city(scene).dumps();designs={bid:load_blueprint(bid).hash for bid in load_city(scene).data['designs']}
 physical={o['bc_environment_component']:(o.as_pointer(),o.data.as_pointer() if o.data else None,facts(o)) for o in scene.objects if o.get('bc_environment_component')}
 (O/'fixture.json').write_text(json.dumps({'prepared_not_UI':True,'sample':str(sample),'parcel_id':p,'site_id':s,'placement_id':k,'world_origin':[1100,0,0],'suggested_yard_world_polygon':[[1086,23],[1095,23],[1095,25],[1086,25]],'old_parcels':len(original.data['parcels']),'old_buildings':len(town.data['placements'])},indent=2),encoding='utf8')
 for cls in list(building_creator._registered):
  if isinstance(cls,type) and issubclass(cls,bpy.types.Panel) and cls.bl_space_type=='VIEW_3D' and cls.__name__!='BC_PT_yards' and cls.is_registered:bpy.utils.unregister_class(cls)
 bpy.context.preferences.edit.use_global_undo=True;bpy.context.preferences.view.show_splash=False;bpy.context.preferences.view.filebrowser_display_type='SCREEN'
 area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D');area.spaces.active.show_region_ui=True;rv=area.spaces.active.region_3d;rv.view_location=(1091,16,0);rv.view_rotation=(.91,.4,0,0);rv.view_distance=55;rv.view_perspective='ORTHO'
 bpy.ops.ed.undo_push(message='Private yard authoring baseline');first=True;sequence=0
 def tick():
  global first,sequence
  try:
   current=bpy.data.scenes.get(NAME)
   if current is None:return .5
   area=next((a for a in bpy.context.screen.areas if a.type=='VIEW_3D'),None)
   if first and area:first=False;next(r for r in area.regions if r.type=='UI').active_panel_category='Building Creator';area.tag_redraw();return 1.
   request=O/'request.json'
   if request.exists():
    q=json.loads(request.read_text(encoding='utf-8-sig'));request.unlink();sequence=q['sequence']
    if q.get('quit'):os._exit(0)
    if q.get('mark_saved'):
     assert Path(bpy.data.filepath).resolve()==(O/'Untitled.blend').resolve();(O/'saved-raw.json').write_text(json.dumps({key:hashlib.sha256((current.get(key) or '').encode()).hexdigest() for key in ('bc_environment_document','bc_city_document','bc_environment_plan')},indent=2),encoding='utf8')
    for ev in q.get('events',[]):bpy.context.window.event_simulate(**ev)
    return .5
   if generation_running() or current.bc_environment.busy:return .1
   env,c=load_environment(current),load_city(current);assert not reconcile(load_environment_plan(current),EnvironmentAdapter(current).bindings(env.building_id));assert not reconcile(c.plan(env.data['frames']),CityAdapter(current).bindings(c.building_id))
   for bid in c.data['designs']:
    assert load_blueprint(bid).hash==designs[bid]==load_plan(bid).input_hash;assert not reconcile(load_plan(bid),BlenderExecutionAdapter(source_scene(bid)).bindings(bid))
   preserved=all(env.data[key]==baseline[key] for key in ('grounds','regions','roads','sites','vegetation','strokes','frames','villages','fences','road_junctions')) and c.dumps()==city_baseline and all(value==env.data['parcels'][key] for key,value in baseline['parcels'].items() if key!=p);assert preserved
   for cid,(objptr,meshptr,value) in physical.items():
    objects=[o for o in current.objects if o.get('bc_environment_component')==cid];assert len(objects)==1;obj=objects[0];assert facts(obj)==value;assert obj.as_pointer()==objptr and (obj.data.as_pointer() if obj.data else None)==meshptr
   raw={key:hashlib.sha256((current.get(key) or '').encode()).hexdigest() for key in ('bc_environment_document','bc_city_document','bc_environment_plan')};draft=_drafts.get(current.as_pointer());settings=current.bc_environment
   from building_creator.blender.property_groups.parcel_movement import options
   state={'sequence':sequence,'preserved':preserved,'file':bpy.data.filepath,'version':building_creator.bl_info['version'],'loaded_path':building_creator.__file__,'all_loaded_modules_installed':all(Path(m.__file__).resolve().is_relative_to(installed) for n,m in sys.modules.items() if n.startswith('building_creator') and getattr(m,'__file__',None)),'busy':settings.busy,'preview':bool(draft),'report':draft['proposal']['report'] if draft else None,'raw_hashes':raw,'yard':env.data['parcels'][p].get('yard'),'operation':settings.yard_action,'parcel_selected':settings.yard_parcel_id,'message':settings.message,'parcel_options':options(settings,'parcel'),'physical_unchanged':True,'all_reconciliations_empty':True}
   bpy.ops.screen.screenshot(filepath=str(O/f'ui-{sequence}.png'));(O/'state.json').write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf8');return .7
  except Exception:(O/'error.txt').write_text(traceback.format_exc(),encoding='utf8');os._exit(1)
 bpy.app.timers.register(tick,first_interval=1,persistent=True)
 
except BaseException:
 import os,sys,traceback
 from pathlib import Path
 taskRoot=Path(sys.argv[sys.argv.index('--')+1])
 (taskRoot/'startup-error.txt').write_text(traceback.format_exc(),encoding='utf8')
 sys.stdout.flush();sys.stderr.flush();os._exit(1)
