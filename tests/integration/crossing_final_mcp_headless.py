"""Keep only this background Blender's installed MCP queue alive."""
from pathlib import Path
import os,sys,json,hashlib,traceback,time,tempfile
R=Path(r'D:\blender_background_generator_addon');O=Path(sys.argv[sys.argv.index('--')+1]).resolve()
try:
 import bpy
 assert bpy.app.background and Path(tempfile.gettempdir()).resolve()==(O/'private-temp').resolve()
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
 if bpy.app.timers.is_registered(server._drain_command_queue):bpy.app.timers.unregister(server._drain_command_queue)
 (O/'mcp-endpoint.json').write_text(json.dumps({'pid':os.getpid(),'host':'127.0.0.1','port':server.socket.getsockname()[1],'addon_path':private_mcp.__file__,'addon_sha256':hashlib.sha256(Path(private_mcp.__file__).read_bytes()).hexdigest(),'scope':'private test process only','private_root':str(O),'background':True},indent=2),encoding='utf8')
 (O/'loaded.json').write_text(json.dumps({'background':True,'no_desktop_window':True,'pid':os.getpid(),'loaded_path':building_creator.__file__,'source_sha256':source['source_sha256'],'source_installed_bytes_equal':True,'saved_UI_source':saved['source_sha256'],'raw_exact_from_native_UI_saved_sample':True,'raw_hashes':raw,'sample':str(sample)},indent=2),encoding='utf8')
 while server.running:
  server._drain_command_queue();time.sleep(.02)
except BaseException:
 (O/'error.txt').write_text(traceback.format_exc(),encoding='utf8');traceback.print_exc();sys.stdout.flush();sys.stderr.flush();os._exit(1)
os._exit(0)
