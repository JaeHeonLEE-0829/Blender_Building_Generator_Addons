"""Installed protected Asset whole-preset transition UI; API fixture, actual private native events."""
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
 from building_creator.application.commands import village_assets as resources
 from building_creator.application.commands.designs import capture_preset
 from building_creator.application.services.building import BuildingService
 from building_creator.application.services.diagnostics import Diagnostics
 from building_creator.blender.persistence import presets
 sys.path.insert(0,str(R/'tests/unit'))
 from test_assets_sdk import asset_document
 sc=bpy.data.scenes.new('Copied part and material rollback UI');bpy.context.window.scene=sc;NAME=sc.name
 params={'building.style':'SEOUL_LOWRISE','building.floor_count':2,'vegetation.count':0}
 bp=create_blueprint('APARTMENT',parameters=params)
 bp=bp.edited(lambda d:d['extensions'].update({'vendor.preset.fixture':{'future':[1,2,3]}}))
 with runtime.MutationGuard():bp,plan,_=runtime.service(sc).generate(bp)
 CID=next(k for k,v in bp.to_dict()['components'].items() if v['semantic']=='OPENING.WINDOW.SLIDING');BID=bp.building_id
 target_stage=bp.component(CID)['extensions']['org.buildingcreator.authoring']['stage']
 def owned(design,prior,label,opaque):
  cid=next(k for k,c in design.to_dict()['components'].items() if c['semantic']=='OPENING.WINDOW.SLIDING')
  asset=asset_document(label);asset['semantic']=design.component(cid)['semantic'];asset['extensions']['vendor.opaque']={'source_id':design.building_id,'keep':[7,8]}
  from building_creator.core.values import Transform,stable_id
  local=Transform(space='ASSET').to_dict()
  asset['anchors']=[{'anchor_id':stable_id('anc',asset['asset_id'],'origin'),'role':'SOURCE.ORIGIN','transform':local,'tags':['literal',opaque]}]
  asset['ports']=[{'port_id':stable_id('port',asset['asset_id'],'optional'),'type':'ELECTRICAL','transform':local,'direction':[1,0,0],'required':False,'capacity':{'vendor_opaque_owner_id':opaque,'vendor_nested':{opaque:[opaque]}}}]
  geometry=prior.by_id[cid].payload['geometry'];rec=resources.record(asset,geometry)
  binding={'asset_id':asset['asset_id'],'asset_version':asset['version'],'content_hash':asset['content_hash'],'binding_mode':'EXACT'}
  design=design.edited(lambda d:d['asset_bindings'].update({cid:binding}));return resources.attach(design,[rec],{cid:binding}),rec
 incoming=create_blueprint('APARTMENT',parameters={**params,'material.color':[.24,.39,.30,1]})
 bp,record=owned(bp,plan,'Retained full window with opaque values',incoming.building_id)
 with runtime.MutationGuard():bp,plan,_=runtime.service(sc).generate(bp,plan)
 incoming,p2,_=BuildingService(None,Diagnostics()).prepare(incoming);incoming,record2=owned(incoming,p2,'Incoming full window',bp.building_id)
 incoming,p2,_=BuildingService(None,Diagnostics()).prepare(incoming)
 library=O/'preset-library';library.mkdir();presets.directory=lambda:library
 incoming_path=presets.save(capture_preset(incoming,'Incoming green building'),library)
 synchronize(sc.bc_settings,bp);sc.bc_settings.stage=target_stage;sc.bc_settings.language='KO';sc.bc_settings.building_preset='NONE'
 for o in sc.objects:o.select_set(False)
 part=next(o for o in sc.objects if o.get('bc_component_id')==CID);part.select_set(True);sc.view_layers[0].objects.active=part
 # API fixture only: existing dormant user binding, noncanonical Blueprint
 # whitespace, and one predeclared fault after actual document publication.
 from building_creator.blender.adapters.execution import BlenderExecutionAdapter
 user_material=bpy.data.materials.new('Existing dormant user material');user_material['vendor.user_fixture']=True
 user_mesh=bpy.data.meshes.new('Original independent material owner mesh');user_mesh.from_pydata([(0,0,0),(1,0,0),(0,1,0)],[],[(0,1,2)]);user_mesh.materials.append(user_material)
 user_object=bpy.data.objects.new('Original independent material owner',user_mesh);sc.collection.objects.link(user_object);user_object.hide_render=True;user_object.hide_set(True);user_object['vendor.fixture']={'keep':[4,5,6]}
 wall=next(o for o in sc.objects if o.type=='MESH' and any(v.material and v.material.get('bc_material_role')=='wall' for v in o.material_slots))
 wall.material_slots[0].link='OBJECT';wall.material_slots[0].material=user_material;wall.material_slots[0].link='DATA'
 for text in bpy.data.texts:
  if text.get('bc_building_id')==BID and text.get('bc_role') in ('blueprint','manifest'):text.from_string('\n'+text.as_string()+'\n  ')
 _persist=BlenderExecutionAdapter.persist_steps
 def fault_once(adapter,design,result):
  yield from _persist(adapter,design,result)
  flag=O/'fault-after-persist.json'
  if flag.exists():
   flag.rename(O/'fault-after-persist-consumed.json')
   raise RuntimeError('Explicit private after-document publication fault')
 BlenderExecutionAdapter.persist_steps=fault_once
 (O/'fault-after-persist.json').write_text('{"stage":"after both authority Text publications","one_shot":true}',encoding='utf8')
 manifest=json.loads((E/'slot-rollback-source.json').read_text(encoding='utf8'));assert all(hashlib.sha256((installed/n).read_bytes()).hexdigest()==h for n,h in manifest['files'].items())
 # Presentation only: unchanged production expert panel first, other panels closed.
 for cls in list(building_creator._registered):
  if isinstance(cls,type) and issubclass(cls,bpy.types.Panel) and cls.bl_space_type=='VIEW_3D' and cls.is_registered:
   bpy.utils.unregister_class(cls);cls.bl_options=set() if cls.__name__=='BC_PT_building' else {'DEFAULT_CLOSED'}
   if cls.__name__=='BC_PT_building':cls.bl_parent_id='';cls.bl_order=-1000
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
 (O/'fixture.json').write_text(json.dumps({'source_sha256':manifest['source_sha256'],'API_preparation_not_UI':'One-shot post-publication failure, dormant user material and Blueprint whitespace are API test preparation. Existing two-floor Seoul building with exact full window, optional port and anchor. Opaque capacity keys/values and anchor tags deliberately equal incoming RNG identity. Independent incoming preset prepared by API; no transition or native input performed by fixture. Production panel draw/operators unchanged.','scene':NAME,'building_id':BID,'component_id':CID,'stage':target_stage,'record':record,'incoming_record':record2,'incoming_path':str(incoming_path),'raw_before':bp.dumps(),'plan_before':plan.manifest(),'matrix_before':list(map(list,part.matrix_world))},ensure_ascii=False,indent=2),encoding='utf8')
 sequence=0;last=-1;first=True;pending=[]
 def foreground_pid():
  u=ctypes.windll.user32;u.GetForegroundWindow.restype=wintypes.HWND;pid=wintypes.DWORD();u.GetWindowThreadProcessId(u.GetForegroundWindow(),ctypes.byref(pid));return pid.value
 def observe():
  current=bpy.data.scenes[NAME];b=load_blueprint(BID);p=load_plan(BID);s=current.bc_settings
  issues=runtime.service(current).health(b,p)
  target=next(o for o in current.objects if o.get('bc_component_id')==CID)
  state={'sequence':sequence,'pid':os.getpid(),'source_sha256':manifest['source_sha256'],'loaded_path':building_creator.__file__,'all_loaded_modules_installed':all(Path(v.__file__).resolve().is_relative_to(installed) for n,v in sys.modules.items() if n.startswith('building_creator') and getattr(v,'__file__',None)),'raw':b.dumps(),'plan_hash':p.hash,'binding':b.to_dict()['asset_bindings'].get(CID),'raw_texts':{t['bc_role']:t.as_string() for t in bpy.data.texts if t.get('bc_building_id')==BID},'materials':{v.name:{'users':v.users,'fake':v.use_fake_user,'vendor_user_fixture':bool(v.get('vendor.user_fixture'))} for v in bpy.data.materials},'fault_consumed':(O/'fault-after-persist-consumed.json').exists(),'stage':s.stage,'selected_preset':s.building_preset,'preset_files':[str(p) for p in library.glob('*.json')],'health':[str(v) for v in issues],'target_id':target.get('bc_component_id'),'matrix':tuple(map(tuple,target.matrix_world)),'vertices':[tuple(v.co) for v in target.data.vertices],'stage_states':{v['stage_type']:v['state'] for v in b.to_dict()['stage_graph']['nodes'].values()},'tasks':runtime.monitor.recent()[:5],'foreground_pid':foreground_pid()}
  with bpy.context.temp_override(window=window,area=area,region=next(r for r in area.regions if r.type=='WINDOW')):bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP',iterations=1);bpy.ops.screen.screenshot(filepath=str(O/f'ui-{sequence}.png'))
  (O/f'state-{sequence}.json').write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf8');(O/'state.json').write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf8')
 def tick():
  global first,sequence,last,pending
  try:
   if first:
    assert window.workspace
    with bpy.context.temp_override(window=window,area=area,region=next(r for r in area.regions if r.type=='WINDOW')):
     if not area.spaces.active.show_region_ui:area.spaces.active.show_region_ui=True
     rv=area.spaces.active.region_3d;rv.view_location=(0,0,3);rv.view_distance=30;rv.view_rotation=(.82,.42,.18,.33);rv.view_perspective='ORTHO';area.tag_redraw();bpy.ops.ed.undo_push(message='Private copied part preset fixture')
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
