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
 sample=E/'ui-fence-validation-road-locality/RoadLocality.blend'
 assert hashlib.sha256(sample.read_bytes()).hexdigest()=='19e5881261fa950acefb9dad10d45af9855b529c0f93a8de26691a45898ef0d3'
 with bpy.data.libraries.load(str(sample),link=False) as (src,dst):dst.scenes=src.scenes;dst.texts=src.texts
 for text in dst.texts:
  if text:text.use_fake_user=True
 sc=next(s for s in dst.scenes if load_environment(s));sc.name='BC Fence topology integrated UI';NAME=sc.name;window=bpy.context.window;window.scene=sc
 old,city=load_environment(sc),load_city(sc);verify_capture(sc,old,city)
 # Explicit API preparation, not the UI demonstration: flat separate village,
 # real road, one real house/site/gate parcel, two adjacent fence-only parcels.
 from building_creator.generators.environment import hillside
 from building_creator.core.city import CityDocument,placement,footprint
 from building_creator.application.commands.village import group_existing,capture,merge
 from building_creator.application.commands.roads import propose as road
 from building_creator.application.commands.road_frontage import propose as frontage
 from building_creator.application.commands.parcels import edit
 from building_creator.application.commands.environment import connect_placement
 from building_creator.application.commands.fences import propose as fence
 from building_creator.profiles.authoring import create_blueprint
 small=hillside(size=128,road=False);g=next(iter(small.data['grounds']));small=small.edited(lambda d:(d['vegetation'].clear(),d['grounds'][g].update(slope=[0,0],amplitude=0)))
 small,town,owner=group_existing(small,CityDocument(),'Topology fixture',pivot=[0,0,0]);region=next(iter(small.data['regions']))
 q=road(small,town,'',region,'CREATE',position=[-56,0,.06],end_position=[56,0,.06],width=4,sidewalk=1);assert not q['blocked'],q['report'];small=q['environment'];town=q['city'];road_id=q['report']['road_id']
 small,town,rep=frontage(small,town,region,road_id,offset=8,count=1,width=20,depth=24,setback=2,name='Topology A occupied');assert not rep[0]['reasons'],rep
 a=rep[0]['parcel_id'];pids=[a]
 for label,x in [('B',-20),('C',0)]:
  small,town,rep=edit(small,town,region,None,'CREATE',points=[[x,5],[x+20,5],[x+20,29],[x,29]],name='Topology '+label);pids.append(rep[0]['parcel_id'])
 bp=create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0,'site.width':6,'site.depth':5})
 frame=small.data['grounds'][g]['frame_id'];p=placement(bp.building_id,(-38,17,0));p.update(owner_id=owner,frame_id=frame,environment_id=small.building_id)
 town=town.edited(lambda d:(d['designs'].__setitem__(bp.building_id,{'design_id':bp.building_id,'name':'Topology real house','owner_id':owner}),d['placements'].__setitem__(p['placement_id'],p)))
 small,town=connect_placement(small,town,p['placement_id'],footprint(bp.parameters),g,margin=3,parcel_id=a);site_id=town.data['placements'][p['placement_id']]['site_id']
 # Fixture support must use the realized protected terrain triangles. A flat
 # recipe still contains road/access transitions; constant zero is invalid.
 from building_creator.generators.environment import EnvironmentGenerator
 from building_creator.core.ground_surface import mesh_height
 terrain=[v.payload['geometry'] for v in EnvironmentGenerator().generate(small).components if v.component['semantic'].startswith('terrain:')]
 for mesh in terrain:mesh['triangles']=mesh['faces']
 def prepared_support(xy):
  heights=[]
  for mesh in terrain:
   try:heights.append(mesh_height(mesh,*xy))
   except ValueError:pass
  if not heights:raise ValueError('Fixture fence support outside actual terrain')
  return max(heights)
 q=fence(small,town,a,'CREATE',gate_kind='SWING',site_id=site_id,sample=prepared_support);assert not q['blocked'],q['report'];small=q['environment']
 for pid,active in ((pids[1],(0,2,3)),(pids[2],(0,1,2))):
  q=fence(small,town,pid,'CREATE',gate_kind='NONE',omitted=True,sample=prepared_support);assert not q['blocked'],q['report'];small=q['environment']
  for index in active:
   q=fence(small,town,pid,'EDIT',edge=index,scope='EDGE',gate_kind='KEEP',sample=prepared_support);assert not q['blocked'],q['report'];small=q['environment']
 preset=capture(small,town,owner,{bp.building_id:bp});desired,new_city,bps,vid=merge(old,city,preset,[8000,0,0])
 with runtime.MutationGuard():
  for value in commit_steps(sc,old,desired,city,new_city,bps):
   if value=='WAIT':time.sleep(.001)
 env=load_environment(sc);city=load_city(sc);verify_capture(sc,env,city)
 controlled={v['name'].split()[1]:k for k,v in env.data['parcels'].items() if v['owner_id']==vid};assert set(controlled)=={'A','B','C'},controlled
 a,b,c=(controlled[k] for k in ('A','B','C'));region=env.data['parcels'][a]['region_id'];s=sc.bc_environment;s.region_selection_id=region;s.parcel_selection_id=a;s.parcel_operation='SPLIT';s.parcel_cut_edge_a=2;s.parcel_cut_edge_b=4;s.parcel_cut_t_a=19/24;s.parcel_cut_t_b=5/24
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
 (O/'fixture.json').write_text(json.dumps({'prepared_API_not_UI':True,'source_sample':str(sample),'source_sha256':manifest['source_sha256'],'owner_id':vid,'region_id':region,'parcel_ids':controlled,'scope':'Accepted17-building689-row sample preserved; added flat village has one real house/site/SWING gate and3independent fences. A for occupied split; adjacent B/C for merge. Actual UI actions still required. Not F/W/M.'},indent=2),encoding='utf8')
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
