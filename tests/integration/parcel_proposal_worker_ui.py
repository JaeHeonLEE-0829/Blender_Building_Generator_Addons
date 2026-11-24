"""Private installed UI: occupied split and independent-fence merge, no OS input."""
from pathlib import Path
import bpy,sys,os,json,time,hashlib,traceback,tempfile,ctypes
from ctypes import wintypes
try:
 O=Path(sys.argv[sys.argv.index('--')+1]).resolve();E=O.parent;R=Path(__file__).resolve().parents[2]
 assert Path(tempfile.gettempdir()).resolve()==(O/'private-temp').resolve()
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path.insert(0,str(installed.parent))
 import building_creator
 assert building_creator.bl_info['version']==(0,8,55) and Path(building_creator.__file__).resolve().is_relative_to(installed)
 building_creator.register()
 from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
 from building_creator.blender.adapters.city import load_city
 from building_creator.blender.village_runtime import verify_capture,commit_steps
 from building_creator.blender import runtime,thumbnail_jobs
 from building_creator.operators.jobs import generation_running
 from building_creator.operators.parcels import _drafts
 from building_creator.validation.reconciliation import reconcile
 from building_creator.core.frames import point
 sample=E/'ui-fence-topology-gate-target-corrected/FenceTopologyGateStable.blend'
 assert hashlib.sha256(sample.read_bytes()).hexdigest()=='8d81f94523eb019dda5397a1ef485a199b2b2140899bed8699913a3389f94540'
 with bpy.data.libraries.load(str(sample),link=False) as (src,dst):dst.scenes=src.scenes;dst.texts=src.texts
 for text in dst.texts:
  if text:text.use_fake_user=True
 sc=next(s for s in dst.scenes if s.name.startswith('BC Fence topology') and load_environment(s));sc.name='BC Fence topology integrated UI';NAME=sc.name;window=bpy.context.window;window.scene=sc
 env=load_environment(sc);city=load_city(sc);verify_capture(sc,env,city)
 from building_creator.generators.environment import EnvironmentGenerator
 previous=load_environment_plan(sc);fresh=EnvironmentGenerator().generate(env)
 assert fresh.input_hash==previous.input_hash and [(e.component_id,e.payload_json) for e in fresh.components]==[(e.component_id,e.payload_json) for e in previous.components]
 prepared=json.loads((E/'ui-fence-topology-gate-target-corrected/fixture.json').read_text(encoding='utf8'));vid=prepared['owner_id'];a=prepared['parcel_ids']['A'];b=prepared['parcel_ids']['merged_B']
 controlled={'A':a,'merged_B':b};region=env.data['parcels'][a]['region_id'];s=sc.bc_environment;s.region_selection_id=region;s.parcel_selection_id=a;s.parcel_operation='SPLIT'
 poly=env.data['parcels'][a]['polygon'];crossings=[]
 for i,(p,q) in enumerate(zip(poly,poly[1:]+poly[:1])):
  if min(p[1],q[1])<23<max(p[1],q[1]):crossings.append((i+1,(23-p[1])/(q[1]-p[1])))
 assert len(crossings)==2,crossings
 (s.parcel_cut_edge_a,s.parcel_cut_t_a),(s.parcel_cut_edge_b,s.parcel_cut_t_b)=crossings
 # Observational wrapper: same producer/arguments/result, no state/seed/ID edits.
 from building_creator.blender import environment_runtime as er,village_runtime as vr
 real_prepare=er.prepare_environment;observed_prepares=[]
 def counted_prepare(*args,**kwargs):
  row={'call':len(observed_prepares)+1,'status':'STARTED','thread':__import__('threading').get_ident()};observed_prepares.append(row);started=time.perf_counter()
  try:
   result=real_prepare(*args,**kwargs);row['status']='RETURNED';return result
  finally:row['seconds']=time.perf_counter()-started
 er.prepare_environment=counted_prepare;vr.prepare_environment=counted_prepare
 baseline=env.to_dict();city_raw=sc['bc_city_document'];bps_hash={t.get('bc_building_id'):hashlib.sha256(t.as_string().encode()).hexdigest() for t in bpy.data.texts if t.get('bc_role')=='blueprint'}
 # API presentation setup only: all environment panels remain registered;
 # keep the parcel panel first/open for actual native editing.
 from building_creator.blender import display_environment as display
 display_reads=[];panel_draws={};panel_polls={}
 original_reader=display._reads.reader
 def counted_read(raw):
  import threading
  start=time.perf_counter();value=original_reader(raw)
  display_reads.append({'raw_sha256':hashlib.sha256(raw.encode()).hexdigest(),'raw_characters':len(raw),'thread':threading.get_ident(),'seconds':time.perf_counter()-start});return value
 display._reads.reader=counted_read
 def instrument_panel(cls):
  original=cls.draw;original_poll=cls.poll.__func__
  def draw(self,context):
   panel_draws[cls.__name__]=panel_draws.get(cls.__name__,0)+1
   return original(self,context)
  def poll(panel,context):
   panel_polls[cls.__name__]=panel_polls.get(cls.__name__,0)+1
   return original_poll(panel,context)
  cls.draw=draw;cls.poll=classmethod(poll)
 for cls in list(building_creator._registered):
  if isinstance(cls,type) and issubclass(cls,bpy.types.Panel) and cls.bl_space_type=='VIEW_3D' and cls.is_registered:
   bpy.utils.unregister_class(cls)
   if cls.__module__.startswith('building_creator.ui.panels') and hasattr(cls.draw,'__wrapped__'):
    cls.bl_options=set() if cls.__name__=='BC_PT_parcels' else {'DEFAULT_CLOSED'}
    if cls.__name__=='BC_PT_parcels':cls.bl_order=-1000
    instrument_panel(cls);bpy.utils.register_class(cls)
 bpy.context.preferences.edit.use_global_undo=True;bpy.context.preferences.view.show_splash=False
 area=next(a for a in window.screen.areas if a.type=='VIEW_3D');area.spaces.active.show_region_ui=True;rv=area.spaces.active.region_3d;rv.view_location=(7985,16,0);rv.view_distance=95;rv.view_rotation=(.92,.38,0,0);rv.view_perspective='ORTHO'
 import addon as private_mcp
 private_mcp.register();private_mcp._blendermcp_unregister_auto_start()
 for scene in bpy.data.scenes:
  scene.blendermcp_auto_start_server=False
  for field in ('polyhaven','hyper3d','sketchfab','polypizza','hunyuan3d'):setattr(scene,'blendermcp_use_'+field,False)
 server=private_mcp.BlenderMCPServer(host='127.0.0.1',port=0);server.start();assert server.running
 (O/'mcp-endpoint.json').write_text(json.dumps({'pid':os.getpid(),'host':'127.0.0.1','port':server.socket.getsockname()[1],'scope':'private test process only','private_root':str(O),'addon_path':private_mcp.__file__},indent=2),encoding='utf8')
 manifest=json.loads((E/'parcel-proposal-source.json').read_text(encoding='utf8'));assert all(hashlib.sha256((installed/n).read_bytes()).hexdigest()==sha for n,sha in manifest['files'].items())
 (O/'fixture.json').write_text(json.dumps({'prepared_API_not_UI':True,'source_sample':str(sample),'source_sha256':manifest['source_sha256'],'owner_id':vid,'region_id':region,'parcel_ids':controlled,'scope':'Accepted52sample retains18buildings/689rows. Native UI55tests asynchronous preview cancellation and positive occupied split/confirm/UndoRedo; pure computation worker and actual support/native validators separate, with counted worker display reads and actual preparation calls across preview/cancel/newpreview/commit. API load/selection/setup distinct from native UI. No formal latency or F/W/M pass.'},indent=2),encoding='utf8')
 def foreground_pid():
  u=ctypes.windll.user32;u.GetForegroundWindow.restype=wintypes.HWND;pid=wintypes.DWORD();u.GetWindowThreadProcessId(u.GetForegroundWindow(),ctypes.byref(pid));return pid.value
 sequence=0;last=-1;first=True;pending=[];approved_refs={};bpy.ops.ed.undo_push(message='Private topology fixture')
 def observe():
  current=bpy.data.scenes[NAME];e=load_environment(current);assert city_raw==current['bc_city_document']
  draft=_drafts.get(current.as_pointer())
  if draft:
   for change in draft['proposal']['report']:
    for ref in change.get('references',[]):approved_refs[ref['site_id']]=ref['after']
  from copy import deepcopy
  expected_sites=deepcopy(baseline['sites'])
  for sid,value in e.data['sites'].items():
   if value.get('parcel_id')!=expected_sites[sid].get('parcel_id'):
    assert sid in approved_refs and value['parcel_id']==approved_refs[sid],sid
    assert e.data['parcels'][value['parcel_id']]['owner_id']==vid,sid
    expected_sites[sid]['parcel_id']=value['parcel_id']
  assert expected_sites==e.data['sites'],'Only explicit preview site.parcel_id mapping is permitted; every other site value stays exact'
  for category in ('grounds','regions','roads','road_junctions','vegetation','strokes','frames','villages','facilities','utility_spans'):
   assert (category in baseline,baseline.get(category))==(category in e.data,e.data.get(category)),category
  for category in ('parcels','fences'):
   assert {k:v for k,v in baseline[category].items() if v['owner_id']!=vid}=={k:v for k,v in e.data[category].items() if v['owner_id']!=vid},category
  assert bps_hash=={t.get('bc_building_id'):hashlib.sha256(t.as_string().encode()).hexdigest() for t in bpy.data.texts if t.get('bc_role')=='blueprint'}
  assert not reconcile(load_environment_plan(current),EnvironmentAdapter(current).bindings(e.building_id))
  draft=_drafts.get(current.as_pointer());settings=current.bc_environment
  result={'display_reads':list(display_reads),'panel_draws':dict(panel_draws),'panel_polls':dict(panel_polls),'main_thread':__import__('threading').get_ident(),'sequence':sequence,'preparation_calls':len(observed_prepares),'preparation_observations':list(observed_prepares),'pid':os.getpid(),'source_sha256':manifest['source_sha256'],'loaded_path':building_creator.__file__,'all_loaded_modules_installed':all(Path(v.__file__).resolve().is_relative_to(installed) for n,v in sys.modules.items() if n.startswith('building_creator') and getattr(v,'__file__',None)),'raw':{k:current.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan')},'controlled_parcels':{k:v for k,v in e.data['parcels'].items() if v['owner_id']==vid},'controlled_fences':{k:v for k,v in e.data['fences'].items() if v['owner_id']==vid},'preview':draft['proposal']['report'] if draft else None,'blocked':draft['proposal'].get('blocked',False) if draft else False,'settings':{'action':settings.parcel_operation,'parcel_id':settings.parcel_selection_id,'merge_id':settings.parcel_merge_selection_id},'attachment_details':settings.parcel_attachment_details,'message':settings.message,'other_authorities_existing_buildings_and_Blueprints_exact':True,'foreground_pid':foreground_pid()}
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
