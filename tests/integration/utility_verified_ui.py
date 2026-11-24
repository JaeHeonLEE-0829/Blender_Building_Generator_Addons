"""Private production panels through MCP/native event_simulate, no OS input."""
try:
 from pathlib import Path
 import bpy,sys,os,json,hashlib,traceback,tempfile,ctypes
 from ctypes import wintypes
 R=Path(__file__).resolve().parents[2];O=Path(sys.argv[sys.argv.index('--')+1]).resolve();O.mkdir(parents=True,exist_ok=True)
 assert Path(tempfile.gettempdir()).resolve()==(O/'private-temp').resolve()
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path.insert(0,str(installed.parent))
 import building_creator
 assert Path(building_creator.__file__).resolve().is_relative_to(installed)
 if not building_creator._registered:building_creator.register()
 from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
 from building_creator.blender.adapters.city import load_city,CityAdapter,source_scene
 from building_creator.blender.adapters.execution import load_blueprint,load_plan,BlenderExecutionAdapter
 from building_creator.operators.jobs import generation_running
 from building_creator.operators.facilities import _drafts as facility_drafts
 from building_creator.operators.utility_connections import _drafts as utility_drafts
 from building_creator.validation.reconciliation import reconcile
 sample=O.parent/'ui-utility-final/Utilities.blend'
 with bpy.data.libraries.load(str(sample),link=False) as (src,dst):dst.scenes=src.scenes;dst.texts=src.texts
 for text in dst.texts:
  if text:text.use_fake_user=True
 scene=next(t for t in dst.scenes if load_environment(t));bpy.context.window.scene=scene;scene.name='BC utility verified';NAME=scene.name
 expected=json.loads((O.parent/'utility-final-mcp/saved-raw-text.json').read_text(encoding='utf8'));assert expected=={k:scene.get(k) for k in expected}
 baseline=load_environment(scene).to_dict();city_baseline=load_city(scene).dumps();designs={bid:load_blueprint(bid).hash for bid in load_city(scene).data['designs']};physical={o['bc_environment_component']:facts(o) for o in scene.objects if o.get('bc_environment_component')}
 prepared=json.loads((O.parent/'ui-crossing-coedit/fixture.json').read_text(encoding='utf8'));main_id=prepared['junctions'][0]['road_a'];main=baseline['roads'][main_id];region_id=next(k for k,v in baseline['regions'].items() if v['frame_id']==main['frame_id'] and v['ground_id']==main['ground_id'])
 (O/'fixture.json').write_text(json.dumps({'prepared_not_UI':True,'sample':str(sample),'main_road_id':main_id,'region_id':region_id,'segment_id':main['segment_ids'][0],'road':main,'original_facilities':baseline.get('facilities',{}),'ui_scope':'actual new poles and port links; existing roads/houses/plants retained'},ensure_ascii=False,indent=2),encoding='utf8')
 import addon as private_mcp
 private_mcp.register();private_mcp._blendermcp_unregister_auto_start()
 for sc in bpy.data.scenes:
  sc.blendermcp_auto_start_server=False
  for prop in ('polyhaven','hyper3d','sketchfab','polypizza','hunyuan3d'):setattr(sc,'blendermcp_use_'+prop,False)
 private_server=private_mcp.BlenderMCPServer(host='127.0.0.1',port=0);private_server.start();assert private_server.running
 (O/'mcp-endpoint.json').write_text(json.dumps({'pid':os.getpid(),'host':'127.0.0.1','port':private_server.socket.getsockname()[1],'addon_path':private_mcp.__file__,'addon_sha256':hashlib.sha256(Path(private_mcp.__file__).read_bytes()).hexdigest(),'scope':'private test process only','private_root':str(O)},indent=2),encoding='utf8')
 for cls in list(building_creator._registered):
  if isinstance(cls,type) and issubclass(cls,bpy.types.Panel) and cls.bl_space_type=='VIEW_3D' and cls.__name__ not in ('BC_PT_facilities','BC_PT_utility_connections') and cls.is_registered:bpy.utils.unregister_class(cls)
 s=scene.bc_environment;s.facility_action='CREATE';s.facility_kind='POLE_KR';s.facility_region_id=region_id;s.facility_mount_mode='SIDEWALK';s.facility_road_id=main_id;s.facility_segment_id=main['segment_ids'][0];s.facility_surface_side='RIGHT';s.facility_surface_facing='OPPOSITE';s.facility_surface_inset=2;s.facility_surface_station=10;s.utility_action='CREATE';s.utility_source_id='';s.utility_target_id=''
 bpy.context.preferences.edit.use_global_undo=True;bpy.context.preferences.view.show_splash=False
 area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D');area.spaces.active.show_region_ui=True;rv=area.spaces.active.region_3d;rv.view_location=(1958,0,4);rv.view_rotation=(.92,.38,0,0);rv.view_distance=27;rv.view_perspective='ORTHO'
 bpy.ops.ed.undo_push(message='Private utility UI fixture');first=True;sequence=0;last_observed=None
 def foreground_pid():
  u=ctypes.windll.user32;u.GetForegroundWindow.restype=wintypes.HWND;u.GetWindowThreadProcessId.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.DWORD)];pid=wintypes.DWORD();u.GetWindowThreadProcessId(u.GetForegroundWindow(),ctypes.byref(pid));return pid.value
 def observe():
  current=bpy.data.scenes.get(NAME);env,c=load_environment(current),load_city(current);p=load_environment_plan(current)
  assert not reconcile(p,EnvironmentAdapter(current).bindings(env.building_id));assert not reconcile(c.plan(env.data['frames']),CityAdapter(current).bindings(c.building_id));assert c.dumps()==city_baseline
  for bid in c.data['designs']:assert load_blueprint(bid).hash==designs[bid]==load_plan(bid).input_hash;assert not reconcile(load_plan(bid),BlenderExecutionAdapter(source_scene(bid)).bindings(bid))
  for key,value in baseline.items():
   if key not in ('version','revision','facilities','utility_spans'):assert env.data.get(key)==value,key
  for fid,v in baseline.get('facilities',{}).items():assert env.data['facilities'][fid]==v,fid
  for cid,value in physical.items():
   matches=[o for o in current.objects if o.get('bc_environment_component')==cid];assert len(matches)==1 and facts(matches[0])==value,cid
  from building_creator.blender.utility_contacts import contacts
  contacts(current,env,p);fd=facility_drafts.get(current.as_pointer());ud=utility_drafts.get(current.as_pointer());s=current.bc_environment
  from building_creator.blender.utility_runtime import FIELDS
  facility_fields=('facility_action','facility_kind','facility_region_id','facility_road_id','facility_segment_id','facility_surface_side','facility_surface_station','facility_surface_inset','facility_surface_facing')
  result={'sequence':sequence,'pid':os.getpid(),'foreground_pid':foreground_pid(),'native_API_only':True,'preserved':True,'source_sha256':json.loads((O.parent/'utility-source.json').read_text())['source_sha256'],'loaded_path':building_creator.__file__,'all_loaded_modules_installed':all(Path(m.__file__).resolve().is_relative_to(installed) for n,m in sys.modules.items() if n.startswith('building_creator') and getattr(m,'__file__',None)),'raw_hashes':{k:hashlib.sha256((current.get(k) or '').encode()).hexdigest() for k in ('bc_environment_document','bc_city_document','bc_environment_plan')},'facilities':env.data.get('facilities',{}),'spans':env.data.get('utility_spans',{}),'settings':{k:getattr(s,k) for k in (*facility_fields,*FIELDS)},'facility_preview':bool(fd),'facility_report':fd['proposal']['report'] if fd else None,'facility_blocked':bool(fd and fd['proposal']['blocked']),'utility_preview':bool(ud),'utility_report':ud['proposal']['report'] if ud else None,'utility_blocked':bool(ud and ud['proposal']['blocked']),'message':s.message,'curve_points':{o['bc_environment_component']:len(o.data.splines[0].points) for o in current.objects if o.type=='CURVE' and o.get('bc_environment_id')==env.building_id}}
  for window in bpy.context.window_manager.windows:
   if window.scene!=current:continue
   for a in window.screen.areas:a.tag_redraw()
   shot=next((a for a in window.screen.areas if a.type=='VIEW_3D'),None)
   if shot:
    with bpy.context.temp_override(window=window,area=shot,region=next(r for r in shot.regions if r.type=='WINDOW')):bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP',iterations=2);bpy.ops.screen.screenshot(filepath=str(O/f'ui-{sequence}.png'))
  (O/f'state-{sequence}.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8');(O/'state.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
 def tick():
  global first,sequence,last_observed
  try:
   current=bpy.data.scenes.get(NAME)
   if current is None:return .5
   if first:
    first=False;area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D');next(r for r in area.regions if r.type=='UI').active_panel_category='Building Creator';area.tag_redraw();return 1.
   request=O/'request.json'
   if request.exists():
    q=json.loads(request.read_text(encoding='utf8'));request.unlink();sequence=q['sequence'];assert foreground_pid()!=os.getpid(),'No native events while this private helper is foreground'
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
