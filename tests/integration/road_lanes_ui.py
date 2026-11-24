"""Native lane editor on the accepted integrated T/CROSS network; no OS input."""
from pathlib import Path
from copy import deepcopy
import bpy,sys,os,json,hashlib,tempfile,traceback,ctypes,time
from ctypes import wintypes
try:
 O=Path(sys.argv[sys.argv.index('--')+1]).resolve();E=O.parent
 assert Path(tempfile.gettempdir()).resolve()==(O/'private-temp').resolve()
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path.insert(0,str(installed.parent))
 import building_creator
 assert building_creator.bl_info['version']==(0,8,49) and Path(building_creator.__file__).resolve().is_relative_to(installed)
 building_creator.register()
 from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
 from building_creator.blender.adapters.city import load_city
 from building_creator.blender.village_runtime import verify_capture,commit_steps
 from building_creator.blender import runtime,thumbnail_jobs
 from building_creator.operators.roads import _drafts
 from building_creator.operators.jobs import generation_running
 from building_creator.validation.reconciliation import reconcile
 from building_creator.core.road_lanes import KEY
 sample=E/'ui-road-connected-authoring-resumed/ConnectedRoadAuthoring.blend'
 assert hashlib.sha256(sample.read_bytes()).hexdigest()=='e288375861f4dc685bf5d38f6d2be0baf65398a71df387a9365461f7a45d5ab8'
 with bpy.data.libraries.load(str(sample),link=False) as (src,dst):dst.scenes=src.scenes;dst.texts=src.texts
 for text in dst.texts:
  if text:text.use_fake_user=True
 sc=next(s for s in dst.scenes if load_environment(s));sc.name='BC Road lanes integrated UI';NAME=sc.name;window=bpy.context.window;window.scene=sc
 old,city=load_environment(sc),load_city(sc);verify_capture(sc,old,city)
 previous=json.loads((E/'ui-road-connected-authoring-versioned-fixture/fixture.json').read_text(encoding='utf8'))
 main=previous['prepared_main_road'];region=old.data['roads'][main]['region_id'];owner=old.data['roads'][main]['owner_id']
 # This width coedit is declared preparation through the existing production
 # runtime/transaction, not UI work or a second road authority.
 from building_creator.blender.road_junction_runtime import proposal as junction_proposal
 jid=next(k for k,j in old.data['road_junctions'].items() if j['kind']=='CROSS' and j['members'][0]['road_id']==main)
 j=old.data['road_junctions'][jid];s=sc.bc_environment;s.ground=None;s.ground_requested=False;s.junction_id=jid
 s.junction_height=j['center'][2]+old.data['frames'][j['frame_id']]['origin'][2];s.junction_width_a=8;s.junction_walk_a=1
 other=old.data['roads'][j['members'][1]['road_id']];s.junction_width_b=other['width'];s.junction_walk_b=other.get('sidewalk',0);s.junction_coedit_crossings=False
 prepared=junction_proposal(sc);assert not prepared['blocked'],prepared['report']['reasons']
 with runtime.MutationGuard():
  steps=commit_steps(sc,old,prepared['environment'],city,prepared['city'],input_validator=prepared['validate'])
  while True:
   try:
    if next(steps)=='WAIT':time.sleep(.001)
   except StopIteration:break
 env=load_environment(sc);verify_capture(sc,env,load_city(sc));baseline=env.to_dict();city_raw=load_city(sc).dumps()
 for category in ('grounds','regions','sites','parcels','fences','facilities','vegetation','frames','villages'):
  assert old.data[category]==env.data[category],category
 blueprints={t.get('bc_building_id'):hashlib.sha256(t.as_string().encode()).hexdigest() for t in bpy.data.texts if t.get('bc_role')=='blueprint'}
 s.road_action='DIMENSIONS';s.road_selection_id=main;s.road_region_id=region;s.road_edit_width=8;s.road_edit_sidewalk=1;s.road_lane_count=2;s.road_lane_forward=1;s.road_lane_side='RIGHT'
 bpy.context.preferences.edit.use_global_undo=True;bpy.context.preferences.view.show_splash=False
 for cls in list(building_creator._registered):
  if isinstance(cls,type) and issubclass(cls,bpy.types.Panel) and cls.bl_space_type=='VIEW_3D' and cls.__name__!='BC_PT_roads' and cls.is_registered:bpy.utils.unregister_class(cls)
 area=next(a for a in window.screen.areas if a.type=='VIEW_3D');area.spaces.active.show_region_ui=True;rv=area.spaces.active.region_3d;rv.view_location=(6500,0,0);rv.view_distance=65;rv.view_rotation=(.92,.38,0,0);rv.view_perspective='ORTHO'
 import addon as private_mcp
 private_mcp.register();private_mcp._blendermcp_unregister_auto_start()
 for scene in bpy.data.scenes:
  scene.blendermcp_auto_start_server=False
  for field in ('polyhaven','hyper3d','sketchfab','polypizza','hunyuan3d'):setattr(scene,'blendermcp_use_'+field,False)
 server=private_mcp.BlenderMCPServer(host='127.0.0.1',port=0);server.start();assert server.running
 (O/'mcp-endpoint.json').write_text(json.dumps({'pid':os.getpid(),'host':'127.0.0.1','port':server.socket.getsockname()[1],'scope':'private test process only','private_root':str(O),'addon_path':private_mcp.__file__},indent=2),encoding='utf8')
 manifest=json.loads((E/'road-lanes-source.json').read_text(encoding='utf8'));assert all(hashlib.sha256((installed/n).read_bytes()).hexdigest()==sha for n,sha in manifest['files'].items())
 (O/'fixture.json').write_text(json.dumps({'prepared_not_UI':True,'source_sample':str(sample),'source_sha256':manifest['source_sha256'],'selected_main':main,'selected_region':region,'owner':owner,'API_width_coedit_report':prepared['report'],'scope':'Accepted17-building689-frozen-plant integration; existing T/CROSS main explicitly widened4to8m through existing joint runtime as API fixture. Lane-mode/count/forward/side/preview/confirm/cancel/UndoRedo are subsequent native UI. Not F/W/M.'},indent=2),encoding='utf8')
 def foreground_pid():
  u=ctypes.windll.user32;u.GetForegroundWindow.restype=wintypes.HWND;pid=wintypes.DWORD();u.GetWindowThreadProcessId(u.GetForegroundWindow(),ctypes.byref(pid));return pid.value
 sequence=0;last=-1;first=True;bpy.ops.ed.undo_push(message='Private lane editor fixture')
 def observe():
  current=bpy.data.scenes[NAME];e=load_environment(current);assert city_raw==load_city(current).dumps()
  for category in ('grounds','regions','sites','parcels','fences','facilities','vegetation','frames','villages','road_junctions'):
   assert e.data[category]==baseline[category],category
  assert e.data['strokes']==baseline['strokes']
  for rid,road in baseline['roads'].items():
   if rid!=main:assert road==e.data['roads'][rid]
  before=deepcopy(baseline['roads'][main]);after=deepcopy(e.data['roads'][main])
  before.setdefault('extensions',{}).pop(KEY,None);after.setdefault('extensions',{}).pop(KEY,None);assert before==after
  assert blueprints=={t.get('bc_building_id'):hashlib.sha256(t.as_string().encode()).hexdigest() for t in bpy.data.texts if t.get('bc_role')=='blueprint'}
  assert not reconcile(load_environment_plan(current),EnvironmentAdapter(current).bindings(e.building_id))
  p=_drafts.get(current.as_pointer());s=current.bc_environment
  result={'sequence':sequence,'pid':os.getpid(),'source_sha256':manifest['source_sha256'],'loaded_path':building_creator.__file__,'all_loaded_modules_installed':all(Path(m.__file__).resolve().is_relative_to(installed) for n,m in sys.modules.items() if n.startswith('building_creator') and getattr(m,'__file__',None)),'raw':{k:current.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan')},'main_road_id':main,'main_road':e.data['roads'][main],'junctions':{k:v for k,v in e.data['road_junctions'].items() if v['owner_id']==owner},'preview':p['report'] if p else None,'blocked':p['blocked'] if p else False,'settings':{'action':s.road_action,'width':s.road_edit_width,'count':s.road_lane_count,'forward':s.road_lane_forward,'side':s.road_lane_side},'message':s.message,'other_authorities_and_Blueprints_exact':True,'foreground_pid':foreground_pid()}
  with bpy.context.temp_override(window=window,area=area,region=next(r for r in area.regions if r.type=='WINDOW')):bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP',iterations=1);bpy.ops.screen.screenshot(filepath=str(O/f'ui-{sequence}.png'))
  (O/f'state-{sequence}.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8');(O/'state.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
 def tick():
  global sequence,last,first
  try:
   if first:first=False;next(r for r in area.regions if r.type=='UI').active_panel_category='Building Creator';area.tag_redraw();return .8
   request=O/'request.json'
   if request.exists():
    q=json.loads(request.read_text(encoding='utf8'));n=q['sequence']
    # Do not activate another app or discard an in-progress preview if the
    # private window unexpectedly becomes foreground. Wait before any input.
    if foreground_pid()==os.getpid():
     evidence=O/f'foreground-wait-{n}.json'
     if not evidence.exists():evidence.write_text(json.dumps({'sequence':n,'input_not_sent':True,'no_OS_focus_action':True}),encoding='utf8')
     return .3
    if (O/f'foreground-wait-{n}.json').exists():(O/f'foreground-resumed-{n}.json').write_text(json.dumps({'sequence':n,'foreground_changed_without_OS_control':True}),encoding='utf8')
    request.unlink();sequence=n
    for event in q.get('events',[]):
     assert event.get('value') in ('PRESS','RELEASE','NOTHING') and not set(event)-{'type','value','unicode','x','y','shift','ctrl','alt','oskey','hyper'}
     window.event_simulate(**event)
    return .6
   if generation_running() or bpy.data.scenes[NAME].bc_environment.busy or thumbnail_jobs.busy():return .1
   if sequence!=last:observe();last=sequence
   return .2
  except BaseException:(O/'error.txt').write_text(traceback.format_exc(),encoding='utf8');sys.stdout.flush();sys.stderr.flush();os._exit(1)
 bpy.app.timers.register(tick,first_interval=1)
except BaseException:
 O=Path(sys.argv[sys.argv.index('--')+1]);(O/'startup-error.txt').write_text(traceback.format_exc(),encoding='utf8');sys.stdout.flush();sys.stderr.flush();os._exit(1)
