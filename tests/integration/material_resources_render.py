"""Serial native emission renders prove FILE/GENERATED image interpretation."""
from pathlib import Path
from array import array
import sys,os,json,hashlib,traceback,tempfile

R=Path(__file__).resolve().parents[2];O=Path(sys.argv[sys.argv.index('--')+1]);status=1
try:
    import bpy
    from mathutils import Vector
    assert Path(tempfile.gettempdir()).resolve()==(O/'private-temp').resolve()
    installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator'
    sys.path.insert(0,str(installed.parent))
    import building_creator
    assert Path(building_creator.__file__).resolve().is_relative_to(installed)
    from building_creator.blender import material_resources as native
    scene=bpy.data.scenes.new('Owned static material render comparison');bpy.context.window.scene=scene
    assert 'EEVEE' in scene.render.engine
    scene.render.resolution_x=scene.render.resolution_y=96;scene.render.resolution_percentage=100
    formats={v.identifier for v in scene.render.image_settings.bl_rna.properties['file_format'].enum_items}
    assert 'OPEN_EXR' in formats;scene.render.image_settings.file_format='OPEN_EXR';scene.render.image_settings.color_depth='32'
    mesh=bpy.data.meshes.new('Owned comparison quad');mesh.from_pydata([(0,0,0),(1,0,0),(1,1,0),(0,1,0)],[],[(0,1,2,3)])
    uv=mesh.uv_layers.new(name='UserUV')
    for loop,point in zip(uv.data,[(0,0),(1,0),(1,1),(0,1)]):loop.uv=point
    obj=bpy.data.objects.new('Owned comparison quad',mesh);scene.collection.objects.link(obj)
    camera_data=bpy.data.cameras.new('Owned comparison camera');camera=bpy.data.objects.new('Owned comparison camera',camera_data);scene.collection.objects.link(camera)
    camera.location=(.5,.5,3);camera.rotation_euler=(0,0,0);camera_data.type='ORTHO';camera_data.ortho_scale=1.0;scene.camera=camera
    results=[]
    for kind in ('GENERATED_FLOAT','FILE_BYTE'):
        image=bpy.data.images.new('Owned original '+kind,width=4,height=4,alpha=True,float_buffer=kind=='GENERATED_FLOAT')
        image.colorspace_settings.name='Non-Color' if kind=='GENERATED_FLOAT' else 'sRGB'
        pixels=[]
        for y in range(4):
            for x in range(4):pixels.extend([x*.18+.05,y*.17+.04,2.25 if kind=='GENERATED_FLOAT' else .81,.7])
        image.pixels[:]=pixels;source_file=None;source_sha=None
        if kind=='FILE_BYTE':
            source_file=O/'owned-original.png';image.filepath_raw=str(source_file);image.file_format='PNG';image.save();bpy.data.images.remove(image)
            image=bpy.data.images.load(str(source_file),check_existing=False);source_sha=hashlib.sha256(source_file.read_bytes()).hexdigest()
        material=bpy.data.materials.new('Owned original '+kind);material.use_nodes=True;tree=material.node_tree;tree.nodes.clear()
        output=tree.nodes.new('ShaderNodeOutputMaterial');emission=tree.nodes.new('ShaderNodeEmission');texture=tree.nodes.new('ShaderNodeTexImage');texture.image=image
        coords=tree.nodes.new('ShaderNodeUVMap');coords.uv_map='UserUV'
        tree.links.new(coords.outputs['UV'],texture.inputs['Vector']);tree.links.new(texture.outputs['Color'],emission.inputs['Color']);tree.links.new(emission.outputs[0],output.inputs['Surface'])
        record=native.capture(material);copied=native.realize(record);samples=[]
        for label,value in (('original',material),('copied',copied)):
            mesh.materials.clear();mesh.materials.append(value);scene.view_layers[0].update();path=O/(kind+'-'+label+'.exr');scene.render.filepath=str(path)
            assert bpy.ops.render.render(write_still=True,scene=scene.name)=={'FINISHED'}
            rendered=bpy.data.images.load(str(path),check_existing=False)
            try:
                values=array('f',[0])*len(rendered.pixels);rendered.pixels.foreach_get(values);samples.append(values)
            finally:bpy.data.images.remove(rendered)
        maximum=max(abs(a-b) for a,b in zip(*samples));assert maximum<=1e-6,(kind,maximum)
        assert native.capture(material)==record
        if source_file:assert hashlib.sha256(source_file.read_bytes()).hexdigest()==source_sha
        results.append({'kind':kind,'maximum_pixel_difference':maximum,'original_pixel_sha256':hashlib.sha256(samples[0].tobytes()).hexdigest(),'copied_pixel_sha256':hashlib.sha256(samples[1].tobytes()).hexdigest(),'source_graph_and_original_file_unchanged':True})
    manifest=json.loads((R/'.local/environment-v1/full-goal-20261025/material-graph-source.json').read_text(encoding='utf8'))
    origins={n:m.__file__ for n,m in sys.modules.items() if n.startswith('building_creator') and getattr(m,'__file__',None)}
    assert all(Path(p).resolve().is_relative_to(installed) for p in origins.values())
    (O/'result.json').write_text(json.dumps({'passed':True,'source_sha256':manifest['source_sha256'],'results':results,'serial_four_actual_Eevee_renders':True,'actual_installed_path':building_creator.__file__,'all_loaded_modules_installed':True,'scope':'Static resource codec only, no Asset/ground/UI pipeline integration or formal performance/art gate'},indent=2),encoding='utf8');status=0
except BaseException:
    (O/'driver-error.txt').write_text(traceback.format_exc(),encoding='utf8');traceback.print_exc()
finally:
    sys.stdout.flush();sys.stderr.flush();os._exit(status)
