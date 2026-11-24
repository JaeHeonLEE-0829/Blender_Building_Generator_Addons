"""Private production ground UI through MCP/native events, no OS input."""
from pathlib import Path
import bpy,sys,os,json,traceback,tempfile,hashlib,ctypes
from ctypes import wintypes
try:
 R=Path(__file__).resolve().parents[2];O=Path(sys.argv[sys.argv.index('--')+1]).resolve();E=O.parent
 assert Path(tempfile.gettempdir()).resolve()==(O/'private-temp').resolve()
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path.insert(0,str(installed.parent))
 import building_creator
 assert Path(building_creator.__file__).resolve().is_relative_to(installed) and building_creator.bl_info['version']==(0,8,46)
 building_creator.register()
 from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
 from building_creator.blender.adapters.city import load_city
 from building_creator.blender.ground_sources import source_evidence
 from building_creator.operators.ground import _drafts
 from building_creator.operators.jobs import generation_running
 from building_creator.validation.reconciliation import reconcile
 from building_creator.application.commands.ground_resources import KEY
 from building_creator.blender import thumbnail_jobs
 scene=bpy.data.scenes.new('BC Independent ground material UI');bpy.context.window.scene=scene;NAME=scene.name
 mesh=bpy.data.meshes.new('Prepared external source ground');mesh.from_pydata([(-8,-6,0),(8,-6,0),(8,6,0),(-8,6,0)],[],[(0,1,2,3)]);mesh.update()
 uv=mesh.uv_layers.new(name='Prepared original UV')
 for target,p in zip(uv.data,((0,0),(1,0),(1,1),(0,1))):target.uv=p
 render=mesh.uv_layers.new(name='Ground render UV preserved')
 for target,p in zip(render.data,((0,0),(2,0),(2,2),(0,2))):target.uv=p
 render.active_render=True;mesh.uv_layers.active=uv
 attr=mesh.attributes.new('Owned user ground tint','FLOAT_COLOR','CORNER')
 for target in attr.data:target.color=(.7,.8,.9,1.)
 mesh.polygons[0].use_smooth=True;mesh.normals_split_custom_set([(0,0,1)]*4)
 original=bpy.data.objects.new('Original external ground retained',mesh);scene.collection.objects.link(original);original.location=(-30,0,0);original.rotation_euler.z=.1;original.scale=(1.1,.9,1);original['vendor']={'marker':'original','keep':7}
 material=bpy.data.materials.new('Original static ground material');material.use_nodes=True;mesh.materials.append(material)
 shader=next(n for n in material.node_tree.nodes if n.type=='BSDF_PRINCIPLED');shader.inputs['Roughness'].default_value=.8
 image=bpy.data.images.new('Original ground HDR pixels retained',width=4,height=4,alpha=True,float_buffer=True);image.colorspace_settings.name='Non-Color';image.pixels[:]=[v for y in range(4) for x in range(4) for v in ((.06 if (x+y)%2 else .48),(.32 if (x+y)%2 else .72),(.10 if (x+y)%2 else 1.4),1.)];image['vendor']={'preserve':{'weights':[1,2,3]}};image.display_aspect=(.8,1.2)
 texture=material.node_tree.nodes.new('ShaderNodeTexImage');texture.image=image;texture.interpolation='Closest';coords=material.node_tree.nodes.new('ShaderNodeUVMap');coords.uv_map=render.name;material.node_tree.links.new(coords.outputs['UV'],texture.inputs['Vector']);material.node_tree.links.new(texture.outputs['Color'],shader.inputs['Base Color'])
 scene.view_layers[0].update();scene.bc_environment.ground=original;scene.bc_environment.size=32;scene.cursor.location=(0,0,0)
 original.select_set(True,view_layer=scene.view_layers[0]);scene.view_layers[0].objects.active=original
 SOURCE=source_evidence(scene,original,include_resources=True)
 recovered=None
 if len(sys.argv)>sys.argv.index('--')+2:
  recovered=Path(sys.argv[sys.argv.index('--')+2]);checkpoint=json.loads(recovered.read_text(encoding='utf8'))
  from building_creator.core.environment import EnvironmentDocument
  from building_creator.core.city import CityDocument
  from building_creator.blender.village_runtime import commit_steps
  from building_creator.blender import runtime
  env=EnvironmentDocument.loads(checkpoint['raw']['bc_environment_document']);city=CityDocument.loads(checkpoint['raw']['bc_city_document'])
  with runtime.MutationGuard():
   steps=commit_steps(scene,None,env,None,city)
   while True:
    try:
     if next(steps)=='WAIT':__import__('time').sleep(.001)
    except StopIteration:break
  assert {k:scene.get(k) for k in checkpoint['raw']}==checkpoint['raw']
  copied=next(o for o in scene.objects if o.get('bc_ground_copy'));scene.bc_environment.ground=copied;scene.bc_environment.village=next(iter(env.data['villages']))
  for obj in scene.objects:obj.select_set(obj==copied,view_layer=scene.view_layers[0])
  scene.view_layers[0].objects.active=copied
  from building_creator.blender.persistence import villages
  import shutil
  library=villages.directory();library.mkdir(parents=True,exist_ok=True)
  for source in (recovered.parent/'private-config/building_creator/villages').glob('*.bcvillage.json'):
   target=library/source.name;assert not target.exists();shutil.copy2(source,target);assert source.read_bytes()==target.read_bytes()
 bpy.context.preferences.edit.use_global_undo=True;bpy.context.preferences.view.show_splash=False
 prop=bpy.context.preferences.view.bl_rna.properties.get('filebrowser_display_type');assert prop and any(x.identifier=='SCREEN' for x in prop.enum_items);bpy.context.preferences.view.filebrowser_display_type='SCREEN'
 for cls in list(building_creator._registered):
  if isinstance(cls,type) and issubclass(cls,bpy.types.Panel) and cls.bl_space_type=='VIEW_3D' and cls.__name__!='BC_PT_environment' and cls.is_registered:bpy.utils.unregister_class(cls)
 area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D');area.spaces.active.show_region_ui=True;rv=area.spaces.active.region_3d;rv.view_location=(0,0,0);rv.view_distance=85;rv.view_rotation=(.92,.38,0,0);rv.view_perspective='ORTHO'
 import addon as private_mcp
 private_mcp.register();private_mcp._blendermcp_unregister_auto_start()
 for sc in bpy.data.scenes:
  sc.blendermcp_auto_start_server=False
  for field in ('polyhaven','hyper3d','sketchfab','polypizza','hunyuan3d'):setattr(sc,'blendermcp_use_'+field,False)
 server=private_mcp.BlenderMCPServer(host='127.0.0.1',port=0);server.start();assert server.running
 (O/'mcp-endpoint.json').write_text(json.dumps({'pid':os.getpid(),'host':'127.0.0.1','port':server.socket.getsockname()[1],'scope':'private test process only','private_root':str(O),'addon_path':private_mcp.__file__},indent=2),encoding='utf8')
 def foreground_pid():
  u=ctypes.windll.user32;u.GetForegroundWindow.restype=wintypes.HWND;pid=wintypes.DWORD();u.GetWindowThreadProcessId(u.GetForegroundWindow(),ctypes.byref(pid));return pid.value
 def observe():
  current=bpy.data.scenes[NAME];env=load_environment(current);city=load_city(current);plan=load_environment_plan(current)
  src=next(o for o in current.objects if o.get('vendor',{}).get('marker')=='original');assert SOURCE==source_evidence(current,src,include_resources=True)
  if env:assert not reconcile(plan,EnvironmentAdapter(current).bindings(env.building_id))
  draft=_drafts.get(current.as_pointer());resources=[]
  if env:
   for gid,g in env.data['grounds'].items():
    if KEY in g.get('extensions',{}):resources.append({'ground_id':gid,'material_refs':g['material_refs'],'bindings':g['extensions'][KEY]['bindings'],'mesh_hash':g['mesh_hash']})
  data={'sequence':sequence,'pid':os.getpid(),'source_sha256':manifest['source_sha256'],'loaded_path':building_creator.__file__,'all_loaded_modules_installed':all(Path(m.__file__).resolve().is_relative_to(installed) for n,m in sys.modules.items() if n.startswith('building_creator') and getattr(m,'__file__',None)),'raw':{k:current.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan')},'version':env.data['version'] if env else None,'preview_ground_ids':list(draft['proposal']['environment'].data['grounds']) if draft else [],'resources':resources,'message':current.bc_environment.message,'village_ids':list(env.data.get('villages',{})) if env else [],'original_readonly_exact':True,'native_UI_inputs_only':True,'foreground_pid':foreground_pid(),'areas':[{'type':a.type,'x':a.x,'y':a.y,'width':a.width,'height':a.height} for a in bpy.context.screen.areas]}
  shot_area=next(a for a in bpy.context.window.screen.areas if any(r.type=='WINDOW' for r in a.regions))
  with bpy.context.temp_override(window=bpy.context.window,area=shot_area,region=next(r for r in shot_area.regions if r.type=='WINDOW')):bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP',iterations=1);bpy.ops.screen.screenshot(filepath=str(O/f'ui-{sequence}.png'))
  (O/f'state-{sequence}.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8');(O/'state.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')
 manifest=json.loads((E/'ground-material-resources-source.json').read_text(encoding='utf8'));assert all(hashlib.sha256((installed/n).read_bytes()).hexdigest()==sha for n,sha in manifest['files'].items())
 sequence=checkpoint['sequence'] if recovered else 0;last=-1;first=True
 bpy.ops.ed.undo_push(message='Private external ground source preparation')
 (O/'fixture.json').write_text(json.dumps({'prepared_not_UI':True,'source_evidence':SOURCE,'reconstituted_exact_raw_UI_checkpoint':str(recovered) if recovered else None,'scope':'Static HDR image shader, two UV maps, custom attribute, normal and nonidentity source transform prepared through API; actual copy/preview/cancel/apply/UndoRedo/group/export performed separately by native UI.'},indent=2),encoding='utf8')
 def tick():
  global sequence,last,first
  try:
   if first:
    first=False;next(r for r in area.regions if r.type=='UI').active_panel_category='Building Creator';area.tag_redraw();return .7
   request=O/'request.json'
   if request.exists():
    q=json.loads(request.read_text(encoding='utf8'));request.unlink();assert foreground_pid()!=os.getpid(),'Private native helper is foreground; no events permitted';sequence=q['sequence']
    if q.get('quit'):os._exit(0)
    events=q.get('events',[])
    if any(e.get('value') not in ('PRESS','RELEASE','NOTHING') or set(e)-{'type','value','unicode','x','y','shift','ctrl','alt','oskey','hyper'} for e in events):
     (O/f'rejected-input-{sequence}.json').write_text(json.dumps(q,indent=2),encoding='utf8');return .2
    for event in events:bpy.context.window.event_simulate(**event)
    return .5
   if generation_running() or bpy.data.scenes[NAME].bc_environment.busy or thumbnail_jobs.busy():return .1
   if sequence!=last:observe();last=sequence
   return .2
  except BaseException:(O/'error.txt').write_text(traceback.format_exc(),encoding='utf8');sys.stdout.flush();sys.stderr.flush();os._exit(1)
 bpy.app.timers.register(tick,first_interval=1,persistent=True)
except BaseException:
 O=Path(sys.argv[sys.argv.index('--')+1]);(O/'startup-error.txt').write_text(traceback.format_exc(),encoding='utf8');sys.stdout.flush();sys.stderr.flush();os._exit(1)
