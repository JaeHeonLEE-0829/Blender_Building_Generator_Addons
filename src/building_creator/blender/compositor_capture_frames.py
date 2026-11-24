"""Explicit frame evaluation only inside an immutable private capture copy."""


def requested_frame(scene,frame):
    prop=scene.bl_rna.properties['frame_current']
    if type(frame) is not int or not prop.hard_min<=frame<=prop.hard_max:
        raise ValueError('실제 Blender 프레임 범위 안의 정수를 명시하세요.')
    return frame


def prepare(scene,job):
    if 'frame_override' not in job:return
    import bpy
    if not bpy.app.background:raise ValueError('시퀀스 평가는 별도 캡처 프로세스에서만 실행합니다.')
    from building_creator.blender.compositor_output import color_settings
    from building_creator.blender.compositor_tail import sources
    frame=requested_frame(scene,job['frame_override'])
    # The whole explicitly referenced timeline shares the requested integer
    # frame. Nothing is sought by proximity or silently reused at another time.
    auxiliary=sources(scene,pending_provider=True) if job.get('original_tail_active',True) else []
    for current in {scene,*(item['scene'] for item in auxiliary)}:
        current.frame_set(frame,subframe=0.)
        for layer in current.view_layers:layer.update()
    evaluated=color_settings(scene)
    if job.get('evaluated_output_color') is not None and evaluated!=job['evaluated_output_color']:
        raise ValueError('준비/렌더 프로세스의 실제 프레임 출력 색이 다릅니다. 첫 프레임 색으로 대체하지 않습니다.')
    # Only this disposable copy seeks the frame. Its immutable prepared tail
    # owns these evaluated colors under the existing per-frame content hash.
    job['output_color']=evaluated
