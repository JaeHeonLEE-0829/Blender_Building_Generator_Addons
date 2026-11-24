"""Unfocused private installed-runtime MCP endpoint; no native or OS inputs."""
try:
 from pathlib import Path
 import bpy,sys,os,json,hashlib,tempfile,traceback
 O=Path(sys.argv[sys.argv.index('--')+1]).resolve()
 assert Path(tempfile.gettempdir()).resolve()==O/'private-temp'
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path.insert(0,str(installed.parent))
 import building_creator
 assert Path(building_creator.__file__).resolve().is_relative_to(installed) and building_creator.bl_info['version']==(0,8,40)
 building_creator.register()
 import addon as private_mcp
 private_mcp.register();private_mcp._blendermcp_unregister_auto_start()
 for sc in bpy.data.scenes:sc.blendermcp_auto_start_server=False
 server=private_mcp.BlenderMCPServer(host='127.0.0.1',port=0);server.start();assert server.running
 (O/'mcp-endpoint.json').write_text(json.dumps({'pid':os.getpid(),'host':'127.0.0.1','port':server.socket.getsockname()[1],'addon_path':private_mcp.__file__,'addon_sha256':hashlib.sha256(Path(private_mcp.__file__).read_bytes()).hexdigest(),'scope':'private test process only','private_root':str(O)},indent=2),encoding='utf8')
except BaseException:
 from pathlib import Path
 import sys,os,traceback
 O=Path(sys.argv[sys.argv.index('--')+1]);(O/'startup-error.txt').write_text(traceback.format_exc(),encoding='utf8');os._exit(1)
