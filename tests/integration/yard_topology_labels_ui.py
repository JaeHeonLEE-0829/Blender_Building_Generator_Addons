"""Installed parcel menu labels, native hidden-window input; no OS control."""
from pathlib import Path
import bpy,sys,os,json,hashlib,traceback,tempfile,ctypes
from ctypes import wintypes
try:
 O=Path(sys.argv[sys.argv.index('--')+1]).resolve();E=O.parent
 assert Path(tempfile.gettempdir()).resolve()==(O/'private-temp').resolve()
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path.insert(0,str(installed.parent))
 import building_creator
 assert building_creator.bl_info['version']==(0,8,56) and Path(building_creator.__file__).resolve().is_relative_to(installed)
 building_creator.register()
 from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
 from building_creator.blender.village_runtime import verify_capture
 from building_creator.blender.adapters.city import load_city
 from building_creator.operators.jobs import generation_running
 from building_creator.operators.parcels import _drafts
 from building_creator.core.values import digest
 from building_creator.validation.reconciliation import reconcile
 saved=json.loads((E/'ui-yard-topology/saved.json').read_text(encoding='utf8'));sample=Path(saved['path'])
 assert hashlib.sha256(sample.read_bytes()).hexdigest()==saved['sha256']
 with bpy.data.libraries.load(str(sample),link=False) as (src,dst):dst.scenes=src.scenes;dst.texts=src.texts
 for text in dst.texts:
  if text:text.use_fake_user=True
 sc=next(s for s in dst.scenes if s.name==saved['scene']);window=bpy.context.window;window.scene=sc;NAME=sc.name
 env=load_environment(sc);city=load_city(sc);verify_capture(sc,env,city)
 raw={k:sc.get(k) for k in saved['raw']};assert raw==saved['raw']
 native={o.get('bc_environment_component'):digest(facts(o)) for o in sc.objects if o.get('bc_environment_component')};assert native==saved['native']
 bps={t.get('bc_building_id'):hashlib.sha256(t.as_string().encode()).hexdigest() for t in bpy.data.texts if t.get('bc_role')=='blueprint'};assert bps==saved['Blueprint_hashes']
 from building_creator.blender.property_groups.environment import parcel_items
 target='parcel_62850166-91ee-4fb5-a466-c3cb9b317039';assert target in env.data['parcels']
 s=sc.bc_environment;s.parcel_selection_id=target;s.parcel_operation='MERGE'
 items=parcel_items(s,None);assert len({v[1] for v in items})==len(items)
 assert all(v[2]==v[0] and (v[0][-8:]+' · ') in v[1] for v in items[1:])
 same=[v for v in items[1:] if env.data['parcels'][v[0]]['name']==env.data['parcels'][target]['name']];assert len(same)>=2 and len({v[1] for v in same})==len(same)
 # Focused fallback fixture only: collisions must show the full ID rather
 # than an ambiguous suffix. No authority, settings or real scene mutation.
 from types import SimpleNamespace
 from building_creator.blender import display_environment as display
 original_load=display.load_environment
 try:
  display.load_environment=lambda _:SimpleNamespace(data={'parcels':{'parcel_A_same-end':{'name':'same','owner_id':'scene'},'parcel_B_same-end':{'name':'same','owner_id':'scene'}},'villages':{}})
  collision=parcel_items(s,None);assert [v[1].split(' · ')[0] for v in collision[1:]]==['parcel_A_same-end','parcel_B_same-end']
 finally:display.load_environment=original_load
 from building_creator.blender import thumbnail_jobs
 for cls in list(building_creator._registered):
  if isinstance(cls,type) and issubclass(cls,bpy.types.Panel) and cls.bl_space_type=='VIEW_3D' and cls.is_registered:
   bpy.utils.unregister_class(cls)
   if cls.__module__.startswith('building_creator.ui.panels'):
    cls.bl_options=set() if cls.__name__=='BC_PT_parcels' else {'DEFAULT_CLOSED'}
    if cls.__name__=='BC_PT_parcels':cls.bl_order=-1000
   bpy.utils.register_class(cls)
 bpy.context.preferences.view.show_splash=False
 area=next(a for a in window.screen.areas if a.type=='VIEW_3D');area.spaces.active.show_region_ui=True;rv=area.spaces.active.region_3d;rv.view_location=(7985,16,0);rv.view_distance=95;rv.view_rotation=(.92,.38,0,0);rv.view_perspective='ORTHO'
 import addon as private_mcp
 private_mcp.register();private_mcp._blendermcp_unregister_auto_start()
 for scene in bpy.data.scenes:
  scene.blendermcp_auto_start_server=False
  for field in ('polyhaven','hyper3d','sketchfab','polypizza','hunyuan3d'):setattr(scene,'blendermcp_use_'+field,False)
 server=private_mcp.BlenderMCPServer(host='127.0.0.1',port=0);server.start();assert server.running
 (O/'mcp-endpoint.json').write_text(json.dumps({'pid':os.getpid(),'host':'127.0.0.1','port':server.socket.getsockname()[1],'scope':'private test process only','private_root':str(O),'addon_path':private_mcp.__file__},indent=2),encoding='utf8')
 manifest=json.loads((E/'yard-topology-source.json').read_text(encoding='utf8'));assert all(hashlib.sha256((installed/n).read_bytes()).hexdigest()==sha for n,sha in manifest['files'].items())
 (O/'fixture.json').write_text(json.dumps({'source_sha256':manifest['source_sha256'],'API_preparation_not_UI':True,'target':target,'items':items,'same_name_items':same,'collision_fixture_full_IDs':True,'source_sample':str(sample),'source_sample_sha256':saved['sha256']},ensure_ascii=False,indent=2),encoding='utf8')
 def foreground_pid():
  u=ctypes.windll.user32;u.GetForegroundWindow.restype=wintypes.HWND;pid=wintypes.DWORD();u.GetWindowThreadProcessId(u.GetForegroundWindow(),ctypes.byref(pid));return pid.value
 sequence=0;last=-1;first=True;pending=[]
 def observe():
  current=bpy.data.scenes[NAME];assert raw=={k:current.get(k) for k in raw};assert native=={o.get('bc_environment_component'):digest(facts(o)) for o in current.objects if o.get('bc_environment_component')}
  assert bps=={t.get('bc_building_id'):hashlib.sha256(t.as_string().encode()).hexdigest() for t in bpy.data.texts if t.get('bc_role')=='blueprint'}
  e=load_environment(current);assert not reconcile(load_environment_plan(current),EnvironmentAdapter(current).bindings(e.building_id));assert not _drafts
  result={'sequence':sequence,'pid':os.getpid(),'source_sha256':manifest['source_sha256'],'loaded_path':building_creator.__file__,'all_loaded_modules_installed':all(Path(v.__file__).resolve().is_relative_to(installed) for n,v in sys.modules.items() if n.startswith('building_creator') and getattr(v,'__file__',None)),'selected':current.bc_environment.parcel_selection_id,'merge_id':current.bc_environment.parcel_merge_selection_id,'raw_and_native_Blueprints_exact':True}
  with bpy.context.temp_override(window=window,area=area,region=next(r for r in area.regions if r.type=='WINDOW')):bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP',iterations=1);bpy.ops.screen.screenshot(filepath=str(O/f'ui-{sequence}.png'))
  (O/f'state-{sequence}.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8');(O/'state.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
 def tick():
  global sequence,last,first,pending
  try:
   if first:first=False;next(r for r in area.regions if r.type=='UI').active_panel_category='Building Creator';area.tag_redraw();return .8
   request=O/'request.json'
   if request.exists() and not pending:
    q=json.loads(request.read_text(encoding='utf8'));sequence=q['sequence'];pending=list(q.get('batches') or [q.get('events',[])]);(O/'pending-native-input.json').write_text(json.dumps({'sequence':sequence,'batch_count':len(pending)}),encoding='utf8');request.unlink()
   if pending:
    if foreground_pid()==os.getpid():return .3
    for event in pending.pop(0):
     assert event.get('value') in ('PRESS','RELEASE','NOTHING') and not set(event)-{'type','value','unicode','x','y','shift','ctrl','alt','oskey','hyper'};window.event_simulate(**event)
    return .2 if pending else .6
   if generation_running() or bpy.data.scenes[NAME].bc_environment.busy or thumbnail_jobs.busy():return .1
   if sequence!=last:observe();last=sequence;(O/'pending-native-input.json').unlink(missing_ok=True)
   return .2
  except BaseException:(O/'error.txt').write_text(traceback.format_exc(),encoding='utf8');sys.stdout.flush();sys.stderr.flush();os._exit(1)
 bpy.app.timers.register(tick,first_interval=1)
except BaseException:
 O=Path(sys.argv[sys.argv.index('--')+1]);(O/'startup-error.txt').write_text(traceback.format_exc(),encoding='utf8');sys.stdout.flush();sys.stderr.flush();os._exit(1)
