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
 from building_creator.operators.facilities import _drafts
 from building_creator.validation.reconciliation import reconcile
 sample=O.parent/'ui-streetlight-verified/Untitled.blend';fixture=json.loads((sample.parent/'fixture.json').read_text());p,s,k=(fixture[n] for n in ('parcel_id','site_id','placement_id'))
 with bpy.data.libraries.load(str(sample),link=False) as (src,dst):dst.scenes=src.scenes;dst.texts=src.texts
 for text in dst.texts:
  if text:text.use_fake_user=True
 scene=next(t for t in dst.scenes if load_environment(t));bpy.context.window.scene=scene;scene.name='BC explicit sidewalk facilities authoring';NAME=scene.name;scene.view_layers[0].update()
 # Restore the actual completed UI authority checkpoint; this is preparation,
 # not a second claim of UI authoring or an application crash-recovery pass.
 from building_creator.core.environment import EnvironmentDocument
 from building_creator.blender.village_runtime import commit_steps
 checkpoint_path=O.parent/'ui-road-surface/state-82.json';checkpoint=json.loads(checkpoint_path.read_text(encoding='utf8'));prep=json.loads((O.parent/'ui-road-surface/prepared-road.json').read_text(encoding='utf8'));road_id=prep['road_id'];region_id=prep['region_id'];old=load_environment(scene);town=load_city(scene);d=old.to_dict();d['version']='1.17.0';d['revision']+=5;d['roads'][road_id]=deepcopy(prep['road']);d['facilities']=deepcopy(checkpoint['facilities'])
 for _ in commit_steps(scene,old,EnvironmentDocument(d),town,town):pass
 hashes={key:hashlib.sha256((scene.get(key) or '').encode()).hexdigest() for key in checkpoint['raw_hashes']}
 (O/'prepared-checkpoint.json').write_text(json.dumps({'source':checkpoint['source_sha256'],'checkpoint':str(checkpoint_path),'raw_actual':hashes,'raw_expected':checkpoint['raw_hashes'],'raw_exact':hashes==checkpoint['raw_hashes'],'not_new_UI_authoring':True,'recovered_facility_ids':sorted(d['facilities'])},indent=2),encoding='utf8')
 assert hashes==checkpoint['raw_hashes'],'Checkpoint raw authority differs; do not continue UI'
 # Read-only OS window facts verify the requested hidden launch. No activation,
 # input or window-state modification is performed by this observation.
 import ctypes
 from ctypes import wintypes
 user32=ctypes.windll.user32;user32.GetForegroundWindow.restype=wintypes.HWND;windows=[]
 @ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM)
 def collect(hwnd,param):
  pid=wintypes.DWORD();user32.GetWindowThreadProcessId(hwnd,ctypes.byref(pid))
  if pid.value==os.getpid():windows.append({'visible':bool(user32.IsWindowVisible(hwnd))})
  return True
 user32.EnumWindows(collect,0);foreground=wintypes.DWORD();user32.GetWindowThreadProcessId(user32.GetForegroundWindow(),ctypes.byref(foreground));visibility={'private_pid':os.getpid(),'private_windows':windows,'private_is_foreground':foreground.value==os.getpid(),'observation_only_no_OS_input':True}
 (O/'hidden-window-observation.json').write_text(json.dumps(visibility,indent=2),encoding='utf8');assert windows and not visibility['private_is_foreground'],'Private child must not take user focus';visibility['hidden_startup_all_windows_invisible']=not any(w['visible'] for w in windows);(O/'hidden-window-observation.json').write_text(json.dumps(visibility,indent=2),encoding='utf8')
 settings=scene.bc_environment;values=checkpoint['settings'];settings.facility_action=values['operation'];settings.facility_selection_id=values['selected'];settings.facility_region_id=values['region'];settings.facility_kind=values['kind'];settings.facility_position=values['position'];settings.facility_yaw=values['yaw'];settings.facility_mount_mode=values['mount'];settings.facility_road_id=values['road_id'];settings.facility_segment_id=values['segment_id'];settings.facility_surface_side=values['side'];settings.facility_surface_station=values['station'];settings.facility_surface_inset=values['inset'];settings.facility_surface_facing=values['facing'];settings.facility_light_enabled=values['lighting']['enabled'];settings.facility_light_energy=values['lighting']['energy'];settings.facility_light_color=values['lighting']['color']
 # Private instance of the already-installed MCP addon; no active user server mutation.
 import addon as private_mcp
 private_mcp.register();private_mcp._blendermcp_unregister_auto_start()
 for sc in bpy.data.scenes:
  sc.blendermcp_auto_start_server=False
  for prop in ('polyhaven','hyper3d','sketchfab','polypizza','hunyuan3d'):setattr(sc,'blendermcp_use_'+prop,False)
 private_server=private_mcp.BlenderMCPServer(host='127.0.0.1',port=0);private_server.start();assert private_server.running
 (O/'mcp-endpoint.json').write_text(json.dumps({'pid':os.getpid(),'host':'127.0.0.1','port':private_server.socket.getsockname()[1],'addon_path':private_mcp.__file__,'addon_sha256':hashlib.sha256(Path(private_mcp.__file__).read_bytes()).hexdigest(),'scope':'private test process only'},indent=2),encoding='utf8')
 baseline=load_environment(scene).to_dict();city_baseline=load_city(scene).dumps();designs={bid:load_blueprint(bid).hash for bid in load_city(scene).data['designs']}
 facility_components={c.component_id for c in load_environment_plan(scene).components if c.component['semantic'].startswith(('facility:','facility-light:'))}
 physical={obj['bc_environment_component']:facts(obj) for obj in scene.objects if obj.get('bc_environment_component') and obj['bc_environment_component'] not in facility_components}
 (O/'fixture.json').write_text(json.dumps(dict(fixture,sample=str(sample),prepared_not_UI=True,region_id=baseline['parcels'][p]['region_id'],world_facility_positions=[[1118,8],[1118,13],[1118,19],[1118,25]]),indent=2),encoding='utf8')
 for cls in list(building_creator._registered):
  if isinstance(cls,type) and issubclass(cls,bpy.types.Panel) and cls.bl_space_type=='VIEW_3D' and cls.__name__!='BC_PT_facilities' and cls.is_registered:bpy.utils.unregister_class(cls)
 bpy.context.preferences.edit.use_global_undo=True;bpy.context.preferences.view.show_splash=False;bpy.context.preferences.view.filebrowser_display_type='SCREEN'
 area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D');area.spaces.active.show_region_ui=True;rv=area.spaces.active.region_3d;rv.view_location=(1100,-12,0);rv.view_rotation=(.91,.4,0,0);rv.view_distance=65;rv.view_perspective='ORTHO'
 bpy.ops.ed.undo_push(message='Private living facilities authoring baseline');first=True;sequence=0;last_observed=None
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
   assert all(env.data.get(key)==value for key,value in baseline.items() if key not in ('facilities','version','revision')) and c.dumps()==city_baseline
   for cid,value in physical.items():
    objects=[o for o in current.objects if o.get('bc_environment_component')==cid];assert len(objects)==1;assert facts(objects[0])==value,cid
   from building_creator.blender.environment_lights import verify as verify_light
   lights={}
   for entry in load_environment_plan(current).components:
    if entry.geometry_value('kind')=='ENV_LIGHT':
     obj=next(o for o in current.objects if o.get('bc_environment_component')==entry.component_id);verify_light(obj,entry.payload['geometry']);lights[entry.component_id]={'pointer':obj.as_pointer(),'data_pointer':obj.data.as_pointer(),'energy':obj.data.energy,'color':list(obj.data.color),'position':list(obj.location)}
   raw={key:hashlib.sha256((current.get(key) or '').encode()).hexdigest() for key in ('bc_environment_document','bc_city_document','bc_environment_plan')};draft=_drafts.get(current.as_pointer());settings=current.bc_environment
   from building_creator.blender.property_groups.facilities import options
   state={'native_lights':lights,'sequence':sequence,'context_scene':bpy.context.scene.name,'window_scene':window.scene.name,'window_position':[window.x,window.y],'window_size':[window.width,window.height],'scene_pointers':{'data':current.as_pointer(),'context':bpy.context.scene.as_pointer(),'window':window.scene.as_pointer()},'window_areas':[a.type for a in window.screen.areas],'preserved':True,'file':bpy.data.filepath,'version':building_creator.bl_info['version'],'loaded_path':building_creator.__file__,'all_loaded_modules_installed':all(Path(m.__file__).resolve().is_relative_to(installed) for n,m in sys.modules.items() if n.startswith('building_creator') and getattr(m,'__file__',None)),'source_sha256':json.loads((O.parent/'road-surface-source.json').read_text(encoding='utf8'))['source_sha256'],'busy':settings.busy,'preview':bool(draft),'report':draft['proposal']['report'] if draft else None,'blocked':bool(draft and draft['proposal']['blocked']),'raw_hashes':raw,'prepared_road_id':road_id,'prepared_region_id':region_id,'facilities':env.data.get('facilities',{}),'settings':{'operation':settings.facility_action,'kind':settings.facility_kind,'region':settings.facility_region_id,'selected':settings.facility_selection_id,'position':list(settings.facility_position),'yaw':settings.facility_yaw,'mount':settings.facility_mount_mode,'road_id':settings.facility_road_id,'segment_id':settings.facility_segment_id,'side':settings.facility_surface_side,'station':settings.facility_surface_station,'inset':settings.facility_surface_inset,'facing':settings.facility_surface_facing,'lighting':{'enabled':settings.facility_light_enabled,'energy':settings.facility_light_energy,'color':list(settings.facility_light_color)}},'message':settings.message,'region_options':options(settings,'region'),'facility_options':options(settings,'facility'),'road_options':options(settings,'road'),'segment_options':options(settings,'segment'),'fixed_geometry_unchanged':True,'all_reconciliations_empty':True}
   shot_area=next((a for a in window.screen.areas if a.type=='VIEW_3D'),window.screen.areas[0]);shot_region=next((r for r in shot_area.regions if r.type=='WINDOW'),None)
   for a in window.screen.areas:
    a.tag_redraw()
    for r in a.regions:r.tag_redraw()
   with bpy.context.temp_override(window=window,area=shot_area,region=shot_region):
    bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP',iterations=2)
    bpy.ops.screen.screenshot(filepath=str(O/f'ui-{sequence}.png'))
   last_observed=sequence;(O/'state.json').write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf8');return .7
  except BaseException:(O/'error.txt').write_text(traceback.format_exc(),encoding='utf8');os._exit(1)
 bpy.app.timers.register(tick,first_interval=1,persistent=True)
except BaseException:
 import os,sys,traceback
 from pathlib import Path
 taskRoot=Path(sys.argv[sys.argv.index('--')+1]);(taskRoot/'startup-error.txt').write_text(traceback.format_exc(),encoding='utf8');sys.stdout.flush();sys.stderr.flush();os._exit(1)
