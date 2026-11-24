"""Private production panels through MCP/native event_simulate, no OS input."""
try:
 from pathlib import Path
 import bpy,sys,os,json,hashlib,traceback,tempfile,ctypes
 from ctypes import wintypes
 R=Path(__file__).resolve().parents[2];O=Path(sys.argv[sys.argv.index('--')+1]).resolve();O.mkdir(parents=True,exist_ok=True)
 assert Path(tempfile.gettempdir()).resolve()==(O/'private-temp').resolve()
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path.insert(0,str(installed.parent))
 import building_creator
 assert Path(building_creator.__file__).resolve().is_relative_to(installed)
 if not building_creator._registered:building_creator.register()
 from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
 from building_creator.blender.adapters.city import load_city,CityAdapter,source_scene
 from building_creator.blender.adapters.execution import load_blueprint,load_plan,BlenderExecutionAdapter
 from building_creator.operators.jobs import generation_running
 from building_creator.operators.facilities import _drafts as facility_drafts
 from building_creator.operators.utility_connections import _drafts as utility_drafts
 from building_creator.validation.reconciliation import reconcile
 sample=O.parent/'ui-village-lighting-resumed/VillageLighting.blend'
 with bpy.data.libraries.load(str(sample),link=False) as (src,dst):dst.scenes=src.scenes;dst.texts=src.texts
 for text in dst.texts:
  if text:text.use_fake_user=True
 scene=next(t for t in dst.scenes if load_environment(t));bpy.context.window.scene=scene;scene.name='BC village assets';NAME=scene.name
 expected=json.loads((O.parent/'village-lighting-resumed-ui-mcp/saved-raw-text.json').read_text(encoding='utf8'));assert expected=={k:scene.get(k) for k in expected}
 from building_creator.application.commands.village_resources import KEY as RESOURCE_KEY
 from building_creator.blender.adapters.assets import registry,source_snapshots
 from building_creator.application.services.building import BuildingService
 from building_creator.assets import Asset
 from building_creator.core.values import stable_id,canonical_json,digest,Transform
 from building_creator.blender import runtime
 env0=load_environment(scene);city0=load_city(scene);chosen_owner=next(v for v,item in env0.data['villages'].items() if RESOURCE_KEY in item.get('extensions',{}));chosen_bid=next(p['design_id'] for p in city0.data['placements'].values() if p['owner_id']==chosen_owner);bp=load_blueprint(chosen_bid);bp_before=bp.hash;cid=next(k for k,v in bp.to_dict()['components'].items() if 'WINDOW' in v['semantic'])
 mesh=bpy.data.meshes.new('Owned portable window source');mesh.from_pydata([(0,0,0),(1,0,0),(1,0,1),(.5,0,1.35),(0,0,1)],[],[(0,1,2,3,4)]);mesh.use_fake_user=True;obj=bpy.data.objects.new('Owned portable custom window',mesh);obj.use_fake_user=True
 aid=stable_id('ast','private portable window UI fixture');asset={'asset_schema_version':'1.0.0','asset_id':aid,'version':'1.0.0','type':'STATIC_ASSET','semantic':bp.to_dict()['components'][cid]['semantic'],'display_name':'Private portable pentagonal window','content_hash':digest({'vertices':[list(v.co) for v in mesh.vertices],'faces':[list(f.vertices) for f in mesh.polygons]}),'source':{'kind':'OBJECT','locator':'object://'+obj.name},'adapter_transform':Transform(space='ASSET').to_dict(),'anchors':[],'ports':[],'clearance':[],'compatibility':{k:[] for k in ('building_types','architectural_styles','regions','eras','hosts','render_styles','required_capabilities')},'lod':{},'thumbnail':{'mode':'AUTO_STUDIO','path':'cache://private-window','profile':'WINDOW_FRONT','version':1},'extensions':{'vendor':{'opaque':chosen_bid,'source_object_name_is_metadata_not_identity':obj.name}}};Asset.from_dict(asset)
 text=bpy.data.texts.new('Owned portable window Asset document');text.use_fake_user=True;text['bc_role']='asset';text['bc_asset_id']=aid;text.write(canonical_json(asset));assets=registry();candidate=bp.edited(lambda d:d['asset_bindings'].update({cid:{'asset_id':aid,'asset_version':'1.0.0','content_hash':asset['content_hash'],'binding_mode':'EXACT'}}))
 with runtime.MutationGuard():compiled,asset_plan,_=BuildingService(BlenderExecutionAdapter(source_scene(chosen_bid)),runtime.diagnostics(),assets=assets,asset_realizations=source_snapshots(assets)).generate(candidate,load_plan(chosen_bid))
 (O/'asset-fixture.json').write_text(json.dumps({'prepared_not_UI':True,'source_sample':str(sample),'owner':chosen_owner,'design_id':chosen_bid,'component_id':cid,'old_blueprint_hash':bp_before,'prepared_blueprint_hash':compiled.hash,'asset':asset,'source_geometry':{'vertices':[list(v.co) for v in mesh.vertices],'faces':[list(f.vertices) for f in mesh.polygons]},'source_object':obj.name,'source_text':text.name,'scope':'One actual Asset assignment via existing BuildingService; actual user UI work begins at saving/selecting/importing this resource bundle'},indent=2),encoding='utf8')
 baseline=load_environment(scene).to_dict();city_baseline=load_city(scene).dumps();designs={bid:load_blueprint(bid).hash for bid in load_city(scene).data['designs']};physical={o['bc_environment_component']:facts(o) for o in scene.objects if o.get('bc_environment_component')}
 assert building_creator.bl_info['version']==(0,8,41)
 from building_creator.blender import look_runtime as look,thumbnail_jobs
 from building_creator.ui import preset_browser
 from building_creator.blender.adapters.scene_look import load_look,world_facts,sun_facts,SceneLookAdapter
 (O/'fixture.json').write_text(json.dumps({'prepared_not_UI':True,'sample':str(sample),'scope':'previous verified38 integrated14house/19parcel/388plant/road/pole/wire/HDRI sample; empty environment import by actual UI only'},indent=2),encoding='utf8')
 import addon as private_mcp
 private_mcp.register();private_mcp._blendermcp_unregister_auto_start()
 for sc in bpy.data.scenes:
  sc.blendermcp_auto_start_server=False
  for prop in ('polyhaven','hyper3d','sketchfab','polypizza','hunyuan3d'):setattr(sc,'blendermcp_use_'+prop,False)
 private_server=private_mcp.BlenderMCPServer(host='127.0.0.1',port=0);private_server.start();assert private_server.running
 (O/'mcp-endpoint.json').write_text(json.dumps({'pid':os.getpid(),'host':'127.0.0.1','port':private_server.socket.getsockname()[1],'addon_path':private_mcp.__file__,'addon_sha256':hashlib.sha256(Path(private_mcp.__file__).read_bytes()).hexdigest(),'scope':'private test process only','private_root':str(O)},indent=2),encoding='utf8')
 for cls in list(building_creator._registered):
  if isinstance(cls,type) and issubclass(cls,bpy.types.Panel) and cls.bl_space_type=='VIEW_3D' and cls.__name__ not in ('BC_PT_environment','BC_PT_scene_look') and cls.is_registered:bpy.utils.unregister_class(cls)
 owners={f['owner_id'] for f in baseline.get('fences',{}).values() if f.get('gate')}
 from building_creator.application.commands.village_resources import KEY as RESOURCE_KEY
 owner=next(v for v,item in baseline['villages'].items() if RESOURCE_KEY in item.get('extensions',{}))
 last=bpy.context.window_manager.operator_properties_last('building_creator.village');last.village_id=next(v for v in owners if v!=owner)
 scene.bc_environment.village=owner;scene.cursor.location=(3600,0,0)
 pref=bpy.context.preferences.view;prop=pref.bl_rna.properties.get('filebrowser_display_type')
 assert prop and any(v.identifier=='SCREEN' for v in prop.enum_items),'Private file picker must stay in the unfocused existing window'
 pref.filebrowser_display_type='SCREEN'
 (O/'prepared-selection.json').write_text(json.dumps({'owner':owner,'name':baseline['villages'][owner]['name'],'selected_by_preparation_not_UI':True,'import_cursor':[3600,0,0],'source_raw':{k:scene.get(k) for k in expected},'library':str(__import__('building_creator.blender.persistence.villages',fromlist=['directory']).directory()),'filebrowser_display_type':pref.filebrowser_display_type},indent=2),encoding='utf8')
 bpy.context.preferences.edit.use_global_undo=True;bpy.context.preferences.view.show_splash=False
 area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D');area.spaces.active.show_region_ui=True;rv=area.spaces.active.region_3d;rv.view_location=(3600,0,0);rv.view_rotation=(.92,.38,0,0);rv.view_distance=50;rv.view_perspective='ORTHO'
 bpy.ops.ed.undo_push(message='Private utility UI fixture');first=True;sequence=0;last_observed=None
 def foreground_pid():
  u=ctypes.windll.user32;u.GetForegroundWindow.restype=wintypes.HWND;u.GetWindowThreadProcessId.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.DWORD)];pid=wintypes.DWORD();u.GetWindowThreadProcessId(u.GetForegroundWindow(),ctypes.byref(pid));return pid.value
 def verify_native(current):
  env,c=load_environment(current),load_city(current);p=load_environment_plan(current)
  assert not reconcile(p,EnvironmentAdapter(current).bindings(env.building_id))
  assert not reconcile(c.plan(env.data['frames']),CityAdapter(current).bindings(c.building_id))
  for category in ('grounds','regions','roads','sites','parcels','fences','vegetation','facilities','utility_spans','road_junctions','region_junctions'):
   assert all(env.data.get(category,{}).get(k)==v for k,v in baseline.get(category,{}).items()),category
  original_city=json.loads(city_baseline)
  for cat in ('designs','placements'):assert all(c.data[cat].get(k)==v for k,v in original_city[cat].items()),cat
  for bid in c.data['designs']:
   assert load_blueprint(bid).hash==load_plan(bid).input_hash;assert not reconcile(load_plan(bid),BlenderExecutionAdapter(source_scene(bid)).bindings(bid))
  for cid,v in physical.items():
   matches=[o for o in current.objects if o.get('bc_environment_component')==cid];assert len(matches)==1 and facts(matches[0])==v,cid
 last_verified=None
 def observe():
  global last_verified
  current=bpy.data.scenes.get(NAME);env,c=load_environment(current),load_city(current)
  token=(current.get('bc_environment_document'),current.get('bc_city_document'),current.get('bc_scene_look_document'))
  checked=token!=last_verified
  if checked:verify_native(current);last_verified=token
  current_look=load_look(current);baseline_look=json.loads(expected['bc_scene_look_document']);assert current_look.building_id==baseline_look['look_id']
  look_draft=look._drafts.get(current.as_pointer())
  assert not reconcile(look_draft['plan'] if look_draft else current_look.plan(),SceneLookAdapter(current).bindings(current_look.building_id))
  manifest=json.loads((O.parent/'village-assets-source.json').read_text());assert all(hashlib.sha256((installed/n).read_bytes()).hexdigest()==v for n,v in manifest['files'].items())
  from building_creator.operators.village import _drafts
  draft=_drafts.get(current.as_pointer());result={'sequence':sequence,'pid':os.getpid(),'foreground_pid':foreground_pid(),'source_sha256':manifest['source_sha256'],'loaded_path':building_creator.__file__,'all_loaded_modules_installed':all(Path(m.__file__).resolve().is_relative_to(installed) for n,m in sys.modules.items() if n.startswith('building_creator') and getattr(m,'__file__',None)),'native_API_only':True,'original_authority_preserved':True,'full_native_preservation_checked_this_checkpoint':checked,'raw':{k:current.get(k) for k in expected},'look_preview':bool(look_draft),'look_preset_path':current.bc_environment.look_preset_path,'look_hdri':current.bc_environment.look_hdri,'preview':bool(draft),'preview_documents':[draft['result'][0].dumps(),draft['result'][1].dumps()] if draft else None,'message':current.bc_environment.message,'selected_village':current.bc_environment.village,'counts':{k:len(env.data.get(k,{})) for k in ('villages','fences','parcels','utility_spans','facilities')},'placements':len(c.data['placements']),'library':str(__import__('building_creator.blender.persistence.villages',fromlist=['directory']).directory())}
  result['browser']=[{'mode':v.mode,'query':v.query,'selected_ids':sorted(v.selected_ids),'items':[{k:str(x) if isinstance(x,Path) else x for k,x in i.items() if k!='preview'} for i in v.library.items.values()],'error':v.library.error,'message':v.message} for v in preset_browser._views.values()]
  result['areas']=[]
  for window in bpy.context.window_manager.windows:
   if window.scene!=current:continue
   for a in window.screen.areas:
    a.tag_redraw();row={'type':a.type,'x':a.x,'y':a.y,'width':a.width,'height':a.height}
    params=getattr(a.spaces.active,'params',None)
    if params:row.update(directory=str(getattr(params,'directory','')),filename=str(getattr(params,'filename','')))
    result['areas'].append(row)
   shot=next(iter(window.screen.areas),None)
   if shot:
    with bpy.context.temp_override(window=window,area=shot,region=next(r for r in shot.regions if r.type=='WINDOW')):bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP',iterations=2);bpy.ops.screen.screenshot(filepath=str(O/f'ui-{sequence}.png'))
  (O/f'state-{sequence}.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8');(O/'state.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
 def tick():
  global first,sequence,last_observed
  try:
   current=bpy.data.scenes.get(NAME)
   if current is None:return .5
   if first:
    first=False;area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D');next(r for r in area.regions if r.type=='UI').active_panel_category='Building Creator';area.tag_redraw();return 1.
   request=O/'request.json'
   if request.exists():
    q=json.loads(request.read_text(encoding='utf8'));request.unlink();sequence=q['sequence'];assert foreground_pid()!=os.getpid(),'No native events while this private helper is foreground'
    if q.get('quit'):os._exit(0)
    window=next(w for w in bpy.context.window_manager.windows if w.scene==current)
    for event in q.get('events',[]):window.event_simulate(**event)
    return .6
   if generation_running(exclude_look=True) or current.bc_environment.busy or thumbnail_jobs.busy():return .1
   if sequence!=last_observed:observe();last_observed=sequence
   return .3
  except BaseException:(O/'error.txt').write_text(traceback.format_exc(),encoding='utf8');os._exit(1)
 bpy.app.timers.register(tick,first_interval=1,persistent=True)
except BaseException:
 import os,sys,traceback
 from pathlib import Path
 taskRoot=Path(sys.argv[sys.argv.index('--')+1]);(taskRoot/'startup-error.txt').write_text(traceback.format_exc(),encoding='utf8');sys.stdout.flush();sys.stderr.flush();os._exit(1)
