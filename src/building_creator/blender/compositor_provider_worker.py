"""First direct child: prepare the actual provider, then exit without rendering.

The second factory child loads this immutable native state with no provider
callbacks. No user process handler or provider-internal preview flag is changed.
"""
from pathlib import Path
import hashlib,json,os,sys,time,traceback
sys.path.insert(0,str(Path(__file__).resolve().parents[2]));sys.dont_write_bytecode=True


def main():
    import bpy
    from building_creator.blender import compositor_provider as provider
    from building_creator.blender.compositor_tail import sources
    from building_creator.blender.compositor_worker import _memory
    jobfile=Path(sys.argv[sys.argv.index('--')+1]).resolve();expected=sys.argv[sys.argv.index('--')+2];raw=jobfile.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=expected:raise ValueError('제공자 준비 지시가 변경됐습니다.')
    job=json.loads(raw);descriptor=job.get('provider');provider.verify_code(descriptor)
    snapshot=Path(job['snapshot'])
    if hashlib.sha256(snapshot.read_bytes()).hexdigest()!=job['snapshot_sha256']:raise ValueError('제공자 준비 원본 스냅샷이 변경됐습니다.')
    memory=_memory();wall=time.perf_counter();cpu=time.process_time();bpy.ops.preferences.addon_enable(module=provider.MODULE);module=sys.modules[provider.MODULE]
    if Path(module.__file__).resolve().parent!=Path(descriptor['root']).resolve() or list(module.bl_info['version'])!=descriptor['version']:raise ValueError('제공자 준비 모듈의 실제 설치 출처가 다릅니다.')
    with bpy.data.libraries.load(str(snapshot),link=False) as (source,target):
        if job['scene'] not in source.scenes:raise ValueError('제공자 원본 장면이 없습니다.')
        target.scenes=[job['scene']]
    scene=target.scenes[0];bpy.context.window.scene=scene
    from building_creator.blender.compositor_capture_frames import prepare
    prepare(scene,job)
    for image in bpy.data.images:
        if image.source!='FILE' or image.packed_file:continue
        path=Path(bpy.path.abspath(image.filepath,library=image.library)).resolve();sha=job['external_images'].get(str(path))
        if sha is None or hashlib.sha256(path.read_bytes()).hexdigest()!=sha:raise ValueError('제공자 원본 이미지의 실제 바이트가 변경됐습니다.')
        image.pack()
        if not image.packed_file or hashlib.sha256(bytes(image.packed_file.data)).hexdigest()!=sha:raise ValueError('제공자 이미지의 고정 복사가 다릅니다.')
    from bl_ext.user_default.my_anime_vfx.core import compositors
    coverage=[]
    if job['original_tail_active']:
        from building_creator.blender.compositor_sources import dependencies,material_references
        from building_creator.blender.compositor_provider_coverage import opaque_volume_sources
        vfx=provider.collection_at(scene,job['vfx_collection_path'])
        background=dependencies(o for o in scene.objects if o not in set(vfx.all_objects))
        with opaque_volume_sources(material_references(background)) as coverage:
            compositors._glare_render_pre(scene)
    if any(obj.get('_avfx_volume_failed') for obj in scene.objects):raise ValueError('제공자의 실제 볼륨 준비가 실패했습니다. 볼륨을 생략하지 않습니다.')
    selected=sources(scene) if job['original_tail_active'] else [];tail_sources=[{'node_path':s['node_path'],'scene':s['scene'].name_full,'layer':s['layer'].name,'channels':s['channels']} for s in selected]
    # Native copies retain final-render settings when the provider restores its
    # original viewport state. New scenes must synchronize native view layers
    # before partial library writing (earlier uninitialized scene copy crashed).
    memo={};stack=set()
    def copy(tree):
        if tree.as_pointer() in stack:raise ValueError('순환 제공자 합성은 고정하지 않습니다.')
        if tree.as_pointer() in memo:return memo[tree.as_pointer()]
        stack.add(tree.as_pointer());value=tree.copy();value.use_fake_user=False;memo[tree.as_pointer()]=value
        for node in value.nodes:
            if getattr(node,'node_tree',None):node.node_tree=copy(node.node_tree)
        stack.remove(tree.as_pointer());return value
    if job['original_tail_active']:
        prepared=copy(scene.compositing_node_group);compositors._glare_render_post(scene);scene.compositing_node_group=prepared
    for current in bpy.data.scenes:
        for layer in current.view_layers:layer.update()
    path=jobfile.parent/'prepared-source.blend'
    if path.exists():raise ValueError('기존 제공자 준비 스냅샷을 덮어쓰지 않습니다.')
    bpy.data.libraries.write(str(path),{scene},path_remap='ABSOLUTE',fake_user=False,compress=True);provider.verify_code(descriptor)
    collection=provider.collection_at(scene,job['vfx_collection_path']);receipt={'version':1,'input_job_sha256':expected,'snapshot':path.name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'bytes':path.stat().st_size,'scene':scene.name_full,'vfx_collection':collection.name_full,'tail_sources':tail_sources,'provider':descriptor,'timing':{'phase':'PROVIDER_PREPARATION','wall_seconds':time.perf_counter()-wall,'cpu_seconds':time.process_time()-cpu,'memory_before':memory,'memory_after':_memory()},'user_handlers_or_scene_changed':False}
    if 'frame_override' in job:receipt.update(evaluated_frame=scene.frame_current,evaluated_output_color=job['output_color'])
    # Initialize only after the immutable source has been written. Global
    # provider callbacks execute solely in this private disposable process.
    from building_creator.blender import compositor_prepared
    root,reference=provider.prepare_defaults(module,job['tree_id'])
    receipt['output_defaults']=compositor_prepared.export(root,reference,jobfile.parent/'provider-defaults.blend',_verify=provider.profile_verify)
    receipt['opaque_background_coverage']={'version':1,'proofs':coverage,'provider_function_restored':True,'source_color_materials_replaced':False}
    receipt['timing'].update(wall_seconds=time.perf_counter()-wall,cpu_seconds=time.process_time()-cpu,memory_after=_memory());provider.verify_code(descriptor)
    (jobfile.parent/'provider-prepared.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf8')


if __name__=='__main__':
    try:main();code=0
    except BaseException:
        try:(Path(sys.argv[sys.argv.index('--')+1]).parent/'capture-error.txt').write_text(traceback.format_exc(),encoding='utf8')
        except BaseException:pass
        code=1
    sys.stdout.flush();sys.stderr.flush();os._exit(code)
