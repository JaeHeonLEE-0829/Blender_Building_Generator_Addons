"""Native curve handles on the accepted lane/T/CROSS integration; no OS input."""
from pathlib import Path
from copy import deepcopy
import bpy,sys,os,json,hashlib,tempfile,traceback,ctypes,time
from ctypes import wintypes
try:
 O=Path(sys.argv[sys.argv.index('--')+1]).resolve();E=O.parent
 assert Path(tempfile.gettempdir()).resolve()==(O/'private-temp').resolve()
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path.insert(0,str(installed.parent))
 import building_creator
 assert building_creator.bl_info['version']==(0,8,50) and Path(building_creator.__file__).resolve().is_relative_to(installed)
 building_creator.register()
 from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
 from building_creator.blender.adapters.city import load_city
 from building_creator.blender.village_runtime import verify_capture,commit_steps
 from building_creator.blender import runtime,thumbnail_jobs
 from building_creator.operators.roads import _drafts
 from building_creator.operators.jobs import generation_running
 from building_creator.validation.reconciliation import reconcile
 from building_creator.core.road_lanes import KEY
 sys.path.insert(0,str(Path(__file__).resolve().parent))
 from test_environment_plan_envelope import EnvironmentPlanEnvelopeNative
 fixture=EnvironmentPlanEnvelopeNative('test_supported_storage_1_and_2_preserve_unknown_root_fields_on_real_commit');fixture.setUp()
 env,city,main,region,gid=fixture.setup_road();s=fixture.scene.bc_environment
 from building_creator.core.roads import identities
 s.road_action='CURVE';s.road_selection_id=main;s.road_segment_id=identities(env.data['roads'][main],main)[1][1]
 s.road_handle_start=(8,0,.06);s.road_handle_end=(16,3,.06)
 from building_creator.blender.road_runtime import proposal
 p=proposal(fixture.scene);assert not p['blocked'],p['report']['reasons'];fixture.publish(p)
 opaque=fixture.opaque(2)
 sc=fixture.scene;sc.name='BC Final road envelope UI';NAME=sc.name;window=bpy.context.window;window.scene=sc
 old=load_environment(sc);owner=old.data['roads'][main]['owner_id']
 prepared={'report':{'API_preparation_not_UI':True,'production_curve_on_existing_second_segment':True,'opaque_plan_fields':opaque,'small_focused_fixture_not_F_W_M':True}}
 env=load_environment(sc);verify_capture(sc,env,load_city(sc));baseline=env.to_dict();city_raw=load_city(sc).dumps()
 for category in ('grounds','regions','sites','parcels','fences','facilities','vegetation','frames','villages'):
  assert (category in old.data,old.data.get(category))==(category in env.data,env.data.get(category)),category
 blueprints={t.get('bc_building_id'):hashlib.sha256(t.as_string().encode()).hexdigest() for t in bpy.data.texts if t.get('bc_role')=='blueprint'}
 s.road_action='LANES';s.road_selection_id=main;s.road_region_id=region;s.road_segment_id=env.data['roads'][main]['segment_ids'][0];s.road_edit_width=4;s.road_edit_sidewalk=1
 bpy.context.preferences.edit.use_global_undo=True;bpy.context.preferences.view.show_splash=False
 for cls in list(building_creator._registered):
  if isinstance(cls,type) and issubclass(cls,bpy.types.Panel) and cls.bl_space_type=='VIEW_3D' and cls.__name__!='BC_PT_roads' and cls.is_registered:bpy.utils.unregister_class(cls)
 area=next(a for a in window.screen.areas if a.type=='VIEW_3D');area.spaces.active.show_region_ui=True;rv=area.spaces.active.region_3d;rv.view_location=(0,0,0);rv.view_distance=65;rv.view_rotation=(.92,.38,0,0);rv.view_perspective='ORTHO'
 import addon as private_mcp
 private_mcp.register();private_mcp._blendermcp_unregister_auto_start()
 for scene in bpy.data.scenes:
  scene.blendermcp_auto_start_server=False
  for field in ('polyhaven','hyper3d','sketchfab','polypizza','hunyuan3d'):setattr(scene,'blendermcp_use_'+field,False)
 server=private_mcp.BlenderMCPServer(host='127.0.0.1',port=0);server.start();assert server.running
 (O/'mcp-endpoint.json').write_text(json.dumps({'pid':os.getpid(),'host':'127.0.0.1','port':server.socket.getsockname()[1],'scope':'private test process only','private_root':str(O),'addon_path':private_mcp.__file__},indent=2),encoding='utf8')
 manifest=json.loads((E/'road-curves-source.json').read_text(encoding='utf8'));assert all(hashlib.sha256((installed/n).read_bytes()).hexdigest()==sha for n,sha in manifest['files'].items())
 (O/'fixture.json').write_text(json.dumps({'prepared_not_UI':True,'source_sample':None,'source_sha256':manifest['source_sha256'],'selected_main':main,'selected_region':region,'owner':owner,'API_preparation':prepared['report'],'scope':'Small final installed-source curve and lane publication with unknown plan envelope fields. API preparation is not UI. Existing17-building full UI/render sample stays source079e and is verified separately. Not F/W/M and not a performance specimen.'},indent=2),encoding='utf8')
 def foreground_pid():
  u=ctypes.windll.user32;u.GetForegroundWindow.restype=wintypes.HWND;pid=wintypes.DWORD();u.GetWindowThreadProcessId(u.GetForegroundWindow(),ctypes.byref(pid));return pid.value
 sequence=0;last=-1;first=True;pending=[];bpy.ops.ed.undo_push(message='Private lane editor fixture')
 def observe():
  current=bpy.data.scenes[NAME];e=load_environment(current);assert city_raw==load_city(current).dumps()
  wire=json.loads(current['bc_environment_plan']);assert all(wire.get(k)==v for k,v in opaque.items())
  for category in ('grounds','regions','sites','parcels','fences','facilities','vegetation','frames','villages','road_junctions'):
   assert (category in e.data,e.data.get(category))==(category in baseline,baseline.get(category)),category
  assert e.data['strokes']==baseline['strokes']
  for rid,road in baseline['roads'].items():
   if rid!=main:assert road==e.data['roads'][rid]
  before=deepcopy(baseline['roads'][main]);after=deepcopy(e.data['roads'][main])
  before.setdefault('extensions',{}).pop(KEY,None);after.setdefault('extensions',{}).pop(KEY,None);assert before==after
  assert blueprints=={t.get('bc_building_id'):hashlib.sha256(t.as_string().encode()).hexdigest() for t in bpy.data.texts if t.get('bc_role')=='blueprint'}
  assert not reconcile(load_environment_plan(current),EnvironmentAdapter(current).bindings(e.building_id))
  p=_drafts.get(current.as_pointer());s=current.bc_environment
  result={'sequence':sequence,'pid':os.getpid(),'source_sha256':manifest['source_sha256'],'loaded_path':building_creator.__file__,'all_loaded_modules_installed':all(Path(m.__file__).resolve().is_relative_to(installed) for n,m in sys.modules.items() if n.startswith('building_creator') and getattr(m,'__file__',None)),'raw':{k:current.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan')},'main_road_id':main,'main_road':e.data['roads'][main],'junctions':{k:v for k,v in e.data.get('road_junctions',{}).items() if v['owner_id']==owner},'preview':p['report'] if p else None,'blocked':p['blocked'] if p else False,'settings':{'action':s.road_action,'road_id':s.road_selection_id,'segment_id':s.road_segment_id,'handle_start':list(s.road_handle_start),'handle_end':list(s.road_handle_end),'lane_count':s.road_lane_count,'lane_forward':s.road_lane_forward,'lane_side':s.road_lane_side},'message':s.message,'other_authorities_and_Blueprints_exact':True,'opaque_plan_fields_exact':True,'foreground_pid':foreground_pid()}
  with bpy.context.temp_override(window=window,area=area,region=next(r for r in area.regions if r.type=='WINDOW')):bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP',iterations=1);bpy.ops.screen.screenshot(filepath=str(O/f'ui-{sequence}.png'))
  (O/f'state-{sequence}.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8');(O/'state.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
 def tick():
  global sequence,last,first,pending
  try:
   if first:first=False;next(r for r in area.regions if r.type=='UI').active_panel_category='Building Creator';area.tag_redraw();return .8
   request=O/'request.json'
   if request.exists() and not pending:
    q=json.loads(request.read_text(encoding='utf8'));sequence=q['sequence']
    pending=list(q.get('batches') or [q.get('events',[])])
    (O/'pending-native-input.json').write_text(json.dumps({'sequence':sequence,'batch_count':len(pending)}),encoding='utf8')
    request.unlink()
   if pending:
    if foreground_pid()==os.getpid():
     evidence=O/f'foreground-wait-{sequence}.json'
     if not evidence.exists():evidence.write_text(json.dumps({'sequence':sequence,'next_batch_not_sent':True,'no_OS_focus_action':True}),encoding='utf8')
     return .3
    if (O/f'foreground-wait-{sequence}.json').exists():(O/f'foreground-resumed-{sequence}.json').write_text(json.dumps({'sequence':sequence,'foreground_changed_without_OS_control':True}),encoding='utf8')
    for event in pending.pop(0):
     assert event.get('value') in ('PRESS','RELEASE','NOTHING') and not set(event)-{'type','value','unicode','x','y','shift','ctrl','alt','oskey','hyper'}
     window.event_simulate(**event)
    return .2 if pending else .6
   if generation_running() or bpy.data.scenes[NAME].bc_environment.busy or thumbnail_jobs.busy():return .1
   if sequence!=last:observe();last=sequence;(O/'pending-native-input.json').unlink(missing_ok=True)
   return .2
  except BaseException:(O/'error.txt').write_text(traceback.format_exc(),encoding='utf8');sys.stdout.flush();sys.stderr.flush();os._exit(1)
 bpy.app.timers.register(tick,first_interval=1)
except BaseException:
 O=Path(sys.argv[sys.argv.index('--')+1]);(O/'startup-error.txt').write_text(traceback.format_exc(),encoding='utf8');sys.stdout.flush();sys.stderr.flush();os._exit(1)


