"""Private installed UI: occupied split and independent-fence merge, no OS input."""
from pathlib import Path
import bpy,sys,os,json,time,hashlib,traceback,tempfile,ctypes
from ctypes import wintypes
try:
 O=Path(sys.argv[sys.argv.index('--')+1]).resolve();E=O.parent;R=Path(__file__).resolve().parents[2]
 assert Path(tempfile.gettempdir()).resolve()==(O/'private-temp').resolve()
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path.insert(0,str(installed.parent))
 import building_creator
 assert building_creator.bl_info['version']==(0,8,52) and Path(building_creator.__file__).resolve().is_relative_to(installed)
 building_creator.register()
 from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
 from building_creator.blender.adapters.city import load_city
 from building_creator.blender.village_runtime import verify_capture,commit_steps
 from building_creator.blender import runtime,thumbnail_jobs
 from building_creator.operators.jobs import generation_running
 from building_creator.operators.parcels import _drafts
 from building_creator.validation.reconciliation import reconcile
 from building_creator.core.frames import point
 sample=E/'ui-fence-topology-support-corrected/FenceTopology.blend'
 assert hashlib.sha256(sample.read_bytes()).hexdigest()=='a0f7eb0866649878ada42a84ebc410dbc9abdab2fd6a4a935732ab6717731eb4'
 with bpy.data.libraries.load(str(sample),link=False) as (src,dst):dst.scenes=src.scenes;dst.texts=src.texts
 for text in dst.texts:
  if text:text.use_fake_user=True
 sc=next(s for s in dst.scenes if s.name.startswith('BC Fence topology') and load_environment(s));sc.name='BC Fence topology integrated UI';NAME=sc.name;window=bpy.context.window;window.scene=sc
 old=load_environment(sc);town=load_city(sc);verify_capture(sc,old,town)
 from building_creator.generators.environment import EnvironmentGenerator
 previous=load_environment_plan(sc);fresh=EnvironmentGenerator().generate(old)
 assert fresh.input_hash==previous.input_hash and [(e.component_id,e.payload_json) for e in fresh.components]==[(e.component_id,e.payload_json) for e in previous.components]
 prepared=json.loads((E/'ui-fence-topology-support-corrected/fixture.json').read_text(encoding='utf8'));vid=prepared['owner_id'];a=prepared['parcel_ids']['A'];b=prepared['parcel_ids']['B']
 child=next(k for k,p in old.data['parcels'].items() if p['owner_id']==vid and k not in (a,b))
 # Explicit API preparation, not native UI: restore the gate's authoritative
 # fraction to0.5 through the existing fence edit transaction. The subsequent
 # actual UI merge must retain this value exactly on its unchanged front edge.
 f=next(f for f in old.data['fences'].values() if f['parcel_id']==a and f.get('gate'));edge=f['edges'][f['gate']['edge_id']]
 from building_creator.core.fences import ordered_edges
 gate_index=next(i for i,(eid,_) in enumerate(ordered_edges(old.data['parcels'][a],f)) if eid==f['gate']['edge_id'])
 s=sc.bc_environment;s.fence_shared=False;s.fence_parcel_id=a;s.fence_action='EDIT';s.fence_edge=gate_index;s.fence_scope='EDGE';s.fence_gate=f['gate']['kind'];s.fence_site_id=f['gate']['site_id'];s.fence_gate_width=f['gate']['width'];s.fence_gate_position=.5;s.fence_opened=f['gate']['opened']
 s.fence_kit=edge['kit'];s.fence_material=edge['material'];s.fence_height=edge['height'];s.fence_inset=edge['inset'];s.fence_mode=edge['mode'];s.fence_omitted=edge['omitted']
 from building_creator.blender.fence_runtime import proposal as fence_proposal
 p=fence_proposal(sc);assert not p['blocked'],p['report']
 with runtime.MutationGuard():
  for value in commit_steps(sc,old,p['environment'],town,p['city'],input_validator=p['validate']):
   if value=='WAIT':time.sleep(.001)
 env=load_environment(sc);city=load_city(sc);verify_capture(sc,env,city)
 assert next(f['gate']['position'] for f in env.data['fences'].values() if f['parcel_id']==a and f.get('gate'))==.5
 controlled={'A':a,'merged_B':b,'back':child};region=env.data['parcels'][a]['region_id'];s.region_selection_id=region;s.parcel_selection_id=a;s.parcel_operation='MERGE';s.parcel_merge_selection_id=child
 baseline=env.to_dict();city_raw=sc['bc_city_document'];bps_hash={t.get('bc_building_id'):hashlib.sha256(t.as_string().encode()).hexdigest() for t in bpy.data.texts if t.get('bc_role')=='blueprint'}
 for cls in list(building_creator._registered):
  if isinstance(cls,type) and issubclass(cls,bpy.types.Panel) and cls.bl_space_type=='VIEW_3D' and cls.__name__!='BC_PT_parcels' and cls.is_registered:bpy.utils.unregister_class(cls)
 bpy.context.preferences.edit.use_global_undo=True;bpy.context.preferences.view.show_splash=False
 area=next(a for a in window.screen.areas if a.type=='VIEW_3D');area.spaces.active.show_region_ui=True;rv=area.spaces.active.region_3d;rv.view_location=(7985,16,0);rv.view_distance=95;rv.view_rotation=(.92,.38,0,0);rv.view_perspective='ORTHO'
 import addon as private_mcp
 private_mcp.register();private_mcp._blendermcp_unregister_auto_start()
 for scene in bpy.data.scenes:
  scene.blendermcp_auto_start_server=False
  for field in ('polyhaven','hyper3d','sketchfab','polypizza','hunyuan3d'):setattr(scene,'blendermcp_use_'+field,False)
 server=private_mcp.BlenderMCPServer(host='127.0.0.1',port=0);server.start();assert server.running
 (O/'mcp-endpoint.json').write_text(json.dumps({'pid':os.getpid(),'host':'127.0.0.1','port':server.socket.getsockname()[1],'scope':'private test process only','private_root':str(O),'addon_path':private_mcp.__file__},indent=2),encoding='utf8')
 manifest=json.loads((E/'fence-topology-source.json').read_text(encoding='utf8'));assert all(hashlib.sha256((installed/n).read_bytes()).hexdigest()==sha for n,sha in manifest['files'].items())
 (O/'fixture.json').write_text(json.dumps({'prepared_API_not_UI':True,'source_sample':str(sample),'source_sha256':manifest['source_sha256'],'owner_id':vid,'region_id':region,'parcel_ids':controlled,'scope':'Intermediate32e UI sample retains18buildings/689rows. Final-source focused UI remerges the occupied A and its back fragment, retaining the exact0.5 gate fraction. API reset/preparation is distinct from native UI. Not F/W/M.'},indent=2),encoding='utf8')
 def foreground_pid():
  u=ctypes.windll.user32;u.GetForegroundWindow.restype=wintypes.HWND;pid=wintypes.DWORD();u.GetWindowThreadProcessId(u.GetForegroundWindow(),ctypes.byref(pid));return pid.value
 sequence=0;last=-1;first=True;pending=[];bpy.ops.ed.undo_push(message='Private topology fixture')
 def observe():
  current=bpy.data.scenes[NAME];e=load_environment(current);assert city_raw==current['bc_city_document']
  for category in ('grounds','regions','roads','road_junctions','sites','vegetation','strokes','frames','villages','facilities','utility_spans'):
   assert (category in baseline,baseline.get(category))==(category in e.data,e.data.get(category)),category
  for category in ('parcels','fences'):
   assert {k:v for k,v in baseline[category].items() if v['owner_id']!=vid}=={k:v for k,v in e.data[category].items() if v['owner_id']!=vid},category
  assert bps_hash=={t.get('bc_building_id'):hashlib.sha256(t.as_string().encode()).hexdigest() for t in bpy.data.texts if t.get('bc_role')=='blueprint'}
  assert not reconcile(load_environment_plan(current),EnvironmentAdapter(current).bindings(e.building_id))
  draft=_drafts.get(current.as_pointer());settings=current.bc_environment
  result={'sequence':sequence,'pid':os.getpid(),'source_sha256':manifest['source_sha256'],'loaded_path':building_creator.__file__,'all_loaded_modules_installed':all(Path(v.__file__).resolve().is_relative_to(installed) for n,v in sys.modules.items() if n.startswith('building_creator') and getattr(v,'__file__',None)),'raw':{k:current.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan')},'controlled_parcels':{k:v for k,v in e.data['parcels'].items() if v['owner_id']==vid},'controlled_fences':{k:v for k,v in e.data['fences'].items() if v['owner_id']==vid},'preview':draft['proposal']['report'] if draft else None,'blocked':draft['proposal'].get('blocked',False) if draft else False,'settings':{'action':settings.parcel_operation,'parcel_id':settings.parcel_selection_id,'merge_id':settings.parcel_merge_selection_id},'message':settings.message,'other_authorities_existing_buildings_and_Blueprints_exact':True,'foreground_pid':foreground_pid()}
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
