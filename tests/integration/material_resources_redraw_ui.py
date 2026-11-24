"""A focused private native UI redraw after large static resource transport."""
from pathlib import Path
import bpy,os,sys,json,tempfile,traceback,hashlib
try:
 O=Path(sys.argv[sys.argv.index('--')+1]);R=Path(__file__).resolve().parents[2];E=R/'.local/environment-v1/full-goal-20261025'
 assert Path(tempfile.gettempdir()).resolve()==(O/'private-temp').resolve()
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path.insert(0,str(installed.parent))
 import building_creator
 assert Path(building_creator.__file__).resolve().is_relative_to(installed) and building_creator.bl_info['version']==(0,8,45)
 building_creator.register()
 saved=json.loads((E/'material-resources-normal-fixed-ui-mcp/saved.json').read_text(encoding='utf8'));sample=Path(saved['path']);assert hashlib.sha256(sample.read_bytes()).hexdigest()==saved['sha256']
 with bpy.data.libraries.load(str(sample),link=False) as (src,dst):dst.scenes=src.scenes;dst.texts=src.texts
 for text in dst.texts:
  if text:text.use_fake_user=True
 from building_creator.blender.adapters.environment import load_environment
 from building_creator.blender.adapters.city import root_for
 sc=next(s for s in dst.scenes if load_environment(s));sc.name='BC Static material redraw verification';bpy.context.window.scene=sc
 root=root_for(sc,saved['selected_placement'])
 for obj in sc.objects:obj.select_set(False)
 root.select_set(True);sc.view_layers[0].objects.active=root
 area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D');area.spaces.active.show_region_ui=True
 bpy.context.preferences.view.show_splash=False
 import addon as private_mcp
 private_mcp.register();private_mcp._blendermcp_unregister_auto_start()
 for scene in bpy.data.scenes:
  scene.blendermcp_auto_start_server=False
  for field in ('polyhaven','hyper3d','sketchfab','polypizza','hunyuan3d'):setattr(scene,'blendermcp_use_'+field,False)
 server=private_mcp.BlenderMCPServer(host='127.0.0.1',port=0);server.start();assert server.running
 (O/'mcp-endpoint.json').write_text(json.dumps({'pid':os.getpid(),'host':'127.0.0.1','port':server.socket.getsockname()[1],'scope':'private test process only','private_root':str(O),'addon_path':private_mcp.__file__},indent=2),encoding='utf8')
 def ready():
  try:
   next(r for r in area.regions if r.type=='UI').active_panel_category='Building Creator';area.tag_redraw()
   manifest=json.loads((E/'material-graph-source.json').read_text(encoding='utf8'));(O/'ready.json').write_text(json.dumps({'pid':os.getpid(),'source_sha256':manifest['source_sha256'],'sample':str(sample),'saved_sha256':saved['sha256'],'actual_UI_input_sent':False,'scope':'Focused native draw of the previous accepted static shader sample; no registration/assignment/render replay'},indent=2),encoding='utf8')
  except BaseException:(O/'error.txt').write_text(traceback.format_exc(),encoding='utf8')
  return None
 bpy.app.timers.register(ready,first_interval=1.)
except BaseException:
 O=Path(sys.argv[sys.argv.index('--')+1]);(O/'startup-error.txt').write_text(traceback.format_exc(),encoding='utf8');os._exit(1)
