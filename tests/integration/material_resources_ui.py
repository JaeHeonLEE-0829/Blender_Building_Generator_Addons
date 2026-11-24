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
 sample=O.parent/'ui-asset-surface-final/AssetSurface.blend'
 with bpy.data.libraries.load(str(sample),link=False) as (src,dst):dst.scenes=src.scenes;dst.texts=src.texts
 for text in dst.texts:
  if text:text.use_fake_user=True
 scene=next(t for t in dst.scenes if load_environment(t));bpy.context.window.scene=scene;scene.name='BC Static material copy';NAME=scene.name
 expected=json.loads((O.parent/'design-scope-ui-mcp/saved-raw-text.json').read_text(encoding='utf8'));assert expected=={k:scene.get(k) for k in expected}
 from building_creator.application.commands.village_assets import KEY as COPIED_ASSETS
 from building_creator.application.services.building import BuildingService
 from building_creator.blender.adapters.assets import registry
 from building_creator.blender.adapters.city import root_for
 from building_creator.core.values import canonical_json,digest
 from collections import Counter
 from building_creator.blender.property_groups.settings import synchronize
 sys.path.insert(0,str(R/'tests/unit'));from test_assets_sdk import asset_document
 from building_creator.blender.adapters.execution import object_facts
 from mathutils import Matrix
 saved_scope=json.loads((O.parent/'design-scope-ui-mcp/saved.json').read_text(encoding='utf8'));city0=load_city(scene);target_edit_bid=saved_scope['individual_design'];bp=load_blueprint(target_edit_bid);pid=saved_scope['selected_placement'];root=root_for(scene,pid);cid=next(iter(bp.to_dict()['asset_bindings']));part=next(o for o in source_scene(target_edit_bid).objects if o.get('bc_component_id')==cid)
 mesh=part.data.copy()
 for key in list(mesh.keys()):
  if key.startswith('bc_'):del mesh[key]
 for layer in list(mesh.uv_layers):mesh.uv_layers.remove(layer)
 uv=mesh.uv_layers.new(name='User authored render UV')
 for face in mesh.polygons:
  face.use_smooth=True
  for index,i in enumerate(face.loop_indices):uv.data[i].uv=((index%2)*.8+.1,(index//2%2)*.7+.15)
 mesh.normals_split_custom_set([list(face.normal) for face in mesh.polygons for _ in face.loop_indices]);mesh['vendor']={'nested':{'preserve':True}}
 user_source=bpy.data.objects.new('Owned user UV normal window',mesh);scene.collection.objects.link(user_source);user_source.location=(5100,0,0);user_source['vendor_source_id']='native-material-fixture45';bevel=user_source.modifiers.new('User bevel retained','BEVEL');bevel.width=.012;bevel.segments=2;scene.view_layers[0].update();

 # Prepared native source only: actual registration/assignment must use UI.
 for index,old in enumerate(list(mesh.materials)):mesh.materials[index]=old.copy() if old else None
 material=mesh.materials[0];tree=material.node_tree;shader=next(n for n in tree.nodes if n.type=='BSDF_PRINCIPLED')
 image=bpy.data.images.new('Owned user original image45',width=4,height=4,alpha=True,float_buffer=True);image.colorspace_settings.name='Non-Color'
 image.pixels[:]=[c for y in range(4) for x in range(4) for c in ((.08 if (x+y)%2 else .85),(.65 if x%2 else .12),(.2 if y%2 else .72),1.)]
 tex=tree.nodes.new('ShaderNodeTexImage');tex.image=image;coords=tree.nodes.new('ShaderNodeUVMap');coords.uv_map=uv.name;tree.links.new(coords.outputs['UV'],tex.inputs['Vector']);tree.links.new(tex.outputs['Color'],shader.inputs['Base Color'])
 aux=mesh.uv_layers.new(name='User secondary UV preserved45')
 for i,v in enumerate(aux.data):v.uv=(i*.001+2.,i*.002+3.)
 mesh.uv_layers.active_index=1;uv.active_render=True
 attr=mesh.attributes.new('User shader tint45','FLOAT_COLOR','CORNER')
 for i,v in enumerate(attr.data):v.color=(.7,.8,.9,1.)
 from building_creator.blender.material_resources import capture as capture_material
 source_shader_records=[capture_material(m) if m else None for m in mesh.materials]
 (O/'source-material-records.json').write_text(json.dumps(source_shader_records,indent=2),encoding='utf8')
 source_facts=object_facts(user_source)
 for obj in scene.objects:obj.select_set(False)
 root.select_set(True);scene.view_layers[0].objects.active=root;synchronize(scene.bc_settings,bp);settings=scene.bc_settings;settings.asset_source=user_source;settings.asset_target=part;settings.asset_choice='NONE';scene.bc_city.editing_placement='';scene.bc_city.edit_scope='ALL';settings.stage='MATERIALS'
 (O/'surface-fixture.json').write_text(json.dumps({'prepared_not_UI':True,'sample':str(sample),'target_bid':target_edit_bid,'component_id':cid,'semantic':bp.to_dict()['components'][cid]['semantic'],'placement_id':pid,'original_blueprint':bp.dumps(),'source_facts':source_facts,'static_shader_records':'source-material-records.json','scope':'User source window with static image shader, named render/secondary UV, corner color attribute, normals and bevel prepared through API. Registration dialog, source metadata, selected immutable Asset, assignment, UndoRedo must use actual UI.'},indent=2),encoding='utf8')
 baseline=load_environment(scene).to_dict();city_baseline=load_city(scene).dumps();designs={bid:load_blueprint(bid).hash for bid in load_city(scene).data['designs']};physical={o['bc_environment_component']:facts(o) for o in scene.objects if o.get('bc_environment_component')}
 assert building_creator.bl_info['version']==(0,8,45)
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
  if isinstance(cls,type) and issubclass(cls,bpy.types.Panel) and cls.bl_space_type=='VIEW_3D' and cls.__name__ not in ('BC_PT_city','BC_PT_building','BC_PT_workflow') and cls.is_registered:bpy.utils.unregister_class(cls)
 owners={f['owner_id'] for f in baseline.get('fences',{}).values() if f.get('gate')}
 from building_creator.application.commands.village_resources import KEY as RESOURCE_KEY
 owner=next(p['owner_id'] for p in city0.data['placements'].values() if p['design_id']==target_edit_bid)
 last=bpy.context.window_manager.operator_properties_last('building_creator.village');last.village_id=next(v for v in owners if v!=owner)
 scene.bc_environment.village=owner;scene.cursor.location=(3200,0,0)
 pref=bpy.context.preferences.view;prop=pref.bl_rna.properties.get('filebrowser_display_type')
 assert prop and any(v.identifier=='SCREEN' for v in prop.enum_items),'Private file picker must stay in the unfocused existing window'
 pref.filebrowser_display_type='SCREEN'
 (O/'prepared-selection.json').write_text(json.dumps({'owner':owner,'name':baseline['villages'][owner]['name'],'selected_by_preparation_not_UI':True,'import_cursor':[3200,0,0],'source_raw':{k:scene.get(k) for k in expected},'library':str(__import__('building_creator.blender.persistence.villages',fromlist=['directory']).directory()),'filebrowser_display_type':pref.filebrowser_display_type},indent=2),encoding='utf8')
 bpy.context.preferences.edit.use_global_undo=True;bpy.context.preferences.view.show_splash=False
 area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D');area.spaces.active.show_region_ui=True;rv=area.spaces.active.region_3d;rv.view_location=root.matrix_world.translation;rv.view_rotation=(.92,.38,0,0);rv.view_distance=50;rv.view_perspective='ORTHO'
 bpy.ops.ed.undo_push(message='Private utility UI fixture');first=True;sequence=0;last_observed=None
 def foreground_pid():
  u=ctypes.windll.user32;u.GetForegroundWindow.restype=wintypes.HWND;u.GetWindowThreadProcessId.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.DWORD)];pid=wintypes.DWORD();u.GetWindowThreadProcessId(u.GetForegroundWindow(),ctypes.byref(pid));return pid.value
 def verify_native(current):
  assert object_facts(next(o for o in current.objects if o.get('vendor_source_id')=='native-material-fixture45'))==source_facts
  env,c=load_environment(current),load_city(current);p=load_environment_plan(current)
  assert not reconcile(p,EnvironmentAdapter(current).bindings(env.building_id))
  assert not reconcile(c.plan(env.data['frames']),CityAdapter(current).bindings(c.building_id))
  for category in ('grounds','regions','roads','sites','parcels','fences','vegetation','facilities','utility_spans','road_junctions','region_junctions'):
   assert all(env.data.get(category,{}).get(k)==v for k,v in baseline.get(category,{}).items()),category
  original_city=json.loads(city_baseline)
  assert all(c.data['designs'].get(k)==v for k,v in original_city['designs'].items())
  for key,value in original_city['placements'].items():
   actual=c.data['placements'][key];assert actual==value or (key==pid and {k:v for k,v in actual.items() if k!='design_id'}=={k:v for k,v in value.items() if k!='design_id'} and actual['design_id'] not in original_city['designs'])
  for bid in c.data['designs']:
   assert load_blueprint(bid).hash==load_plan(bid).input_hash;assert not reconcile(load_plan(bid),BlenderExecutionAdapter(source_scene(bid)).bindings(bid))
  for bid,value in designs.items():
   if bid!=target_edit_bid:assert load_blueprint(bid).hash==value
  for cid,v in physical.items():
   matches=[o for o in current.objects if o.get('bc_environment_component')==cid];assert len(matches)==1 and facts(matches[0])==v,cid
 last_verified=None
 def observe():
  global last_verified
  current=bpy.data.scenes.get(NAME);env,c=load_environment(current),load_city(current)
  token=(current.get('bc_environment_document'),current.get('bc_city_document'),current.get('bc_scene_look_document'),load_blueprint(target_edit_bid).hash)
  checked=token!=last_verified
  if checked:verify_native(current);last_verified=token
  current_look=load_look(current);baseline_look=json.loads(expected['bc_scene_look_document']);assert current_look.building_id==baseline_look['look_id']
  look_draft=look._drafts.get(current.as_pointer())
  assert not reconcile(look_draft['plan'] if look_draft else current_look.plan(),SceneLookAdapter(current).bindings(current_look.building_id))
  manifest=json.loads((O.parent/'material-graph-source.json').read_text());assert all(hashlib.sha256((installed/n).read_bytes()).hexdigest()==v for n,v in manifest['files'].items())
  from building_creator.operators.village import _drafts
  draft=_drafts.get(current.as_pointer());result={'sequence':sequence,'pid':os.getpid(),'foreground_pid':foreground_pid(),'source_sha256':manifest['source_sha256'],'loaded_path':building_creator.__file__,'all_loaded_modules_installed':all(Path(m.__file__).resolve().is_relative_to(installed) for n,m in sys.modules.items() if n.startswith('building_creator') and getattr(m,'__file__',None)),'native_API_only':True,'original_authority_preserved':True,'full_native_preservation_checked_this_checkpoint':checked,'raw':{k:current.get(k) for k in expected},'edited_blueprint_raw':load_blueprint(target_edit_bid).dumps(),'asset_choice':current.bc_settings.asset_choice,'clipboard_sha256':hashlib.sha256(bpy.context.window_manager.clipboard.encode()).hexdigest(),'asset_texts':[{ 'asset_id':t.get('bc_asset_id'),'raw':t.as_string()} for t in bpy.data.texts if t.get('bc_role')=='asset'],'edit_scope':current.bc_city.edit_scope,'editing_placement':current.bc_city.editing_placement,'selected_design':c.data['placements'][pid]['design_id'],'selected_design_blueprint_raw':load_blueprint(c.data['placements'][pid]['design_id']).dumps(),'look_preview':bool(look_draft),'look_preset_path':current.bc_environment.look_preset_path,'look_hdri':current.bc_environment.look_hdri,'preview':bool(draft),'preview_documents':[draft['result'][0].dumps(),draft['result'][1].dumps()] if draft else None,'message':current.bc_environment.message,'selected_village':current.bc_environment.village,'counts':{k:len(env.data.get(k,{})) for k in ('villages','fences','parcels','utility_spans','facilities')},'placements':len(c.data['placements']),'library':str(__import__('building_creator.blender.persistence.villages',fromlist=['directory']).directory())}
  result['registration_static_material_copy_default']=bpy.context.window_manager.operator_properties_last('building_creator.register_asset').include_materials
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
