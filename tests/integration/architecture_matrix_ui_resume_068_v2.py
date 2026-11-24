"""Existing architecture controls; API initial fixture, actual private native UI."""
from pathlib import Path
import bpy,sys,os,json,time,hashlib,traceback,tempfile,ctypes
from ctypes import wintypes
try:
 O=Path(sys.argv[sys.argv.index('--')+1]).resolve();R=Path(__file__).resolve().parents[2];E=R/'.local/environment-v1/full-goal-20261025'
 assert O.is_relative_to(Path(r'D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence')) and Path(tempfile.gettempdir()).resolve()==O/'private-temp'
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path[:0]=[str(installed.parent),str(R)]
 import building_creator
 assert building_creator.bl_info['version']==(0,8,68) and Path(building_creator.__file__).resolve().is_relative_to(installed)
 manifest=json.loads((E/'slot-rollback-source.json').read_text(encoding='utf8'));assert all(hashlib.sha256((installed/name).read_bytes()).hexdigest()==digest for name,digest in manifest['files'].items())
 building_creator.register()
 from building_creator.blender import runtime,thumbnail_jobs
 from building_creator.blender.adapters.execution import load_blueprint,load_plan
 from building_creator.blender.property_groups.settings import synchronize,parameter_values
 from building_creator.operators.jobs import generation_running
 from building_creator.profiles.authoring import create_blueprint
 prior=Path(r'D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\ui-architecture-matrix-068')
 paused=json.loads((prior/'user-pause.json').read_text(encoding='utf8'));original_fixture=json.loads((prior/'fixture.json').read_text(encoding='utf8'))
 assert hashlib.sha256((O/'ResumeInput.blend').read_bytes()).hexdigest()==paused['sample_sha256']
 assert bpy.ops.wm.open_mainfile(filepath=str(O/'ResumeInput.blend'))=={'FINISHED'}
 sc=bpy.data.scenes[original_fixture['scene']];startup_window=next(iter(bpy.context.window_manager.windows),None);assert startup_window is not None, 'No native window after private file load';startup_window.scene=sc;NAME=sc.name;BID=original_fixture['building_id'];bp=load_blueprint(BID);plan=load_plan(BID)
 assert bp.dumps()==paused['raw'] and plan.hash==paused['plan_hash']
 assert paused['raw_texts']=={text['bc_role']:text.as_string() for text in bpy.data.texts if text.get('bc_building_id')==BID}
 assert not runtime.service(sc).health(bp,plan)
 synchronize(sc.bc_settings,bp);sc.bc_settings.language='KO';sc.bc_settings.design_tab='BUILDING'
 root=next(obj for obj in sc.objects if obj.get('bc_semantic')=='BUILDING.MASSING')
 for obj in sc.objects:obj.select_set(False)
 root.select_set(True);sc.view_layers[0].objects.active=root
 for cls in list(building_creator._registered):
  if isinstance(cls,type) and issubclass(cls,bpy.types.Panel) and cls.bl_space_type=='VIEW_3D' and cls.is_registered:
   bpy.utils.unregister_class(cls);cls.bl_options=set() if cls.__name__=='BC_PT_building' else {'DEFAULT_CLOSED'}
   if cls.__name__=='BC_PT_building':cls.bl_parent_id='';cls.bl_order=-1000
   bpy.utils.register_class(cls)
 bpy.context.preferences.edit.use_global_undo=True;bpy.context.preferences.view.show_splash=False
 window=startup_window;area=next(a for a in window.screen.areas if a.type=='VIEW_3D')
 import addon as private_mcp
 private_mcp.register();private_mcp._blendermcp_unregister_auto_start()
 for scene in bpy.data.scenes:
  scene.blendermcp_auto_start_server=False
  for field in ('polyhaven','hyper3d','sketchfab','polypizza','hunyuan3d'):setattr(scene,'blendermcp_use_'+field,False)
 server=private_mcp.BlenderMCPServer(host='127.0.0.1',port=0);server.start();assert server.running
 (O/'mcp-endpoint.json').write_text(json.dumps({'pid':os.getpid(),'host':'127.0.0.1','port':server.socket.getsockname()[1],'scope':'private test process only','private_root':str(O)},indent=2),encoding='utf8')
 (O/'fixture.json').write_text(json.dumps({'source_sha256':manifest['source_sha256'],'API_preparation_not_UI':'Exact copy of saved user-pause specimen after actual UI rectangle-to-L at prior step4. Raw Texts/plan verified before continuing. No completed UI replay or new generation by this fixture; production controls unchanged; presentation only.','scene':NAME,'building_id':BID,'raw_before':bp.dumps(),'plan_before':plan.manifest()},ensure_ascii=False,indent=2),encoding='utf8')
 sequence=0;last=-1;first=True;pending=[]
 def foreground_pid():
  u=ctypes.windll.user32;u.GetForegroundWindow.restype=wintypes.HWND;pid=wintypes.DWORD();u.GetWindowThreadProcessId(u.GetForegroundWindow(),ctypes.byref(pid));return pid.value
 def observe():
  current=bpy.data.scenes[NAME];b=load_blueprint(BID);p=load_plan(BID);s=current.bc_settings
  proposed=parameter_values(s,b.to_dict()['parameters']);changes={key:value for key,value in proposed.items() if key not in b.to_dict()['parameters'] or value!=b.to_dict()['parameters'][key]}
  state={'sequence':sequence,'pid':os.getpid(),'source_sha256':manifest['source_sha256'],'loaded_path':building_creator.__file__,'all_loaded_modules_installed':all(Path(module.__file__).resolve().is_relative_to(installed) for name,module in sys.modules.items() if name.startswith('building_creator') and getattr(module,'__file__',None)),'raw':b.dumps(),'plan_hash':p.hash,'parameters':b.to_dict()['parameters'],'pending_changes':changes,'health':[str(v) for v in runtime.service(current).health(b,p)],'tasks':runtime.monitor.recent()[:5],'foreground_pid':foreground_pid(),'component_count':len(p.components),'raw_texts':{text['bc_role']:text.as_string() for text in bpy.data.texts if text.get('bc_building_id')==BID}}
  with bpy.context.temp_override(window=window,area=area,region=next(r for r in area.regions if r.type=='WINDOW')):bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP',iterations=1);bpy.ops.screen.screenshot(filepath=str(O/f'ui-{sequence}.png'))
  (O/f'state-{sequence}.json').write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf8');(O/'state.json').write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf8')
 def tick():
  global first,sequence,last,pending
  try:
   if first:
    with bpy.context.temp_override(window=window,area=area,region=next(r for r in area.regions if r.type=='WINDOW')):
     area.spaces.active.show_region_ui=True;rv=area.spaces.active.region_3d;rv.view_location=(0,0,6);rv.view_distance=36;rv.view_rotation=(.82,.42,.18,.33);rv.view_perspective='ORTHO';area.tag_redraw();bpy.ops.ed.undo_push(message='Private architecture controls fixture')
    first=False;return .8
   request=O/'request.json'
   if request.exists() and not pending:
    q=json.loads(request.read_text(encoding='utf8'));sequence=q['sequence'];pending=list(q.get('batches') or [q.get('events',[])]);(O/'pending-native-input.json').write_text(json.dumps({'sequence':sequence,'batch_count':len(pending)}),encoding='utf8');request.unlink()
   if pending:
    if foreground_pid()==os.getpid():return .3
    for event in pending.pop(0):window.event_simulate(**event)
    return .2 if pending else .6
   active=bool(generation_running() or thumbnail_jobs.busy());(O/'heartbeat.json').write_text(json.dumps({'sequence':sequence,'pid':os.getpid(),'active':active,'time':time.time()}),encoding='utf8')
   if active:return .1
   if sequence!=last:observe();last=sequence;(O/'pending-native-input.json').unlink(missing_ok=True)
   return .2
  except BaseException:(O/'error.txt').write_text(traceback.format_exc(),encoding='utf8');sys.stdout.flush();sys.stderr.flush();os._exit(1)
 bpy.app.timers.register(tick,first_interval=1)
except BaseException:
 O=Path(sys.argv[sys.argv.index('--')+1]);(O/'startup-error.txt').write_text(traceback.format_exc(),encoding='utf8');sys.stdout.flush();sys.stderr.flush();os._exit(1)
