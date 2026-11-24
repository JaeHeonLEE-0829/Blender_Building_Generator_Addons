"""Private installed road UI on the intact 18-building/689-plant specimen."""
from pathlib import Path
from copy import deepcopy
import bpy,sys,os,json,time,hashlib,traceback,tempfile,ctypes,threading
from ctypes import wintypes
try:
 O=Path(sys.argv[sys.argv.index('--')+1]).resolve();E=O.parent;R=Path(__file__).resolve().parents[2]
 assert Path(tempfile.gettempdir()).resolve()==(O/'private-temp').resolve()
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path.insert(0,str(installed.parent))
 import building_creator
 assert building_creator.bl_info['version']==(0,8,61) and Path(building_creator.__file__).resolve().is_relative_to(installed)
 building_creator.register()
 from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
 from building_creator.blender.adapters.city import load_city,CityAdapter
 from building_creator.blender.village_runtime import verify_capture
 from building_creator.blender import runtime,thumbnail_jobs,road_runtime,environment_runtime,village_runtime
 from building_creator.operators import roads,road_junctions
 from building_creator.operators.jobs import generation_running
 from building_creator.validation.reconciliation import reconcile
 from building_creator.core.roads import identities
 from building_creator.core.road_curves import controls
 from building_creator.core.frames import point
 from building_creator.core.values import digest
 old_saved=json.loads((E/'ui-asset-spatial-final/saved.json').read_text(encoding='utf8'));sample=Path(old_saved['path'])
 assert hashlib.sha256(sample.read_bytes()).hexdigest()==old_saved['sha256']
 assert bpy.ops.wm.open_mainfile(filepath=str(sample))=={'FINISHED'}
 sc=bpy.data.scenes[old_saved['scene']];sc.name='BC Road worker integrated UI';NAME=sc.name;window=next(iter(bpy.context.window_manager.windows));window.scene=sc
 env=load_environment(sc);city=load_city(sc);verify_capture(sc,env,city)
 main='road_a5ce9032-eca4-4d82-9a43-9a75167c1ee8';main_junction='rjct_c0a1600a-ec34-4a08-969b-d048668f389f';r=env.data['roads'][main];frame=env.data['frames'][r['frame_id']]
 s=sc.bc_environment;s.road_selection_id=main;s.road_region_id=r['region_id'];s.road_action='CURVE';s.road_segment_id=identities(r,main)[1][0]
 r={**r,'point_ids':identities(r,main)[0],'segment_ids':identities(r,main)[1]};a,b=controls(r,s.road_segment_id);s.road_handle_start=point(frame,a);s.road_handle_end=point(frame,b)
 # API fixture only: select existing targets and read their current values.
 s.junction_id=main_junction;j=env.data['road_junctions'][main_junction];s.junction_kind=j['kind'];s.junction_region_id=j['region_id'];s.junction_road_a_id=j['members'][0]['road_id'];s.junction_road_b_id=j['members'][1]['road_id'];s.junction_height=j['center'][2]+frame['origin'][2]
 for tag,rid in (('a',s.junction_road_a_id),('b',s.junction_road_b_id)):
  setattr(s,'junction_width_'+tag,env.data['roads'][rid]['width']);setattr(s,'junction_walk_'+tag,env.data['roads'][rid].get('sidewalk',0))
 baseline=deepcopy(env.data);city_raw=sc['bc_city_document'];initial_raw={k:sc[k] for k in old_saved['authority_raw']};bp={t.get('bc_building_id'):hashlib.sha256(t.as_string().encode()).hexdigest() for t in bpy.data.texts if t.get('bc_role')=='blueprint'}
 assets={t.get('bc_asset_id'):hashlib.sha256(t.as_string().encode()).hexdigest() for t in bpy.data.texts if t.get('bc_role')=='asset'}
 allowed_roads={main,*[m['road_id'] for q in env.data['road_junctions'].values() if q['owner_id']==r['owner_id'] for m in q['members']]}
 allowed_junctions={jid for jid,v in env.data['road_junctions'].items() if v['owner_id']==r['owner_id']}
 manifest=json.loads((E/'road-worker-source.json').read_text(encoding='utf8'));assert all(hashlib.sha256((installed/n).read_bytes()).hexdigest()==h for n,h in manifest['files'].items())
 prepares=[];observations=[];real_prepare=environment_runtime.prepare_environment;real_observed=road_runtime.observed
 def counted_prepare(*a,**kw):
  row={'call':len(prepares)+1,'thread':threading.get_ident(),'status':'STARTED'};prepares.append(row);start=time.perf_counter()
  try:result=real_prepare(*a,**kw);row['status']='RETURNED';return result
  finally:row['seconds']=time.perf_counter()-start
 def counted_observed(*a,**kw):observations.append(threading.get_ident());return real_observed(*a,**kw)
 environment_runtime.prepare_environment=counted_prepare;village_runtime.prepare_environment=counted_prepare;road_runtime.observed=counted_observed
 for cls in list(building_creator._registered):
  if isinstance(cls,type) and issubclass(cls,bpy.types.Panel) and cls.bl_space_type=='VIEW_3D' and cls.is_registered:
   bpy.utils.unregister_class(cls);cls.bl_options=set() if cls.__name__=='BC_PT_roads' else {'DEFAULT_CLOSED'}
   if cls.__name__ in ('BC_PT_roads','BC_PT_road_junctions'):cls.bl_order=-1000 if cls.__name__=='BC_PT_roads' else -999
   bpy.utils.register_class(cls)
 bpy.context.preferences.edit.use_global_undo=True;bpy.context.preferences.view.show_splash=False;area=next(a for a in window.screen.areas if a.type=='VIEW_3D')
 import addon as private_mcp
 private_mcp.register();private_mcp._blendermcp_unregister_auto_start()
 for scene in bpy.data.scenes:
  scene.blendermcp_auto_start_server=False
  for field in ('polyhaven','hyper3d','sketchfab','polypizza','hunyuan3d'):setattr(scene,'blendermcp_use_'+field,False)
 server=private_mcp.BlenderMCPServer(host='127.0.0.1',port=0);server.start();assert server.running
 (O/'mcp-endpoint.json').write_text(json.dumps({'pid':os.getpid(),'host':'127.0.0.1','port':server.socket.getsockname()[1],'scope':'private test process only','private_root':str(O),'addon_path':private_mcp.__file__},indent=2),encoding='utf8')
 (O/'fixture.json').write_text(json.dumps({'source_sha256':manifest['source_sha256'],'source_sample':str(sample),'source_sample_sha256':old_saved['sha256'],'scene':NAME,'API_prepared_not_UI':'Exact saved60 specimen reopened, existing road/junction selected and current controls read. No new geometry or document edits. User must edit parameters/preview/cancel/confirm through actual UI.','main_road_id':main,'main_junction_id':main_junction,'initial_raw':initial_raw,'Blueprint_hashes':bp,'Asset_Text_hashes':assets,'existing_buildings':18,'plant_rows':689,'frame':frame,'allowed_roads':sorted(allowed_roads),'allowed_junctions':sorted(allowed_junctions),'not_FWM_performance':True},ensure_ascii=False,indent=2),encoding='utf8')
 sequence=0;last=-1;first=True;pending=[];last_tick=time.perf_counter();gaps=[]
 def foreground_pid():
  u=ctypes.windll.user32;u.GetForegroundWindow.restype=wintypes.HWND;pid=wintypes.DWORD();u.GetWindowThreadProcessId(u.GetForegroundWindow(),ctypes.byref(pid));return pid.value
 def observe():
  current=bpy.data.scenes[NAME];e=load_environment(current);s=current.bc_environment
  assert current['bc_city_document']==city_raw
  for k in ('grounds','regions','sites','parcels','fences','facilities','vegetation','frames','villages','strokes'):assert e.data[k]==baseline[k],k
  for rid,v in baseline['roads'].items():
   if rid not in allowed_roads:assert e.data['roads'][rid]==v
  for jid,v in baseline['road_junctions'].items():
   if jid not in allowed_junctions:assert e.data['road_junctions'][jid]==v
  assert bp=={t.get('bc_building_id'):hashlib.sha256(t.as_string().encode()).hexdigest() for t in bpy.data.texts if t.get('bc_role')=='blueprint'}
  assert assets=={t.get('bc_asset_id'):hashlib.sha256(t.as_string().encode()).hexdigest() for t in bpy.data.texts if t.get('bc_role')=='asset'}
  assert not reconcile(load_environment_plan(current),EnvironmentAdapter(current).bindings(e.building_id));assert not reconcile(city.plan(e.data['frames']),CityAdapter(current).bindings(city.building_id))
  p=roads._drafts.get(current.as_pointer()) or road_junctions._drafts.get(current.as_pointer())
  native={o.get('bc_environment_component'):digest(facts(o)) for o in current.objects if o.get('bc_environment_component')}
  result={'sequence':sequence,'pid':os.getpid(),'source_sha256':manifest['source_sha256'],'loaded_path':building_creator.__file__,'all_loaded_modules_installed':all(Path(v.__file__).resolve().is_relative_to(installed) for n,v in sys.modules.items() if n.startswith('building_creator') and getattr(v,'__file__',None)),'raw':{k:current[k] for k in initial_raw},'Blueprint_hashes':bp,'native':native,'preview':p['report'] if p else None,'blocked':p['blocked'] if p else False,'preparation_calls':deepcopy(prepares),'native_observation_threads':list(observations),'main_thread':threading.get_ident(),'tasks':runtime.monitor.recent()[:6],'message':s.message,'settings':{'action':s.road_action,'road_id':s.road_selection_id,'handle_start':list(s.road_handle_start),'handle_end':list(s.road_handle_end),'junction_id':s.junction_id,'junction_width_a':s.junction_width_a,'junction_width_b':s.junction_width_b,'junction_height':s.junction_height},'other_authorities_buildings_plants_Blueprints_assets_preserved':True,'observer_gaps_including_dispatch_redraw_IO_not_operator_or_p95':gaps[-100:],'foreground_pid':foreground_pid()}
  with bpy.context.temp_override(window=window,area=area,region=next(r for r in area.regions if r.type=='WINDOW')):bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP',iterations=1);bpy.ops.screen.screenshot(filepath=str(O/f'ui-{sequence}.png'))
  (O/f'state-{sequence}.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8');(O/'state.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
 def tick():
  global first,sequence,last,pending,last_tick
  try:
   now=time.perf_counter();gaps.append(now-last_tick);last_tick=now
   if first:
    assert any(w==window for w in bpy.context.window_manager.windows) and window.workspace
    with bpy.context.temp_override(window=window,area=area,region=next(r for r in area.regions if r.type=='WINDOW')):
     if not area.spaces.active.show_region_ui:area.spaces.active.show_region_ui=True
     rv=area.spaces.active.region_3d;rv.view_location=(6510,-10,1);rv.view_distance=50;rv.view_rotation=(.82,.42,.18,.33);rv.view_perspective='ORTHO';next(r for r in area.regions if r.type=='UI').active_panel_category='Building Creator';area.tag_redraw();bpy.ops.ed.undo_push(message='Private road worker fixture')
    first=False;return .8
   request=O/'request.json'
   if request.exists() and not pending:
    q=json.loads(request.read_text(encoding='utf8'));sequence=q['sequence'];pending=list(q.get('batches') or [q.get('events',[])]);(O/'pending-native-input.json').write_text(json.dumps({'sequence':sequence,'batch_count':len(pending)}),encoding='utf8');request.unlink()
   if pending:
    if foreground_pid()==os.getpid():return .3
    for event in pending.pop(0):window.event_simulate(**event)
    return .2 if pending else .6
   active=bool(roads._active or road_junctions._active or generation_running() or bpy.data.scenes[NAME].bc_environment.busy or thumbnail_jobs.busy())
   workers=[t.name for t in threading.enumerate() if t.name.startswith(('bc-road-command','bc-road-plan','bc-road-coverage'))]
   (O/'heartbeat.json').write_text(json.dumps({'sequence':sequence,'pid':os.getpid(),'active':active,'worker_threads':workers,'time':time.perf_counter(),'recent_gaps_seconds':gaps[-12:],'scope':'Observer gaps include scheduling/evidence I/O; not formal main-thread150ms evidence.'}),encoding='utf8')
   if active or workers:return .1
   if sequence!=last:observe();last=sequence;(O/'pending-native-input.json').unlink(missing_ok=True)
   return .2
  except BaseException:(O/'error.txt').write_text(traceback.format_exc(),encoding='utf8');sys.stdout.flush();sys.stderr.flush();os._exit(1)
 bpy.app.timers.register(tick,first_interval=1)
except BaseException:
 O=Path(sys.argv[sys.argv.index('--')+1]);(O/'startup-error.txt').write_text(traceback.format_exc(),encoding='utf8');sys.stdout.flush();sys.stderr.flush();os._exit(1)
