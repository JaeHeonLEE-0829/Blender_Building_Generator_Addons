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
    records={};copies={}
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
        material['bc_test_material_resource']=kind
        record=native.capture(material);copied=native.realize(record);copied.use_fake_user=True;records[kind]=record;copies[kind]=copied
    expected_file=O/'material-records.json';expected_file.write_text(json.dumps(records),encoding='utf8')
    saved=O/'PackedMaterials.blend';assert not saved.exists();assert bpy.ops.wm.save_as_mainfile(filepath=str(saved),relative_remap=False)=={'FINISHED'}
    saved_sha=hashlib.sha256(saved.read_bytes()).hexdigest();source=O/'owned-original.png';source_sha=hashlib.sha256(source.read_bytes()).hexdigest();unavailable=O/'owned-original-unavailable.png';assert not unavailable.exists();source.rename(unavailable)
    assert bpy.ops.wm.open_mainfile(filepath=str(saved))=={'FINISHED'}
    records=json.loads(expected_file.read_text(encoding='utf8'));scene=bpy.data.scenes['Owned static material render comparison'];obj=next(o for o in scene.objects if o.type=='MESH');results=[]
    baseline=R/'.local/environment-v1/full-goal-20261025/material-graph-render-image-interpretation'
    for kind,record in records.items():
        matches=[m for m in bpy.data.materials if m.use_fake_user and m.get('bc_test_material_resource')==kind];assert len(matches)==1,(kind,len(matches));material=matches[0];assert native.capture(material)==record
        obj.data.materials.clear();obj.data.materials.append(material);scene.view_layers[0].update();path=O/(kind+'-reopened.exr');scene.render.filepath=str(path);assert bpy.ops.render.render(write_still=True,scene=scene.name)=={'FINISHED'}
        samples=[]
        for image_path in (baseline/(kind+'-original.exr'),path):
            rendered=bpy.data.images.load(str(image_path),check_existing=False)
            try:
                values=array('f',[0])*len(rendered.pixels);rendered.pixels.foreach_get(values);samples.append(values)
            finally:bpy.data.images.remove(rendered)
        maximum=max(abs(a-b) for a,b in zip(*samples));assert maximum<=1e-6,(kind,maximum)
        results.append({'kind':kind,'maximum_pixel_difference_from_prior_actual_original_render':maximum,'reopened_pixel_sha256':hashlib.sha256(samples[1].tobytes()).hexdigest(),'packed_images':all(n.image.packed_file for n in material.node_tree.nodes if n.type=='TEX_IMAGE'),'typed_resource_exact_after_native_reopen':True})
    assert not source.exists() and hashlib.sha256(unavailable.read_bytes()).hexdigest()==source_sha
    assert hashlib.sha256(saved.read_bytes()).hexdigest()==saved_sha
    manifest=json.loads((R/'.local/environment-v1/full-goal-20261025/material-graph-source.json').read_text(encoding='utf8'))
    (O/'result.json').write_text(json.dumps({'passed':True,'source_sha256':manifest['source_sha256'],'results':results,'source_original_render_baseline':str(baseline),'saved_blend':str(saved),'saved_sha256':saved_sha,'original_fixture_PNG_renamed_unavailable_and_bytes_preserved':True,'two_actual_serial_Eevee_renders':True,'scope':'API-prepared static resource codec save/reopen only; not Asset/ground/UI integration or formal gate'},indent=2),encoding='utf8');status=0
except BaseException:
    (O/'driver-error.txt').write_text(traceback.format_exc(),encoding='utf8');traceback.print_exc()
finally:
    sys.stdout.flush();sys.stderr.flush();os._exit(status)
