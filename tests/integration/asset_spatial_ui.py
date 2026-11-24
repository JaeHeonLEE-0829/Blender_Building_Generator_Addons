"""Actual production asset inspection UI in a private, hidden MCP session."""
from pathlib import Path
import bpy,sys,os,json,hashlib,traceback,tempfile,ctypes
from ctypes import wintypes
try:
 O=Path(sys.argv[sys.argv.index('--')+1]).resolve();E=O.parent;R=Path(__file__).resolve().parents[2]
 assert Path(tempfile.gettempdir()).resolve()==(O/'private-temp').resolve()
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path[:]=[v for v in sys.path if Path(v or '.').resolve()!=(R/'src').resolve()];sys.path.insert(0,str(installed.parent))
 import building_creator
 assert building_creator.bl_info['version']==(0,8,60) and Path(building_creator.__file__).resolve().is_relative_to(installed)
 building_creator.register()
 from building_creator.blender import asset_inspection as inspection,runtime,thumbnail_jobs
 from building_creator.blender.adapters.assets import registry
 from building_creator.blender.adapters.asset_sources import _ids
 from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
 from building_creator.blender.adapters.city import load_city
 from building_creator.blender.village_runtime import verify_capture
 from building_creator.blender.adapters.restoration import value
 from building_creator.validation.reconciliation import reconcile
 from building_creator.core.values import digest
 from building_creator.operators.jobs import generation_running
 sample=E/'ui-shared-attachment/SharedBoundary.blend';saved=json.loads((E/'ui-shared-attachment/saved.json').read_text(encoding='utf8'))
 assert hashlib.sha256(sample.read_bytes()).hexdigest()==saved['sha256']
 with bpy.data.libraries.load(str(sample),link=False) as (src,dst):dst.scenes=src.scenes;dst.texts=src.texts
 for text in dst.texts:
  if text:text.use_fake_user=True
 sc=next(v for v in dst.scenes if v.name==saved['scene']);sc.name='BC Asset spatial inspection UI';NAME=sc.name;window=bpy.context.window;window.scene=sc
 env=load_environment(sc);city=load_city(sc);verify_capture(sc,env,city)
 raw={k:sc[k] for k in saved['raw']};assert raw==saved['raw'];source_names={}
 # API setup only: three user-owned source specimens, never registered here.
 for label,name,x,linear,bad in [('PROP','Inspection prop source',8000,False,False),('GATE','Inspection gate source',8004,True,False),('BAD','Inspection invalid source',7996,False,True)]:
  w,d,h=(3,.18,1.6) if linear else (1,.8,1.8);x0,x1=(0,w) if linear else (-w/2,w/2);z0,z1=(-.5,h-.5) if bad else (0,h)
  mesh=bpy.data.meshes.new(name);mesh.from_pydata([(a,b,c) for a,b,c in ((x0,-d/2,z0),(x1,-d/2,z0),(x1,d/2,z0),(x0,d/2,z0),(x0,-d/2,z1),(x1,-d/2,z1),(x1,d/2,z1),(x0,d/2,z1))],[],[(0,3,2,1),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7),(4,5,6,7)])
  uv=mesh.uv_layers.new(name='User render UV')
  for loop in uv.data:loop.uv=(.25,.75)
  mesh['opaque_surface']={'keep':True};obj=bpy.data.objects.new(name,mesh);sc.collection.objects.link(obj);obj.location=(x,-40,0);obj['opaque_user']={'keep':[1,2,3]}
  mat=bpy.data.materials.new(name+' material');mat.use_nodes=True;shader=next(n for n in mat.node_tree.nodes if n.type=='BSDF_PRINCIPLED');shader.inputs['Base Color'].default_value={'PROP':(.2,.42,.65,1),'GATE':(.3,.17,.08,1),'BAD':(.7,.08,.04,1)}[label];mesh.materials.append(mat);source_names[label]=obj.name
 bpy.context.view_layer.update();sc.bc_settings.asset_source=bpy.data.objects[source_names['PROP']]
 for o in sc.objects:o.select_set(False)
 bpy.data.objects[source_names['PROP']].select_set(True);sc.view_layers[0].objects.active=bpy.data.objects[source_names['PROP']]
 source_facts={n:digest(facts(bpy.data.objects[n])) for n in source_names.values()};source_custom={n:value(dict(bpy.data.objects[n].items())) for n in source_names.values()}
 bp_hash={t.get('bc_building_id'):hashlib.sha256(t.as_string().encode()).hexdigest() for t in bpy.data.texts if t.get('bc_role')=='blueprint'}
 base_assets={a.to_dict()['asset_id']+'@'+a.to_dict()['version']:a.to_dict() for a in registry().all()};approved_assets={};initial_ids=set(_ids())
 manifest=json.loads((E/'asset-spatial-source.json').read_text(encoding='utf8'));assert all(hashlib.sha256((installed/n).read_bytes()).hexdigest()==h for n,h in manifest['files'].items())
 # Presentation only. All production panels remain registered, initially closed
 # except the new inspector; no source, document or generation output changes.
 for cls in list(building_creator._registered):
  if isinstance(cls,type) and issubclass(cls,bpy.types.Panel) and cls.bl_space_type=='VIEW_3D' and cls.is_registered:
   bpy.utils.unregister_class(cls);cls.bl_options=set() if cls.__name__=='BC_PT_asset_inspection' else {'DEFAULT_CLOSED'}
   if cls.__name__=='BC_PT_asset_inspection':cls.bl_order=-1000
   bpy.utils.register_class(cls)
 bpy.context.preferences.edit.use_global_undo=True;bpy.context.preferences.view.show_splash=False
 area=next(a for a in window.screen.areas if a.type=='VIEW_3D');area.spaces.active.show_region_ui=True;rv=area.spaces.active.region_3d;rv.view_location=(8001,-40,1);rv.view_distance=12;rv.view_rotation=(.82,.42,.18,.33);rv.view_perspective='ORTHO'
 import addon as private_mcp
 private_mcp.register();private_mcp._blendermcp_unregister_auto_start()
 for scene in bpy.data.scenes:
  scene.blendermcp_auto_start_server=False
  for field in ('polyhaven','hyper3d','sketchfab','polypizza','hunyuan3d'):setattr(scene,'blendermcp_use_'+field,False)
 server=private_mcp.BlenderMCPServer(host='127.0.0.1',port=0);server.start();assert server.running
 (O/'mcp-endpoint.json').write_text(json.dumps({'pid':os.getpid(),'host':'127.0.0.1','port':server.socket.getsockname()[1],'scope':'private test process only','private_root':str(O),'addon_path':private_mcp.__file__},indent=2),encoding='utf8')
 (O/'fixture.json').write_text(json.dumps({'source_sha256':manifest['source_sha256'],'source_sample':str(sample),'source_sample_sha256':saved['sha256'],'scene':NAME,'API_prepared_not_UI':True,'source_names':source_names,'source_facts':source_facts,'source_custom':source_custom,'authority_raw':raw,'Blueprint_hashes':bp_hash,'baseline_asset_keys':sorted(base_assets),'existing_buildings':saved['existing_buildings'],'plant_rows':saved['actual_frozen_plant_count'],'scope':'Source59copied integration retained. API adds3user source meshes/materials and initial source selection only. All defaults, contract preview/cancel/confirm/register and further source/field selection must be actual UI. No API asset publication after fixture. Not FWM/performance.'},ensure_ascii=False,indent=2),encoding='utf8')
 sequence=0;last=-1;first=True;pending=[];bpy.ops.ed.undo_push(message='Private asset spatial fixture')
 def foreground_pid():
  u=ctypes.windll.user32;u.GetForegroundWindow.restype=wintypes.HWND;pid=wintypes.DWORD();u.GetWindowThreadProcessId(u.GetForegroundWindow(),ctypes.byref(pid));return pid.value
 def observe():
  current=bpy.data.scenes[NAME];s=current.bc_asset_inspection;p=inspection._drafts.get(current.as_pointer())
  if p:
   d=p['asset'].to_dict();approved_assets[d['asset_id']+'@'+d['version']]=d
  assert raw=={k:current[k] for k in raw}
  assert bp_hash=={t.get('bc_building_id'):hashlib.sha256(t.as_string().encode()).hexdigest() for t in bpy.data.texts if t.get('bc_role')=='blueprint'}
  assert source_facts=={n:digest(facts(bpy.data.objects[n])) for n in source_names.values()}
  assert source_custom=={n:value(dict(bpy.data.objects[n].items())) for n in source_names.values()}
  actual={a.to_dict()['asset_id']+'@'+a.to_dict()['version']:a.to_dict() for a in registry().all()}
  assert all(actual.get(k)==v for k,v in base_assets.items())
  added={k:v for k,v in actual.items() if k not in base_assets};assert all(approved_assets.get(k)==v for k,v in added.items())
  e=load_environment(current);assert not reconcile(load_environment_plan(current),EnvironmentAdapter(current).bindings(e.building_id))
  ids=_ids();new=[{'pointer':ptr,'name':v.name,'type':type(v).__name__,'role':v.get('bc_role')} for ptr,v in ids.items() if ptr not in initial_ids]
  result={'sequence':sequence,'pid':os.getpid(),'source_sha256':manifest['source_sha256'],'loaded_path':building_creator.__file__,'all_loaded_modules_installed':all(Path(m.__file__).resolve().is_relative_to(installed) for n,m in sys.modules.items() if n.startswith('building_creator') and getattr(m,'__file__',None)),'existing_authorities_Blueprints_sources_native_exact':True,'settings':{'source':current.bc_settings.asset_source.name if current.bc_settings.asset_source else None,'profile':s.profile,'semantic':s.semantic,'minimum':list(s.minimum),'maximum':list(s.maximum),'acknowledged':s.acknowledged,'details':s.details,'adapter_mode':s.adapter_mode},'preview':p['report'] if p else None,'overlay_handler':inspection._handler is not None,'registered':added,'new_native_IDs_since_fixture':new,'message':s.message,'foreground_pid':foreground_pid()}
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
