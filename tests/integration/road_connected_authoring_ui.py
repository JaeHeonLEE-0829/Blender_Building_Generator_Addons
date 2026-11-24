"""Native road-authoring UI beside an unchanged accepted integrated specimen."""
from pathlib import Path
import bpy,sys,os,json,hashlib,tempfile,traceback,ctypes,time
from ctypes import wintypes
try:
 R=Path(__file__).resolve().parents[2];O=Path(sys.argv[sys.argv.index('--')+1]).resolve();E=O.parent
 assert Path(tempfile.gettempdir()).resolve()==(O/'private-temp').resolve()
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path.insert(0,str(installed.parent))
 import building_creator
 assert Path(building_creator.__file__).resolve().is_relative_to(installed) and building_creator.bl_info['version']==(0,8,48)
 building_creator.register()
 from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
 from building_creator.blender.adapters.city import load_city
 from building_creator.blender.village_runtime import verify_capture,commit_steps
 from building_creator.blender import runtime,thumbnail_jobs
 from building_creator.application.commands.village import group_existing,capture,merge
 from building_creator.core.city import CityDocument
 from building_creator.generators.environment import hillside
 from building_creator.validation.reconciliation import reconcile
 from building_creator.operators.jobs import generation_running
 from building_creator.operators.roads import _drafts
 from building_creator.core.values import digest
 checkpoint=Path(sys.argv[sys.argv.index('--')+2]).resolve() if len(sys.argv)>sys.argv.index('--')+2 else None
 if checkpoint:
  saved=json.loads(checkpoint.read_text(encoding='utf8'));sample=Path(saved['path']);assert hashlib.sha256(sample.read_bytes()).hexdigest()==saved['sha256']
 else:
  sample=E/'ui-road-authoring-reopen-eventloop/RoadAuthoringVerified.blend';assert hashlib.sha256(sample.read_bytes()).hexdigest()=='65947d6a63bb9a95cdc53436ffaf6ef21e5f7acf2c77deeea38812772d30d38c'
 with bpy.data.libraries.load(str(sample),link=False) as (src,dst):dst.scenes=src.scenes;dst.texts=src.texts
 for text in dst.texts:
  if text:text.use_fake_user=True
 scene=next(s for s in dst.scenes if load_environment(s));scene.name='BC Road authoring integrated UI';NAME=scene.name;bpy.context.window.scene=scene
 old,old_city=load_environment(scene),load_city(scene);verify_capture(scene,old,old_city)
 baseline=old.to_dict();old_blueprints={t.get('bc_building_id'):hashlib.sha256(t.as_string().encode()).hexdigest() for t in bpy.data.texts if t.get('bc_role')=='blueprint'}
 if checkpoint:
  previous_fixture=json.loads((checkpoint.parent/'fixture.json').read_text(encoding='utf8'));vid=previous_fixture['prepared_owner'];env,city=old,old_city
 else:
  prepared=hillside(size=64,road=False,seed=733);gid=next(iter(prepared.data['grounds']));prepared=prepared.edited(lambda d:(d['vegetation'].clear(),d['grounds'][gid].update(slope=[0,0],amplitude=0)))
  prepared,empty,owner=group_existing(prepared,CityDocument(),'Explicit connected authoring test')
  from building_creator.core.values import new_id
  from building_creator.core.roads import promote,identities
  main=new_id('road');pr=next(iter(prepared.data['regions']))
  def main_road(d):
   d['version']='1.7.0'
   road={k:d['regions'][pr][k] for k in ('ground_id','frame_id','owner_id')};road.update(name='Prepared connection main',points=[[-26,0,.06],[26,0,.06]],width=4,sidewalk=1,blend=3,future={'fixture':'keep'})
   promote(road,main,pr);d['roads'][main]=road
  prepared=prepared.edited(main_road);preset=capture(prepared,empty,owner,{})
  env,city,blueprints,vid=merge(old,old_city,preset,[6500,0,0]);assert not blueprints
  scene.bc_environment.ground=None;scene.bc_environment.ground_requested=False
  with runtime.MutationGuard():
   steps=commit_steps(scene,old,env,old_city,city)
   while True:
    try:
     if next(steps)=='WAIT':time.sleep(.001)
    except StopIteration:break
 region=next(k for k,v in env.data['regions'].items() if v['owner_id']==vid);gid=env.data['regions'][region]['ground_id']
 for category in ('grounds','regions','roads','sites','parcels','fences','facilities','vegetation'):
  assert all(env.data.get(category,{}).get(k)==v for k,v in baseline.get(category,{}).items())
 main=next(k for k,v in env.data['roads'].items() if v['owner_id']==vid)
 s=scene.bc_environment;s.road_action='CREATE';s.road_region_id=region;s.road_selection_id='';s.road_position=(6490,-24,.06);s.road_end_position=(6490,24,.06);s.road_edit_width=4;s.road_edit_sidewalk=1
 s.road_connection='NONE';s.road_connect_target_id=main;s.road_connect_segment_id=identities(env.data['roads'][main],main)[1][0];s.road_connect_height=.06
 scene.cursor.location=(6500,0,.06);city_raw=load_city(scene).dumps();ground_before={o['bc_environment_component']:digest(facts(o)) for o in scene.objects if o.get('bc_environment_component') and o.get('bc_environment_id')==env.building_id}
 bpy.context.preferences.edit.use_global_undo=True;bpy.context.preferences.view.show_splash=False
 for cls in list(building_creator._registered):
  if isinstance(cls,type) and issubclass(cls,bpy.types.Panel) and cls.bl_space_type=='VIEW_3D' and cls.__name__!='BC_PT_roads' and cls.is_registered:bpy.utils.unregister_class(cls)
 area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D');area.spaces.active.show_region_ui=True;rv=area.spaces.active.region_3d;rv.view_location=(6500,0,0);rv.view_distance=60;rv.view_rotation=(.92,.38,0,0);rv.view_perspective='ORTHO'
 import addon as private_mcp
 private_mcp.register();private_mcp._blendermcp_unregister_auto_start()
 for sc in bpy.data.scenes:
  sc.blendermcp_auto_start_server=False
  for field in ('polyhaven','hyper3d','sketchfab','polypizza','hunyuan3d'):setattr(sc,'blendermcp_use_'+field,False)
 server=private_mcp.BlenderMCPServer(host='127.0.0.1',port=0);server.start();assert server.running
 (O/'mcp-endpoint.json').write_text(json.dumps({'pid':os.getpid(),'host':'127.0.0.1','port':server.socket.getsockname()[1],'scope':'private test process only','private_root':str(O),'addon_path':private_mcp.__file__},indent=2),encoding='utf8')
 manifest=json.loads((E/'road-connected-authoring-source.json').read_text(encoding='utf8'));assert all(hashlib.sha256((installed/n).read_bytes()).hexdigest()==sha for n,sha in manifest['files'].items())
 (O/'fixture.json').write_text(json.dumps({'prepared_not_UI':True,'source_sample':str(sample),'source_sha256':manifest['source_sha256'],'existing_counts':{k:len(baseline.get(k,{})) for k in ('villages','roads','sites','parcels','fences','facilities','vegetation')},'existing_buildings':len(old_city.data['placements']),'prepared_empty_region':region,'prepared_ground':gid,'prepared_owner':vid,'prepared_main_road':main,'prepared_main_segment':s.road_connect_segment_id,'prepared_region_selected':region,'default_world_start':[6490,-24,.06],'default_world_end':[6490,24,.06],'scope':'Accepted integrated sample preserved; one explicit flat64m region with prepared existing main road at6500m and visible road field defaults prepared by API. Region, explicit target main/segment, coordinates and dimensions are prepared inputs; connection-mode choice, candidate preview/confirm/cancel/UndoRedo and second-road coordinate edits are actual native UI tasks. Not F/W/M.'},indent=2),encoding='utf8')
 def foreground_pid():
  u=ctypes.windll.user32;u.GetForegroundWindow.restype=wintypes.HWND;pid=wintypes.DWORD();u.GetWindowThreadProcessId(u.GetForegroundWindow(),ctypes.byref(pid));return pid.value
 def observe():
  current=bpy.data.scenes[NAME];e=load_environment(current);c=load_city(current);plan=load_environment_plan(current);p=_drafts.get(current.as_pointer())
  assert c.dumps()==city_raw
  for category in ('grounds','regions','roads','sites','parcels','fences','facilities','vegetation'):
   assert all(e.data.get(category,{}).get(k)==v for k,v in baseline.get(category,{}).items())
  assert old_blueprints=={t.get('bc_building_id'):hashlib.sha256(t.as_string().encode()).hexdigest() for t in bpy.data.texts if t.get('bc_role')=='blueprint'}
  assert not reconcile(plan,EnvironmentAdapter(current).bindings(e.building_id))
  rows={k:v for k,v in e.data['roads'].items() if v['owner_id']==vid}
  result={'sequence':sequence,'pid':os.getpid(),'source_sha256':manifest['source_sha256'],'loaded_path':building_creator.__file__,'all_loaded_modules_installed':all(Path(m.__file__).resolve().is_relative_to(installed) for n,m in sys.modules.items() if n.startswith('building_creator') and getattr(m,'__file__',None)),'raw':{k:current.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan')},'new_roads':rows,'new_junctions':{k:v for k,v in e.data.get('road_junctions',{}).items() if v['owner_id']==vid},'preview':p['report'] if p else None,'blocked':p['blocked'] if p else False,'settings':{'action':current.bc_environment.road_action,'region':current.bc_environment.road_region_id,'selected_road':current.bc_environment.road_selection_id,'connection':current.bc_environment.road_connection,'target':current.bc_environment.road_connect_target_id,'segment':current.bc_environment.road_connect_segment_id},'message':current.bc_environment.message,'old_authorities_and_Blueprints_exact':True,'foreground_pid':foreground_pid()}
  target=next(a for a in bpy.context.window.screen.areas if any(r.type=='WINDOW' for r in a.regions))
  with bpy.context.temp_override(window=bpy.context.window,area=target,region=next(r for r in target.regions if r.type=='WINDOW')):bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP',iterations=1);bpy.ops.screen.screenshot(filepath=str(O/f'ui-{sequence}.png'))
  (O/f'state-{sequence}.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8');(O/'state.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
 first=True;sequence=0;last=-1;bpy.ops.ed.undo_push(message='Private road authoring fixture')
 def tick():
  global first,sequence,last
  try:
   if first:first=False;next(r for r in area.regions if r.type=='UI').active_panel_category='Building Creator';area.tag_redraw();return .8
   request=O/'request.json'
   if request.exists():
    q=json.loads(request.read_text(encoding='utf8'));request.unlink();assert foreground_pid()!=os.getpid();sequence=q['sequence']
    if q.get('quit'):os._exit(0)
    events=q.get('events',[])
    if any(e.get('value') not in ('PRESS','RELEASE','NOTHING') or set(e)-{'type','value','unicode','x','y','shift','ctrl','alt','oskey','hyper'} for e in events):
     (O/f'rejected-input-{sequence}.json').write_text(json.dumps(q,indent=2),encoding='utf8');return .2
    for event in events:bpy.context.window.event_simulate(**event)
    return .6
   if generation_running() or bpy.data.scenes[NAME].bc_environment.busy or thumbnail_jobs.busy():return .1
   if sequence!=last:observe();last=sequence
   return .2
  except BaseException:(O/'error.txt').write_text(traceback.format_exc(),encoding='utf8');sys.stdout.flush();sys.stderr.flush();os._exit(1)
 bpy.app.timers.register(tick,first_interval=1,persistent=True)
except BaseException:
 O=Path(sys.argv[sys.argv.index('--')+1]);(O/'startup-error.txt').write_text(traceback.format_exc(),encoding='utf8');sys.stdout.flush();sys.stderr.flush();os._exit(1)
