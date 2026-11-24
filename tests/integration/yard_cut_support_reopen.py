"""Focused final-source compatibility/render session; no repeated authoring UI."""
from pathlib import Path
import bpy,sys,os,json,tempfile,hashlib,traceback
try:
    U=Path(sys.argv[sys.argv.index('--')+1]).resolve();E=U.parent;R=Path(__file__).resolve().parents[2]
    assert Path(tempfile.gettempdir()).resolve()==(U/'private-temp').resolve()
    installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator'
    sys.path[:]=[v for v in sys.path if Path(v or '.').resolve()!=(R/'src').resolve()];sys.path.insert(0,str(installed.parent))
    import building_creator
    assert building_creator.bl_info['version']==(0,8,58) and Path(building_creator.__file__).resolve().is_relative_to(installed)
    building_creator.register();manifest=json.loads((E/'yard-cut-source.json').read_text(encoding='utf8'))
    assert all(hashlib.sha256((installed/n).read_bytes()).hexdigest()==s for n,s in manifest['files'].items())
    saved=json.loads((U/'saved.json').read_text(encoding='utf8'));path=Path(saved['path'])
    assert hashlib.sha256(path.read_bytes()).hexdigest()==saved['sha256']
    assert bpy.ops.wm.open_mainfile(filepath=str(path))=={'FINISHED'}
    sc=bpy.data.scenes[saved['scene']];next(iter(bpy.context.window_manager.windows)).scene=sc
    assert saved['raw']=={k:sc.get(k) for k in saved['raw']}
    from building_creator.blender.adapters.environment import facts
    from building_creator.core.values import digest
    assert saved['native']=={o.get('bc_environment_component'):digest(facts(o)) for o in sc.objects if o.get('bc_environment_component')}
    import addon as private_mcp
    private_mcp.register();private_mcp._blendermcp_unregister_auto_start()
    for scene in bpy.data.scenes:
        scene.blendermcp_auto_start_server=False
        for key in ('polyhaven','hyper3d','sketchfab','polypizza','hunyuan3d'):setattr(scene,'blendermcp_use_'+key,False)
    server=private_mcp.BlenderMCPServer(host='127.0.0.1',port=0);server.start();assert server.running
    (U/'mcp-endpoint.json').write_text(json.dumps({'pid':os.getpid(),'host':'127.0.0.1','port':server.socket.getsockname()[1],'scope':'private test process only','private_root':str(U),'addon_path':private_mcp.__file__},indent=2),encoding='utf8')
    (U/'ready.json').write_text(json.dumps({'pid':os.getpid(),'source_sha256':manifest['source_sha256'],'sample_writer_source_sha256':saved['source_sha256'],'sample_sha256':saved['sha256'],'raw_and_native_exact_on_load':True,'no_authoring_UI_repeated':True},indent=2),encoding='utf8')
except BaseException:
    U=Path(sys.argv[sys.argv.index('--')+1]);(U/'startup-error.txt').write_text(traceback.format_exc(),encoding='utf8');sys.stdout.flush();sys.stderr.flush();os._exit(1)
