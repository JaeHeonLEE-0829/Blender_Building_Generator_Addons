"""Keep only this private GUI Blender's installed MCP queue alive."""
from pathlib import Path
import os,sys,json,hashlib,traceback,time,tempfile
R=Path(r'D:\blender_background_generator_addon');O=Path(sys.argv[sys.argv.index('--')+1]).resolve()
try:
 import bpy
 assert not bpy.app.background, 'The installed MCP server intentionally requires a GUI; do not bypass its background guard'
 assert Path(tempfile.gettempdir()).resolve()==(O/'private-temp').resolve()
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path.insert(0,str(installed.parent))
 import building_creator
 assert Path(building_creator.__file__).resolve()==(installed/'__init__.py').resolve()
 if not building_creator._registered:building_creator.register()
 source=json.loads((O.parent/'crossings-source.json').read_text(encoding='utf8'));saved=json.loads((O.parent/'crossings-mcp/saved.json').read_text(encoding='utf8'));sample=Path(saved['file']);assert hashlib.sha256(sample.read_bytes()).hexdigest()==saved['saved_file_sha256']
 assert all(hashlib.sha256((installed/p).read_bytes()).hexdigest()==v for p,v in source['files'].items())
 with bpy.data.libraries.load(str(sample),link=False) as (src,dst):dst.scenes=src.scenes;dst.texts=src.texts
 for text in dst.texts:
  if text:text.use_fake_user=True
 scene=next(s for s in dst.scenes if s.get('bc_environment_document'));bpy.context.window.scene=scene;scene.view_layers[0].update()
 raw={k:hashlib.sha256(scene[k].encode()).hexdigest() for k in saved['raw_hashes']};assert raw==saved['raw_hashes']
 import addon as private_mcp
 private_mcp.register();private_mcp._blendermcp_unregister_auto_start()
 for sc in bpy.data.scenes:
  sc.blendermcp_auto_start_server=False
  for name in ('polyhaven','hyper3d','sketchfab','polypizza','hunyuan3d'):setattr(sc,'blendermcp_use_'+name,False)
 server=private_mcp.BlenderMCPServer(host='127.0.0.1',port=0);server.start();assert server.running
 prop=bpy.context.preferences.view.bl_rna.properties.get('render_display_type')
 if prop:
  none=next((v.identifier for v in prop.enum_items if v.identifier=='NONE'),None)
  if none:bpy.context.preferences.view.render_display_type=none
 (O/'mcp-endpoint.json').write_text(json.dumps({'pid':os.getpid(),'host':'127.0.0.1','port':server.socket.getsockname()[1],'addon_path':private_mcp.__file__,'addon_sha256':hashlib.sha256(Path(private_mcp.__file__).read_bytes()).hexdigest(),'scope':'private test process only','private_root':str(O),'background':False},indent=2),encoding='utf8')
 (O/'loaded.json').write_text(json.dumps({'background':False,'hidden_GUI_startup_requested':True,'no_OS_input_or_activation':True,'pid':os.getpid(),'loaded_path':building_creator.__file__,'source_sha256':source['source_sha256'],'source_installed_bytes_equal':True,'saved_UI_source':saved['source_sha256'],'raw_exact_from_native_UI_saved_sample':True,'raw_hashes':raw,'sample':str(sample)},indent=2),encoding='utf8')

except BaseException:
 (O/'error.txt').write_text(traceback.format_exc(),encoding='utf8');traceback.print_exc();sys.stdout.flush();sys.stderr.flush();os._exit(1)
