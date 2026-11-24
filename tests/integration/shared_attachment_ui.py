"""Explicit shared-neighbor topology/coedit in a private hidden Blender window."""
from pathlib import Path
import bpy,sys,os,json,time,hashlib,traceback,tempfile,ctypes
from ctypes import wintypes
try:
 O=Path(sys.argv[sys.argv.index('--')+1]).resolve();E=O.parent;R=Path(__file__).resolve().parents[2]
 assert Path(tempfile.gettempdir()).resolve()==(O/'private-temp').resolve()
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path[:]=[v for v in sys.path if Path(v or '.').resolve()!=(R/'src').resolve()];sys.path.insert(0,str(installed.parent))
 import building_creator
 assert building_creator.bl_info['version']==(0,8,59) and Path(building_creator.__file__).resolve().is_relative_to(installed)
 building_creator.register()
 from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
 from building_creator.blender.adapters.city import load_city
 from building_creator.blender.village_runtime import verify_capture,commit_steps
 from building_creator.blender import runtime,thumbnail_jobs
 from building_creator.operators.jobs import generation_running
 from building_creator.operators.parcels import _drafts
 from building_creator.operators.fences import _drafts as fence_drafts
 from building_creator.validation.reconciliation import reconcile
 from building_creator.core.frames import point
 from building_creator.core.values import digest
 from building_creator.generators.environment import EnvironmentGenerator
 from building_creator.core.contracts.generation import PlanDiffService
 sample=E/'ui-yard-cut-seam/YardCut.blend'
 assert hashlib.sha256(sample.read_bytes()).hexdigest()=='cda6f0fda3297d24787936f65985e28d68a2cc3925b794ebb953806160ef9d1f'
 with bpy.data.libraries.load(str(sample),link=False) as (src,dst):dst.scenes=src.scenes;dst.texts=src.texts
 for text in dst.texts:
  if text:text.use_fake_user=True
 saved=json.loads((E/'ui-yard-cut-seam/saved.json').read_text(encoding='utf8'))
 sc=next(v for v in dst.scenes if v.name==saved['scene']);sc.name='BC Shared boundary integrated UI';NAME=sc.name;window=bpy.context.window;window.scene=sc
 env=load_environment(sc);city=load_city(sc);verify_capture(sc,env,city);previous=load_environment_plan(sc);fresh=EnvironmentGenerator().generate(env)
 assert fresh.input_hash==previous.input_hash and fresh.hash==previous.hash and {v.component_id:v.payload_json for v in fresh.components}=={v.component_id:v.payload_json for v in previous.components} and not PlanDiffService().diff(previous,fresh).changes
 before58=env.to_dict();old_city_raw=sc['bc_city_document'];prepared=json.loads((E/'ui-yard-cut-seam/fixture.json').read_text(encoding='utf8'));vid=prepared['owner_id'];region=prepared['region_id'];s=sc.bc_environment
 roads=[k for k,r in env.data['roads'].items() if r['owner_id']==vid];assert len(roads)==1;road_id=roads[0]
 def publish(p):
  source=load_environment(sc);town=load_city(sc)
  with runtime.MutationGuard():
   for _ in commit_steps(sc,source,p['environment'],town,p['city'],input_validator=p.get('validate'),prepared_environment=p.get('preparation')):pass
 from building_creator.blender.parcel_runtime import proposal as parcel_proposal
 s.region_selection_id=region;s.parcel_operation='FRONTAGE';s.frontage_road_id=road_id;s.frontage_first=0;s.frontage_last=0;s.frontage_side='RIGHT';s.frontage_offset=8;s.frontage_count=3;s.frontage_width=16;s.frontage_depth=20;s.frontage_setback=5;s.frontage_gap=0;s.frontage_boundary=0;s.frontage_entry=0;s.parcel_name='Shared topology fixture';s.parcel_joint_ids='[]'
 q=parcel_proposal(sc);assert not q['blocked'],q['report'];publish(q);pids=[r['parcel_id'] for r in q['report']];assert len(pids)==3;controlled=dict(zip(('A','B','C'),pids));fence_ids={}
 from building_creator.blender.fence_runtime import proposal as fence_proposal
 for label,pa,pb in [('AB',pids[0],pids[1]),('BC',pids[1],pids[2])]:
  env=load_environment(sc);a,b=[env.data['parcels'][pid]['polygon'] for pid in (pa,pb)];pairs=[]
  for i,(x,y) in enumerate(zip(a,a[1:]+a[:1])):
   for j,(u,v) in enumerate(zip(b,b[1:]+b[:1])):
    if x==v and y==u:pairs.append((i,j))
  assert len(pairs)==1,(pa,pb,pairs)
  s.fence_shared=True;s.fence_shared_id='';s.fence_parcel_id=pa;s.fence_edge=pairs[0][0];s.fence_shared_parcel_id=pb;s.fence_shared_edge=pairs[0][1];s.fence_shared_confirm_ids='[]';s.fence_action='CREATE';s.fence_gate='NONE';s.fence_kit='METAL';s.fence_material='DARK';s.fence_height=1.2;s.fence_shared_inset=0;s.fence_mode='FOLLOW';s.fence_omitted=False
  q=fence_proposal(sc);assert not q['blocked'],q['report'];publish(q);fence_ids[label]=q['report']['fence_id']
 env=load_environment(sc);city=load_city(sc);assert old_city_raw==sc['bc_city_document'];assert all(before58[k]==env.data[k] for k in before58 if k not in ('revision','parcels','fences'))
 assert all(env.data['parcels'][k]==v for k,v in before58['parcels'].items());assert all(env.data['fences'][k]==v for k,v in before58['fences'].items())
 s.fence_shared_id=fence_ids['AB'];s.fence_parcel_id=pids[0];s.parcel_selection_id=pids[0];s.parcel_merge_selection_id='';s.parcel_operation='SPLIT';s.parcel_joint_ids='[]'
 poly=env.data['parcels'][pids[0]]['polygon'];cut_y=sum(v[1] for v in poly)/len(poly)+.375;crossings=[]
 for i,(a,b) in enumerate(zip(poly,poly[1:]+poly[:1])):
  if min(a[1],b[1])<cut_y<max(a[1],b[1]):crossings.append((i+1,(cut_y-a[1])/(b[1]-a[1])))
 assert len(crossings)==2;(s.parcel_cut_edge_a,s.parcel_cut_t_a),(s.parcel_cut_edge_b,s.parcel_cut_t_b)=crossings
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
 area=next(a for a in window.screen.areas if a.type=='VIEW_3D');area.spaces.active.show_region_ui=True;rv=area.spaces.active.region_3d;rv.view_location=(7985,0,0);rv.view_distance=115;rv.view_rotation=(.92,.38,0,0);rv.view_perspective='ORTHO'
 import addon as private_mcp
 private_mcp.register();private_mcp._blendermcp_unregister_auto_start()
 for scene in bpy.data.scenes:
  scene.blendermcp_auto_start_server=False
  for field in ('polyhaven','hyper3d','sketchfab','polypizza','hunyuan3d'):setattr(scene,'blendermcp_use_'+field,False)
 server=private_mcp.BlenderMCPServer(host='127.0.0.1',port=0);server.start();assert server.running
 (O/'mcp-endpoint.json').write_text(json.dumps({'pid':os.getpid(),'host':'127.0.0.1','port':server.socket.getsockname()[1],'scope':'private test process only','private_root':str(O),'addon_path':private_mcp.__file__},indent=2),encoding='utf8')
 manifest=json.loads((E/'shared-attachment-source.json').read_text(encoding='utf8'));assert all(hashlib.sha256((installed/n).read_bytes()).hexdigest()==sha for n,sha in manifest['files'].items())
 (O/'fixture.json').write_text(json.dumps({'prepared_API_not_UI':True,'source_sample':str(sample),'source_sample_sha256':hashlib.sha256(sample.read_bytes()).hexdigest(),'source_sha256':manifest['source_sha256'],'owner_id':vid,'region_id':region,'road_id':road_id,'parcel_ids':controlled,'fence_ids':fence_ids,'cut_y':cut_y,'source_road_and_old_buildings_unchanged':True,'scope':'Source58integration retains18buildings689plants and oldpaving/cutjoins. API creates3adjacent road-frontage testparcels below fixedroad and2legacy sharedwalls via existing proposals/transactions. API configures target/chord; actual UI must explicitly select neighbor, split/merge, confirm all physical wall members and coedit. No API topology/style after fixture. Not FWM or formal performance.'},ensure_ascii=False,indent=2),encoding='utf8')
 def foreground_pid():
  u=ctypes.windll.user32;u.GetForegroundWindow.restype=wintypes.HWND;pid=wintypes.DWORD();u.GetWindowThreadProcessId(u.GetForegroundWindow(),ctypes.byref(pid));return pid.value
 approved_docs={sc['bc_environment_document']:env.to_dict()}
 sequence=0;last=-1;first=True;pending=[];bpy.ops.ed.undo_push(message='Private shared topology fixture')
 def observe():
  current=bpy.data.scenes[NAME];e=load_environment(current);settings=current.bc_environment
  draft=_drafts.get(current.as_pointer());fdraft=fence_drafts.get(current.as_pointer());pp=draft['proposal'] if draft else None
  for candidate in (pp,fdraft):
   if candidate:approved_docs[candidate['environment'].dumps()]=candidate['environment'].to_dict()
  assert current['bc_environment_document'] in approved_docs
  assert e.data==approved_docs[current['bc_environment_document']]
  assert city_raw==current['bc_city_document']
  for category in ('grounds','regions','roads','road_junctions','vegetation','strokes','frames','villages','facilities','utility_spans','sites'):
   assert (category in baseline,baseline.get(category))==(category in e.data,e.data.get(category)),category
  assert all(e.data['parcels'].get(k)==v for k,v in baseline['parcels'].items() if k!=controlled['A'])
  assert all(e.data['fences'].get(k)==v for k,v in baseline['fences'].items() if k!=fence_ids['AB'])
  assert bps_hash=={t.get('bc_building_id'):hashlib.sha256(t.as_string().encode()).hexdigest() for t in bpy.data.texts if t.get('bc_role')=='blueprint'}
  plan=load_environment_plan(current);assert not reconcile(plan,EnvironmentAdapter(current).bindings(e.building_id))
  native={}
  for label,fid in fence_ids.items():
   entries=[v for v in plan.components if v.component['semantic'].startswith('fence:'+fid+':')];items={}
   for entry in entries:
    matches=[o for o in current.objects if o.get('bc_environment_component')==entry.component_id];assert len(matches)==1;obj=matches[0]
    items[entry.component_id]={'object_pointer':obj.as_pointer(),'mesh_pointer':obj.data.as_pointer(),'native_facts':digest(facts(obj))}
   native[label]={'fence':e.data['fences'].get(fid),'components':items}
  result={'sequence':sequence,'pid':os.getpid(),'source_sha256':manifest['source_sha256'],'loaded_path':building_creator.__file__,'all_loaded_modules_installed':all(Path(m.__file__).resolve().is_relative_to(installed) for n,m in sys.modules.items() if n.startswith('building_creator') and getattr(m,'__file__',None)),'raw':{k:current.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan')},'fence_native':native,'preview':pp['report'] if pp else None,'fence_preview':fdraft['report'] if fdraft else None,'blocked':bool((pp and pp.get('blocked')) or (fdraft and fdraft.get('blocked'))),'settings':{'action':settings.parcel_operation,'parcel_id':settings.parcel_selection_id,'merge_id':settings.parcel_merge_selection_id,'joint_ids':settings.parcel_joint_ids,'shared_id':settings.fence_shared_id,'shared_confirm_ids':settings.fence_shared_confirm_ids,'fence_action':settings.fence_action,'fence_height':settings.fence_height,'fence_kit':settings.fence_kit},'message':settings.message,'existing_authorities_and_Blueprints_exact':True,'foreground_pid':foreground_pid(),'preparation_calls':len(observed_prepares),'display_reads':list(display_reads)}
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
