"""Private native UI, controlled only through its installed MCP server.

Road preparation below is fixture construction, never UI authoring evidence.
No OS input, activation or foreground mutation is performed.
"""
try:
 from pathlib import Path
 from copy import deepcopy
 import bpy,sys,os,json,hashlib,traceback,tempfile,runpy,ctypes
 from ctypes import wintypes
 R=Path(__file__).resolve().parents[2];O=Path(sys.argv[sys.argv.index('--')+1]).resolve();O.mkdir(parents=True,exist_ok=True)
 assert Path(tempfile.gettempdir()).resolve()==(O/'private-temp').resolve()
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path[:0]=[str(installed.parent),str(R/'tests/unit')]
 import building_creator
 if not building_creator._registered:building_creator.register()
 from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
 from building_creator.blender.adapters.city import load_city,CityAdapter,source_scene
 from building_creator.blender.adapters.execution import load_blueprint,load_plan,BlenderExecutionAdapter
 from building_creator.blender.village_runtime import commit_steps
 from building_creator.operators.jobs import generation_running
 from building_creator.operators.road_junctions import _drafts
 from building_creator.operators.facilities import _drafts as facility_drafts
 from building_creator.validation.reconciliation import reconcile
 sample=O.parent/'ui-road-signs-final/Signs.blend'
 with bpy.data.libraries.load(str(sample),link=False) as (src,dst):dst.scenes=src.scenes;dst.texts=src.texts
 for text in dst.texts:
  if text:text.use_fake_user=True
 scene=next(t for t in dst.scenes if load_environment(t));bpy.context.window.scene=scene;scene.name='BC explicit sign mount upgrade';NAME=scene.name
 from building_creator.application.commands.village import capture,merge
 prepared=json.loads((O.parent/'ui-crossing-coedit/fixture.json').read_text(encoding='utf8'));fixtures=prepared['junctions'];new_roads=set(prepared['new_roads']);new_junctions={f['junction_id'] for f in fixtures};after=load_environment(scene)
 (O/'fixture.json').write_text(json.dumps({**prepared,'resumed_copy':str(sample)},indent=2),encoding='utf8')
 import addon as private_mcp
 private_mcp.register();private_mcp._blendermcp_unregister_auto_start()
 for sc in bpy.data.scenes:
  sc.blendermcp_auto_start_server=False
  for prop in ('polyhaven','hyper3d','sketchfab','polypizza','hunyuan3d'):setattr(sc,'blendermcp_use_'+prop,False)
 private_server=private_mcp.BlenderMCPServer(host='127.0.0.1',port=0);private_server.start();assert private_server.running
 (O/'mcp-endpoint.json').write_text(json.dumps({'pid':os.getpid(),'host':'127.0.0.1','port':private_server.socket.getsockname()[1],'addon_path':private_mcp.__file__,'addon_sha256':hashlib.sha256(Path(private_mcp.__file__).read_bytes()).hexdigest(),'scope':'private test process only','private_root':str(O)},indent=2),encoding='utf8')
 baseline=load_environment(scene).to_dict();city_baseline=load_city(scene).dumps();designs={bid:load_blueprint(bid).hash for bid in load_city(scene).data['designs']};parent_semantics={'junction:'+f['junction_id'] for f in fixtures}|{'road:'+k for k in new_roads}|{'crossing:'+f['junction_id']+':'+cid for f in fixtures for cid in f['crossings']};new_ground=after.data['road_junctions'][fixtures[0]['junction_id']]['ground_id']
 speed_id=next(k for k,v in baseline['facilities'].items() if v['asset_kind']=='SIGN_SPEED');current_plan=load_environment_plan(scene)
 physical={o['bc_environment_component']:facts(o) for o in scene.objects if o.get('bc_environment_component') and current_plan.by_id[o['bc_environment_component']].component['semantic']!='facility:'+speed_id and current_plan.by_id[o['bc_environment_component']].component['semantic'] not in parent_semantics and not current_plan.by_id[o['bc_environment_component']].component['semantic'].startswith('terrain:'+new_ground+':')}
 for cls in list(building_creator._registered):
  if isinstance(cls,type) and issubclass(cls,bpy.types.Panel) and cls.bl_space_type=='VIEW_3D' and cls.__name__ not in ('BC_PT_facilities',) and cls.is_registered:bpy.utils.unregister_class(cls)
 settings=scene.bc_environment;settings.junction_id='';settings.junction_coedit_crossings=False;settings.facility_action='MOVE';settings.facility_kind='SIGN_SPEED';settings.facility_selection_id=speed_id;settings.facility_mount_mode='SIDEWALK';settings.facility_region_id='';settings.facility_road_id='';settings.facility_segment_id=''
 bpy.context.preferences.edit.use_global_undo=True;bpy.context.preferences.view.show_splash=False;bpy.context.preferences.view.filebrowser_display_type='SCREEN'
 area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D');area.spaces.active.show_region_ui=True;rv=area.spaces.active.region_3d;rv.view_location=(2000,0,0);rv.view_rotation=(.92,.38,0,0);rv.view_distance=40;rv.view_perspective='ORTHO'
 bpy.ops.ed.undo_push(message='Private joint road crossing UI baseline');first=True;sequence=0;last_observed=None
 def foreground_pid():
  u=ctypes.windll.user32;u.GetForegroundWindow.restype=wintypes.HWND;u.GetWindowThreadProcessId.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.DWORD)];pid=wintypes.DWORD();u.GetWindowThreadProcessId(u.GetForegroundWindow(),ctypes.byref(pid));return pid.value
 def observe():
  current=bpy.data.scenes.get(NAME);env,c=load_environment(current),load_city(current);p=load_environment_plan(current)
  assert not reconcile(p,EnvironmentAdapter(current).bindings(env.building_id));assert not reconcile(c.plan(env.data['frames']),CityAdapter(current).bindings(c.building_id));assert c.dumps()==city_baseline
  for bid in c.data['designs']:assert load_blueprint(bid).hash==designs[bid]==load_plan(bid).input_hash;assert not reconcile(load_plan(bid),BlenderExecutionAdapter(source_scene(bid)).bindings(bid))
  for key,value in baseline.items():
   if key not in ('version','revision','road_junctions','roads','facilities'):assert env.data.get(key)==value,key
  for jid,j in baseline['road_junctions'].items():
   if jid not in new_junctions:assert env.data['road_junctions'][jid]==j
  for rid,road in baseline['roads'].items():
   if rid not in new_roads:assert env.data['roads'][rid]==road
  for fid,value in baseline.get('facilities',{}).items():
   if fid!=speed_id:assert env.data['facilities'][fid]==value
  for cid,value in physical.items():
   objects=[o for o in current.objects if o.get('bc_environment_component')==cid];assert len(objects)==1;assert facts(objects[0])==value,cid
  from building_creator.blender.road_crossing_runtime import contacts
  contacts(current,env,p);draft=_drafts.get(current.as_pointer());facility_draft=facility_drafts.get(current.as_pointer());s=current.bc_environment
  from building_creator.blender.facility_runtime import contacts as facility_contacts
  facility_contacts(current,env,p)
  result={'sequence':sequence,'file':bpy.data.filepath,'pid':os.getpid(),'foreground_pid':foreground_pid(),'native_API_only':True,'preserved':True,'reconciliations_empty':True,'raw_hashes':{k:hashlib.sha256((current.get(k) or '').encode()).hexdigest() for k in ('bc_environment_document','bc_city_document','bc_environment_plan')},'junctions':env.data['road_junctions'],'preview':bool(draft),'blocked':bool(draft and draft['blocked']),'report':draft['report'] if draft else None,'facilities':env.data.get('facilities',{}),'facility_preview':bool(facility_draft),'facility_report':facility_draft['proposal']['report'] if facility_draft else None,'facility_blocked':bool(facility_draft and facility_draft['proposal']['blocked']),'message':s.message,'settings':{k:getattr(s,k) for k in ('junction_id','junction_height','junction_width_a','junction_walk_a','junction_width_b','junction_walk_b','junction_coedit_crossings','facility_action','facility_kind','facility_region_id','facility_road_id','facility_segment_id','facility_surface_station','facility_surface_side','facility_surface_facing','facility_sign_rule','facility_sign_travel','facility_sign_junction_id','facility_sign_crossing_id','facility_sign_exit_road_id','facility_sign_arrow','facility_sign_speed','facility_upgrade_asset')},'source_sha256':json.loads((O.parent/'road-signs-source.json').read_text())['source_sha256'],'loaded_path':building_creator.__file__,'all_loaded_modules_installed':all(Path(m.__file__).resolve().is_relative_to(installed) for n,m in sys.modules.items() if n.startswith('building_creator') and getattr(m,'__file__',None))}
  for window in bpy.context.window_manager.windows:
   if window.scene!=current:continue
   for a in window.screen.areas:a.tag_redraw()
   shot=next((a for a in window.screen.areas if a.type=='VIEW_3D'),None)
   if shot:
    with bpy.context.temp_override(window=window,area=shot,region=next(r for r in shot.regions if r.type=='WINDOW')):bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP',iterations=2);bpy.ops.screen.screenshot(filepath=str(O/f'ui-{sequence}.png'))
  (O/f'state-{sequence}.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8');(O/'state.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8');return result
 def tick():
  global first,sequence,last_observed
  try:
   current=bpy.data.scenes.get(NAME)
   if current is None:return .5
   if first:
    first=False;area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D');next(r for r in area.regions if r.type=='UI').active_panel_category='Building Creator';area.tag_redraw();return 1.
   request=O/'request.json'
   if request.exists():
    q=json.loads(request.read_text(encoding='utf8'));request.unlink();sequence=q['sequence'];assert foreground_pid()!=os.getpid(),'Private native events are forbidden while user is focused on this helper'
    if q.get('quit'):os._exit(0)
    window=next(w for w in bpy.context.window_manager.windows if w.scene==current)
    for event in q.get('events',[]):window.event_simulate(**event)
    return .6
   if generation_running() or current.bc_environment.busy:return .1
   if sequence!=last_observed:observe();last_observed=sequence
   return .3
  except BaseException:(O/'error.txt').write_text(traceback.format_exc(),encoding='utf8');os._exit(1)
 bpy.app.timers.register(tick,first_interval=1,persistent=True)
except BaseException:
 import os,sys,traceback
 from pathlib import Path
 taskRoot=Path(sys.argv[sys.argv.index('--')+1]);(taskRoot/'startup-error.txt').write_text(traceback.format_exc(),encoding='utf8');sys.stdout.flush();sys.stderr.flush();os._exit(1)
