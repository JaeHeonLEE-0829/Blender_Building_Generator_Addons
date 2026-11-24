"""Installed architectural asset sizing UI; API fixture, actual private native events."""
from pathlib import Path
import bpy,sys,os,json,time,hashlib,traceback,tempfile,ctypes,threading
from ctypes import wintypes
try:
 O=Path(sys.argv[sys.argv.index('--')+1]).resolve();R=Path(__file__).resolve().parents[2];E=R/'.local/environment-v1/full-goal-20261025'
 assert O.is_relative_to(Path(r'D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence'))
 assert Path(tempfile.gettempdir()).resolve()==O/'private-temp'
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path.insert(0,str(installed.parent));sys.path.insert(0,str(R))
 import building_creator
 assert building_creator.bl_info['version']==(0,8,63) and Path(building_creator.__file__).resolve().is_relative_to(installed)
 building_creator.register()
 sys.path.insert(0,str(R/'tests/integration'))
 from test_architectural_part_asset_sizes import ArchitecturalPartAssetSizesNative
 from building_creator.blender import runtime,thumbnail_jobs
 from building_creator.blender.adapters.execution import load_blueprint,load_plan
 from building_creator.blender.adapters.assets import capture_asset
 from building_creator.operators.jobs import generation_running
 test=ArchitecturalPartAssetSizesNative();test.setUp();bp,plan,cid,part,source,valid=test.fixture();test.thumbs.stop()
 source.hide_render=True;source.hide_set(True)
 invalid_source=bpy.data.objects.new('Invalid size balcony source',source.data.copy());test.scene.collection.objects.link(invalid_source)
 invalid=capture_asset(invalid_source,'EXTERIOR.BALCONY',compatibility={**valid.to_dict()['compatibility'],'size_range':{'min':[.0001]*3,'max':[100,100,.001]}},thumbnail=False)
 invalid_source.hide_render=True;invalid_source.hide_set(True)
 sc=test.scene;sc.name='Architectural asset bounds UI';NAME=sc.name;BID=bp.building_id;CID=cid
 s=sc.bc_settings;s.language='KO';s.asset_choice='NONE';s.asset_target=part
 source_before={o.name:{'vertices':[tuple(v.co) for v in o.data.vertices],'matrix':tuple(map(tuple,o.matrix_world))} for o in (source,invalid_source)}
 manifest=json.loads((E/'asset-slot-source.json').read_text(encoding='utf8'));assert all(hashlib.sha256((installed/n).read_bytes()).hexdigest()==h for n,h in manifest['files'].items())
 # Presentation only: unchanged production expert panel first, other panels closed.
 for cls in list(building_creator._registered):
  if isinstance(cls,type) and issubclass(cls,bpy.types.Panel) and cls.bl_space_type=='VIEW_3D' and cls.is_registered:
   bpy.utils.unregister_class(cls);cls.bl_options=set() if cls.__name__=='BC_PT_workflow' else {'DEFAULT_CLOSED'}
   if cls.__name__=='BC_PT_workflow':cls.bl_parent_id='';cls.bl_order=-1000
   bpy.utils.register_class(cls)
 bpy.context.preferences.edit.use_global_undo=True;bpy.context.preferences.view.show_splash=False
 window=bpy.context.window;area=next(a for a in window.screen.areas if a.type=='VIEW_3D')
 import addon as private_mcp
 private_mcp.register();private_mcp._blendermcp_unregister_auto_start()
 for scene in bpy.data.scenes:
  scene.blendermcp_auto_start_server=False
  for field in ('polyhaven','hyper3d','sketchfab','polypizza','hunyuan3d'):setattr(scene,'blendermcp_use_'+field,False)
 server=private_mcp.BlenderMCPServer(host='127.0.0.1',port=0);server.start();assert server.running
 (O/'mcp-endpoint.json').write_text(json.dumps({'pid':os.getpid(),'host':'127.0.0.1','port':server.socket.getsockname()[1],'scope':'private test process only','private_root':str(O)},indent=2),encoding='utf8')
 (O/'fixture.json').write_text(json.dumps({'source_sha256':manifest['source_sha256'],'API_preparation_not_UI':'Standalone existing blueprint generator, existing balcony selected, independent exact source and valid/invalid size-bound Asset capture. Production expert panel reordered only; its draw and operators unchanged. No assignment was executed by fixture.','scene':NAME,'building_id':BID,'component_id':CID,'raw_before':bp.dumps(),'plan_before':plan.manifest(),'valid':valid.to_dict(),'invalid':invalid.to_dict(),'source_before':source_before,'source_objects':[source.name,invalid_source.name]},ensure_ascii=False,indent=2),encoding='utf8')
 sequence=0;last=-1;first=True;pending=[]
 def foreground_pid():
  u=ctypes.windll.user32;u.GetForegroundWindow.restype=wintypes.HWND;pid=wintypes.DWORD();u.GetWindowThreadProcessId(u.GetForegroundWindow(),ctypes.byref(pid));return pid.value
 def observe():
  current=bpy.data.scenes[NAME];b=load_blueprint(BID);p=load_plan(BID);s=current.bc_settings
  assert not runtime.service(current).health(b,p)
  target=next(o for o in current.objects if o.get('bc_component_id')==CID)
  for name,old in source_before.items():
   obj=bpy.data.objects[name];assert old['vertices']==[tuple(v.co) for v in obj.data.vertices] and old['matrix']==tuple(map(tuple,obj.matrix_world))
  state={'sequence':sequence,'pid':os.getpid(),'source_sha256':manifest['source_sha256'],'loaded_path':building_creator.__file__,'all_loaded_modules_installed':all(Path(v.__file__).resolve().is_relative_to(installed) for n,v in sys.modules.items() if n.startswith('building_creator') and getattr(v,'__file__',None)),'raw':b.dumps(),'plan_hash':p.hash,'binding':b.to_dict()['asset_bindings'].get(CID),'asset_choice':s.asset_choice,'target_id':target.get('bc_component_id'),'matrix':tuple(map(tuple,target.matrix_world)),'vertices':[tuple(v.co) for v in target.data.vertices],'source_objects_preserved':True,'tasks':runtime.monitor.recent()[:5],'foreground_pid':foreground_pid()}
  with bpy.context.temp_override(window=window,area=area,region=next(r for r in area.regions if r.type=='WINDOW')):bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP',iterations=1);bpy.ops.screen.screenshot(filepath=str(O/f'ui-{sequence}.png'))
  (O/f'state-{sequence}.json').write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf8');(O/'state.json').write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf8')
 def tick():
  global first,sequence,last,pending
  try:
   if first:
    assert window.workspace
    with bpy.context.temp_override(window=window,area=area,region=next(r for r in area.regions if r.type=='WINDOW')):
     if not area.spaces.active.show_region_ui:area.spaces.active.show_region_ui=True
     rv=area.spaces.active.region_3d;rv.view_location=(0,0,3);rv.view_distance=30;rv.view_rotation=(.82,.42,.18,.33);rv.view_perspective='ORTHO';area.tag_redraw();bpy.ops.ed.undo_push(message='Private architectural asset bounds fixture')
    first=False;return .8
   request=O/'request.json'
   if request.exists() and not pending:
    q=json.loads(request.read_text(encoding='utf8'));sequence=q['sequence'];pending=list(q.get('batches') or [q.get('events',[])]);(O/'pending-native-input.json').write_text(json.dumps({'sequence':sequence,'batch_count':len(pending)}),encoding='utf8');request.unlink()
   if pending:
    if foreground_pid()==os.getpid():return .3
    for event in pending.pop(0):window.event_simulate(**event)
    return .2 if pending else .6
   active=bool(generation_running() or thumbnail_jobs.busy())
   (O/'heartbeat.json').write_text(json.dumps({'sequence':sequence,'pid':os.getpid(),'active':active,'time':time.time()}),encoding='utf8')
   if active:return .1
   if sequence!=last:observe();last=sequence;(O/'pending-native-input.json').unlink(missing_ok=True)
   return .2
  except BaseException:(O/'error.txt').write_text(traceback.format_exc(),encoding='utf8');sys.stdout.flush();sys.stderr.flush();os._exit(1)
 bpy.app.timers.register(tick,first_interval=1)
except BaseException:
 O=Path(sys.argv[sys.argv.index('--')+1]);(O/'startup-error.txt').write_text(traceback.format_exc(),encoding='utf8');sys.stdout.flush();sys.stderr.flush();os._exit(1)
