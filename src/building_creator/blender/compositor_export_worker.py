"""Render saved frame assets through existing transactions in a private process."""
from pathlib import Path
import hashlib,json,os,sys,traceback,time
sys.path.insert(0,str(Path(__file__).resolve().parents[2]));sys.dont_write_bytecode=True


def main():
    import bpy
    from building_creator.blender import compositor_runtime as flow,compositor_output
    from building_creator.application.services.compositor_files import receipt
    import building_creator
    building_creator.register()
    path=Path(sys.argv[sys.argv.index('--')+1]).resolve();root=path.parent;raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=sys.argv[sys.argv.index('--')+2]:raise ValueError('시퀀스 출력 지시가 변경됐습니다.')
    job=json.loads(raw);snapshot=root/job['snapshot']
    if snapshot.parent!=root or snapshot.name!='source.blend' or snapshot.is_symlink() or hashlib.sha256(snapshot.read_bytes()).hexdigest()!=job['snapshot_sha256']:raise ValueError('출력 스냅샷 바이트가 변경됐습니다.')
    provider=job.get('provider')
    if provider:
        from building_creator.blender import compositor_provider
        compositor_provider.verify_code(provider)
        handlers={key:list(getattr(bpy.app.handlers,key)) for key in ('render_pre','render_post','render_init','render_complete','render_cancel','depsgraph_update_pre','depsgraph_update_post','frame_change_pre','frame_change_post')}
        bpy.ops.preferences.addon_enable(module=compositor_provider.MODULE)
        # Frozen assets already contain the actual provider render. Newly
        # registered callbacks must not re-run that provider on a 2D result.
        # Only this disposable child changes; the installed files stay exact.
        for key,before in handlers.items():
            values=getattr(bpy.app.handlers,key)
            for callback in list(values):
                if callback not in before:values.remove(callback)
    with bpy.data.libraries.load(str(snapshot),link=False) as (source,target):
        if job['scene'] not in source.scenes:raise ValueError('선택한 원본 장면이 없습니다.')
        target.scenes=[job['scene']]
    scene=target.scenes[0];bpy.context.window.scene=scene
    if scene.get('bc_scene_look_document')!=job['document']:raise ValueError('출력 스냅샷의 권위 문서가 다릅니다.')
    anchor=(scene.frame_current,scene.frame_subframe);rows=[];wall=time.perf_counter();cpu=time.process_time()
    for frame in job['frames']:
        flow.preview_frame(scene,frame);result=compositor_output.target(scene);flow.verify_render(scene)
        before_render=flow._drafts[scene.as_pointer()]['adapter'].compositor.signature()
        filename='frame_'+format(frame,'07d')+'.png';output=root/filename
        if output.exists():raise ValueError('기존 프레임 출력을 덮어쓰지 않습니다.')
        fmt=result.render.image_settings;keys=('media_type','file_format','color_mode','color_depth','compression');previous={k:getattr(fmt,k) for k in keys};previous_path=result.render.filepath
        try:
            fmt.media_type='IMAGE';fmt.file_format='PNG';fmt.color_mode='RGBA';fmt.color_depth='16';fmt.compression=15
            # Native rendering takes its initial time from the active window
            # scene even with an explicit scene= selector. This private child
            # selects the derived frame, never the original source timeline.
            result.render.filepath=str(output);bpy.context.window.scene=result
            code=bpy.ops.render.render(scene=result.name,write_still=True)
            if code!={'FINISHED'}:raise ValueError('프레임 렌더가 완료되지 않았습니다: '+str(frame))
        finally:
            bpy.context.window.scene=scene
            for key,value in previous.items():setattr(fmt,key,value)
            result.render.filepath=previous_path
        # Background compositor Render Result.has_data is not a file receipt.
        # Decode the actual saved native PNG and inspect its full dimensions.
        image=bpy.data.images.load(str(output),check_existing=False)
        try:
            import math
            if tuple(image.size)!=(result.render.resolution_x,result.render.resolution_y) or not image.has_data or not all(math.isfinite(v) for v in image.pixels):raise ValueError('실제 PNG의 크기·픽셀 데이터가 잘못됐습니다: '+str(frame))
        finally:bpy.data.images.remove(image)
        after_render=flow._drafts[scene.as_pointer()]['adapter'].compositor.signature()
        if before_render!=after_render:
            (root/('render-observation-'+str(frame)+'.json')).write_text(json.dumps({'before':before_render,'after':after_render},ensure_ascii=False,default=str),encoding='utf8')
        flow.verify_render(scene)
        from building_creator.core.values import digest
        color_version=result.compositing_node_group[compositor_output.COLOR]['version']
        record=receipt(output);rows.append({'frame':frame,'file':filename,'receipt':record,'output_color_sha256':digest(compositor_output.color_settings(result,version=color_version))});flow.cancel(scene)
        if scene.get('bc_scene_look_document')!=job['document'] or (scene.frame_current,scene.frame_subframe)!=anchor:raise ValueError('출력 중 원본 문서·시간이 변경됐습니다.')
        temp=root/'progress-next.json';temp.write_text(json.dumps({'completed':len(rows)}),encoding='utf8');os.replace(temp,root/'progress.json')
    flow.verify_render(scene)
    value={'version':1,'document_sha256':hashlib.sha256(job['document'].encode()).hexdigest(),'frame_rate':job['frame_rate'],'frames':rows,'format':'PNG_RGBA_16','frame_step':json.loads(job['document'])['compositing']['sequence']['step'],'source_anchor':list(anchor),'source_unchanged':True,'wall_seconds':time.perf_counter()-wall,'cpu_seconds':time.process_time()-cpu}
    (root/'result.json').write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf8')


if __name__=='__main__':
    try:main();code=0
    except BaseException:
        try:(Path(sys.argv[sys.argv.index('--')+1]).parent/'error.txt').write_text(traceback.format_exc(),encoding='utf8')
        except BaseException:pass
        traceback.print_exc();code=1
    sys.stdout.flush();sys.stderr.flush();os._exit(code)
