"""Installed component lock and external-edit protection UI; API fixture, actual private native events."""
from pathlib import Path
import bpy,sys,os,json,time,hashlib,traceback,tempfile,ctypes,threading
from ctypes import wintypes
try:
 O=Path(sys.argv[sys.argv.index('--')+1]).resolve();R=Path(__file__).resolve().parents[2];E=R/'.local/environment-v1/full-goal-20261025'
 assert O.is_relative_to(Path(r'D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence'))
 assert Path(tempfile.gettempdir()).resolve()==O/'private-temp'
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path.insert(0,str(installed.parent));sys.path.insert(0,str(R))
 import building_creator
 assert building_creator.bl_info['version']==(0,8,68) and Path(building_creator.__file__).resolve().is_relative_to(installed)
 building_creator.register()
 from building_creator.blender import runtime,thumbnail_jobs
 from building_creator.blender.adapters.execution import load_blueprint,load_plan
 from building_creator.blender.property_groups.settings import synchronize
 from building_creator.operators.jobs import generation_running
 from building_creator.profiles.authoring import create_blueprint
 SEMANTIC,STYLE=sys.argv[sys.argv.index('--')+2:sys.argv.index('--')+4]
 assert (SEMANTIC,STYLE) in [('OPENING.DOOR.MAIN','SEOUL_LOWRISE'),('EXTERIOR.BALCONY','SEOUL_LOWRISE'),('FACADE.CORNER','TOKYO_SHOWA')]
 sys.path.insert(0,str(R/'tests/integration'))
 from test_architectural_replacement_flow_native import ArchitecturalReplacementFlowNative
 helper=ArchitecturalReplacementFlowNative();helper.setUp();sc=helper.scene;sc.name='Direct replacement '+SEMANTIC+' UI';NAME=sc.name
 bp,plan,CID,part,source,asset=helper.fixture_for(SEMANTIC,STYLE);BID=bp.building_id
 asset_data=asset.to_dict();source['vendor.direct.source_id']=asset_data['asset_id']
 source_before={'vertices':[list(v.co) for v in source.data.vertices],'matrix':list(map(list,source.matrix_world))}
 target_stage=bp.component(CID)['extensions']['org.buildingcreator.authoring']['stage']
 synchronize(sc.bc_settings,bp);sc.bc_settings.stage=target_stage;sc.bc_settings.language='KO';sc.bc_settings.asset_choice='NONE'
 manifest=json.loads((E/'slot-rollback-source.json').read_text(encoding='utf8'));assert all(hashlib.sha256((installed/n).read_bytes()).hexdigest()==h for n,h in manifest['files'].items())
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
 (O/'fixture.json').write_text(json.dumps({'source_sha256':manifest['source_sha256'],'API_preparation_not_UI':'Existing two-floor building, existing part selected, independent full Asset source with one4mm internal vertex change and unchanged envelope, exact target size range registered. No assignment/move/lock/save performed by fixture. Production expert draw/operators unchanged; presentation only.','scene':NAME,'building_id':BID,'component_id':CID,'stage':target_stage,'semantic':SEMANTIC,'style':STYLE,'asset':asset_data,'source_before':source_before,'raw_before':bp.dumps(),'plan_before':plan.manifest(),'matrix_before':list(map(list,part.matrix_world))},ensure_ascii=False,indent=2),encoding='utf8')
 sequence=0;last=-1;first=True;pending=[]
 def foreground_pid():
  u=ctypes.windll.user32;u.GetForegroundWindow.restype=wintypes.HWND;pid=wintypes.DWORD();u.GetWindowThreadProcessId(u.GetForegroundWindow(),ctypes.byref(pid));return pid.value
 def observe():
  current=bpy.data.scenes[NAME];b=load_blueprint(BID);p=load_plan(BID);s=current.bc_settings
  issues=runtime.service(current).health(b,p)
  target=next(o for o in current.objects if o.get('bc_component_id')==CID)
  original=next(obj for obj in current.objects if obj.get('vendor.direct.source_id')==asset_data['asset_id'])
  state={'sequence':sequence,'pid':os.getpid(),'source_sha256':manifest['source_sha256'],'loaded_path':building_creator.__file__,'all_loaded_modules_installed':all(Path(v.__file__).resolve().is_relative_to(installed) for n,v in sys.modules.items() if n.startswith('building_creator') and getattr(v,'__file__',None)),'raw':b.dumps(),'plan_hash':p.hash,'binding':b.to_dict()['asset_bindings'].get(CID),'stage':s.stage,'asset_choice':s.asset_choice,'source_actual':{'vertices':[list(v.co) for v in original.data.vertices],'matrix':list(map(list,original.matrix_world))},'health':[str(v) for v in issues],'target_id':target.get('bc_component_id'),'matrix':tuple(map(tuple,target.matrix_world)),'vertices':[tuple(v.co) for v in target.data.vertices],'stage_states':{v['stage_type']:v['state'] for v in b.to_dict()['stage_graph']['nodes'].values()},'tasks':runtime.monitor.recent()[:5],'foreground_pid':foreground_pid()}
  with bpy.context.temp_override(window=window,area=area,region=next(r for r in area.regions if r.type=='WINDOW')):bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP',iterations=1);bpy.ops.screen.screenshot(filepath=str(O/f'ui-{sequence}.png'))
  (O/f'state-{sequence}.json').write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf8');(O/'state.json').write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf8')
 def tick():
  global first,sequence,last,pending
  try:
   if first:
    assert window.workspace
    with bpy.context.temp_override(window=window,area=area,region=next(r for r in area.regions if r.type=='WINDOW')):
     if not area.spaces.active.show_region_ui:area.spaces.active.show_region_ui=True
     rv=area.spaces.active.region_3d;rv.view_location=(0,0,3);rv.view_distance=30;rv.view_rotation=(.82,.42,.18,.33);rv.view_perspective='ORTHO';area.tag_redraw();bpy.ops.ed.undo_push(message='Private protected component fixture')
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
