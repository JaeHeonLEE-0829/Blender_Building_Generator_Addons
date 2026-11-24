"""Open the exact failed integrated specimen under the installed observer fix."""
from pathlib import Path
import bpy,sys,os,json,hashlib,tempfile,traceback,ctypes
from ctypes import wintypes
try:
 O=Path(sys.argv[sys.argv.index('--')+1]).resolve();E=O.parent
 assert Path(tempfile.gettempdir()).resolve()==(O/'private-temp').resolve()
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path.insert(0,str(installed.parent))
 import building_creator
 assert building_creator.bl_info['version']==(0,8,47) and Path(building_creator.__file__).resolve().is_relative_to(installed)
 building_creator.register()
 saved=json.loads((E/'ui-road-authoring-work-reduced/saved.json').read_text(encoding='utf8'))
 assert hashlib.sha256(Path(saved['path']).read_bytes()).hexdigest()==saved['sha256']
 # Opening a mainfile from the --python startup stack can invalidate Blender's
 # not-yet-running GUI context. Append for preparation; actual mainfile reopen
 # is performed later through MCP after the native event loop is initialized.
 with bpy.data.libraries.load(saved['path'],link=False) as (src,dst):dst.scenes=src.scenes;dst.texts=src.texts
 for text in dst.texts:
  if text:text.use_fake_user=True
 sc=next(s for s in dst.scenes if s.get('bc_environment_document'));sc.name='BC Road authoring integrated UI';window=next(iter(bpy.context.window_manager.windows));window.scene=sc
 from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
 from building_creator.blender.adapters.city import load_city
 from building_creator.blender.village_runtime import verify_capture
 from building_creator.operators.roads import _drafts
 from building_creator.operators.jobs import generation_running
 from building_creator.blender import thumbnail_jobs
 from building_creator.validation.reconciliation import reconcile
 assert saved['raw']=={k:sc.get(k) for k in saved['raw']}
 verify_capture(sc,load_environment(sc),load_city(sc))
 manifest=json.loads((E/'road-authoring-source.json').read_text(encoding='utf8'))
 for cls in list(building_creator._registered):
  if isinstance(cls,type) and issubclass(cls,bpy.types.Panel) and cls.bl_space_type=='VIEW_3D' and cls.__name__!='BC_PT_roads' and cls.is_registered:bpy.utils.unregister_class(cls)
 import addon as private_mcp
 private_mcp.register();private_mcp._blendermcp_unregister_auto_start()
 for scene in bpy.data.scenes:
  scene.blendermcp_auto_start_server=False
  for field in ('polyhaven','hyper3d','sketchfab','polypizza','hunyuan3d'):setattr(scene,'blendermcp_use_'+field,False)
 server=private_mcp.BlenderMCPServer(host='127.0.0.1',port=0);server.start();assert server.running
 (O/'mcp-endpoint.json').write_text(json.dumps({'pid':os.getpid(),'host':'127.0.0.1','port':server.socket.getsockname()[1],'scope':'private test process only','private_root':str(O),'addon_path':private_mcp.__file__},indent=2),encoding='utf8')
 area=next(a for a in window.screen.areas if a.type=='VIEW_3D');area.spaces.active.show_region_ui=True
 sequence=0;last=-1;first=True
 def foreground_pid():
  u=ctypes.windll.user32;u.GetForegroundWindow.restype=wintypes.HWND;pid=wintypes.DWORD();u.GetWindowThreadProcessId(u.GetForegroundWindow(),ctypes.byref(pid));return pid.value
 def tick():
  global sequence,last,first
  try:
   if first:first=False;next(r for r in area.regions if r.type=='UI').active_panel_category='Building Creator';area.tag_redraw();return .8
   q=O/'request.json'
   if q.exists():
    r=json.loads(q.read_text(encoding='utf8'));q.unlink();assert foreground_pid()!=os.getpid();sequence=r['sequence']
    for event in r.get('events',[]):
     assert event.get('value') in ('PRESS','RELEASE','NOTHING') and not set(event)-{'type','value','unicode','x','y','shift','ctrl','alt','oskey','hyper'}
     window.event_simulate(**event)
    return .6
   if generation_running() or sc.bc_environment.busy or thumbnail_jobs.busy():return .1
   if sequence!=last:
    env=load_environment(sc);verify_capture(sc,env,load_city(sc));assert saved['raw']=={k:sc.get(k) for k in saved['raw']}
    assert not reconcile(load_environment_plan(sc),EnvironmentAdapter(sc).bindings(env.building_id))
    preview=_drafts.get(sc.as_pointer())
    result={'sequence':sequence,'source_sha256':manifest['source_sha256'],'prior_UI_execution_source':saved['source_sha256'],'exact_existing_failed_sample_reopened':True,'sample_sha256':saved['sha256'],'all14designs_reconcile':True,'raw_documents_and_plan_exact':True,'loaded_path':building_creator.__file__,'message':sc.bc_environment.message,'blocked':preview['blocked'] if preview else False,'preview':preview['report'] if preview else None,'foreground_pid':foreground_pid()}
    with bpy.context.temp_override(window=window,area=area,region=next(r for r in area.regions if r.type=='WINDOW')):bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP',iterations=1);bpy.ops.screen.screenshot(filepath=str(O/f'ui-{sequence}.png'))
    (O/f'state-{sequence}.json').write_text(json.dumps(result,indent=2),encoding='utf8');(O/'state.json').write_text(json.dumps(result,indent=2),encoding='utf8');last=sequence
   return .2
  except BaseException:(O/'error.txt').write_text(traceback.format_exc(),encoding='utf8');sys.stdout.flush();sys.stderr.flush();os._exit(1)
 bpy.app.timers.register(tick,first_interval=1)
except BaseException:
 O=Path(sys.argv[sys.argv.index('--')+1]);(O/'startup-error.txt').write_text(traceback.format_exc(),encoding='utf8');sys.stdout.flush();sys.stderr.flush();os._exit(1)
