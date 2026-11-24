from building_creator.blender.property_groups.compositing import settings as ui_settings
import bpy
from bpy.props import BoolProperty,EnumProperty
from building_creator.blender import compositor_runtime as flow


class BC_OT_compositor_capture(bpy.types.Operator):
    bl_idname='building_creator.compositor_capture'
    bl_label='현재 프레임 분리 캡처'
    bl_options={'REGISTER'}
    def execute(self,context):
        self._timer=None;self._scene=None;self._preview=False
        try:
            from building_creator.operators.jobs import generation_running
            if generation_running(exclude_compositor=True):raise ValueError('다른 편집·미리보기를 먼저 마무리하세요.')
            if bpy.app.is_job_running('RENDER'):raise ValueError('진행 중인 렌더를 먼저 마무리하세요.')
            if bpy.app.background:raise ValueError('대화형 Blender에서 현재 프레임 캡처를 실행하세요.')
            self._scene=context.scene;self._key=self._scene.as_pointer();flow.start(self._scene);self._timer=context.window_manager.event_timer_add(.1,window=context.window);context.window_manager.modal_handler_add(self);return {'RUNNING_MODAL'}
        except Exception as exc:
            if self._scene:flow.cancel(self._scene)
            ui_settings(context.scene).message=str(exc);self.report({'WARNING'},str(exc));return {'CANCELLED'}
    def _finish(self,context):
        if self._timer:context.window_manager.event_timer_remove(self._timer);self._timer=None
    def modal(self,context,event):
        d=flow._captures.get(self._key)
        if d is None:self._finish(context);return {'CANCELLED'}
        if bpy.app.is_job_running('RENDER'):return {'PASS_THROUGH'}
        if event.type=='ESC' and event.value=='PRESS' and context.region and context.region.type=='WINDOW':
            from building_creator.ui import preset_browser
            if not preset_browser.is_open(context):self.cancel(context);return {'CANCELLED'}
        if self._preview:
            if self._key not in flow._drafts:self._finish(context);return {'FINISHED'}
            return {'PASS_THROUGH'}
        if event.type!='TIMER':return {'PASS_THROUGH'}
        try:
            if d['job'].poll() is None:
                from building_creator.blender.compositor_batch import Batch
                if isinstance(d['job'],Batch):ui_settings(self._scene).message='범위 캡처 '+str(len(d['job'].records))+'/'+str(len(d['job'].frames))+' · 원본 시간/문서 유지'
                return {'PASS_THROUGH'}
            flow.finish(self._scene);self._preview=True;return {'RUNNING_MODAL'}
        except Exception as exc:
            path=str(d['job'].root);self.cancel(context);ui_settings(self._scene).recovery_path=path;ui_settings(self._scene).message=str(exc).splitlines()[-1];self.report({'WARNING'},ui_settings(self._scene).message);return {'CANCELLED'}
    def cancel(self,context):
        if self._scene:flow.cancel(self._scene)
        self._finish(context)


class BC_OT_compositor_controls(bpy.types.Operator):
    bl_idname='building_creator.compositor_controls'
    bl_label='합성 입력'
    # Transient UI actions have no redo-panel authority. Closing a native
    # render window releases its GPU context; Blender's automatic F9 HUD
    # cannot be built during that same event. The next draw restores it.
    bl_options=set()
    action:EnumProperty(items=[(k,k,'') for k in ('LOAD','PRESET','PREVIEW','FRAME','CANCEL','RENDER','PNG_VIEW')])
    def execute(self,context):
        try:
            if self.action!='CANCEL':flow._not_exporting()
            from building_creator.operators.jobs import generation_running
            if generation_running(exclude_compositor=True):raise ValueError('다른 편집·미리보기를 먼저 마무리하세요.')
            if bpy.app.is_job_running('RENDER'):raise ValueError('진행 중인 렌더를 먼저 마무리하세요.')
            scene=context.scene
            if self.action=='LOAD':flow.load_controls(scene)
            elif self.action=='PRESET':flow.load_preset(scene)
            elif self.action=='CANCEL':flow.cancel(scene)
            elif self.action=='PREVIEW':flow.preview(scene)
            elif self.action=='FRAME':flow.preview_frame(scene,ui_settings(scene).preview_frame)
            elif self.action=='PNG_VIEW':
                flow.verify_render(scene)
                from building_creator.blender.compositor_viewer import show_png
                record=show_png(scene);ui_settings(scene).message='출력 색 PNG 미리보기 · 추가 3D 렌더 없음 · 원본 색 설정 유지';ui_settings(scene).recovery_path=record['retained_root']
            else:
                if any(d['refs'] is None for d in flow._captures.values()):raise ValueError('진행 중인 분리 캡처를 먼저 마무리하세요.')
                if scene.as_pointer() not in flow._drafts and not scene.get('bc_compositor_original_set'):raise ValueError('합성 미리보기/확정부터 실행하세요.')
                flow.verify_render(scene)
                from building_creator.blender.compositor_output import target
                result=target(scene)
                from building_creator.blender.compositor_viewer import invoke
                invoke(context,scene,result)
            if self.action in ('PREVIEW','FRAME') and scene.as_pointer() not in flow._captures:
                self._scene=scene;self._key=scene.as_pointer();context.window_manager.modal_handler_add(self);return {'RUNNING_MODAL'}
            return {'FINISHED'}
        except Exception as exc:ui_settings(context.scene).message=str(exc);self.report({'WARNING'},str(exc));return {'CANCELLED'}

    def modal(self,context,event):
        if self._key not in flow._drafts:return {'FINISHED'}
        if event.type=='ESC' and event.value=='PRESS' and context.region and context.region.type=='WINDOW':
            from building_creator.ui import preset_browser
            if not preset_browser.is_open(context):flow.cancel(self._scene);return {'CANCELLED'}
        return {'PASS_THROUGH'}

    def cancel(self,context):
        if getattr(self,'_key',None) in flow._drafts:flow.cancel(self._scene)


class BC_OT_compositor_publish(bpy.types.Operator):
    bl_idname='building_creator.compositor_publish'
    bl_label='현재 프레임 합성 확정'
    # Keep document Undo/Redo, without a transient native F9 HUD after closing
    # the leased render window. Re-running confirm without a draft is invalid.
    bl_options={'UNDO'}
    action:EnumProperty(items=[('CONFIRM','확정',''),('RESTORE','원래 합성 복원','')],default='CONFIRM')
    def execute(self,context):
        try:
            flow._not_exporting()
            from building_creator.operators.jobs import generation_running
            if generation_running(exclude_compositor=True):raise ValueError('다른 편집·미리보기를 먼저 마무리하세요.')
            if bpy.app.is_job_running('RENDER'):raise ValueError('진행 중인 렌더를 먼저 마무리하세요.')
            if self.action=='CONFIRM':flow.confirm(context.scene)
            else:flow.restore(context.scene)
            return {'FINISHED'}
        except Exception as exc:ui_settings(context.scene).message=str(exc);self.report({'WARNING'},str(exc));return {'CANCELLED'}


class BC_OT_compositor_export(bpy.types.Operator):
    bl_idname='building_creator.compositor_export'
    bl_label='확정한 범위 PNG 시퀀스 저장'
    bl_options={'REGISTER'}
    scaled_preview:BoolProperty(default=False,options={'HIDDEN','SKIP_SAVE'})

    def execute(self,context):
        self._job=None;self._timer=None
        try:
            from building_creator.operators.jobs import generation_running
            if generation_running(exclude_compositor=self.scaled_preview) or bpy.app.is_job_running('RENDER'):raise ValueError('진행 중인 편집·미리보기·렌더를 먼저 마무리하세요.')
            from building_creator.blender.compositor_export import Export
            self._scene=context.scene
            if self.scaled_preview:
                from building_creator.blender.compositor_scaled_preview import ScaledPreview
                self._job=ScaledPreview(self._scene,ui_settings(self._scene).preview_scale)
            else:self._job=Export(self._scene,ui_settings(self._scene).output_directory)
            self._timer=context.window_manager.event_timer_add(.2,window=context.window);context.window_manager.modal_handler_add(self)
            ui_settings(self._scene).message=('캡처한 합성 미리보기' if self.scaled_preview else '시퀀스 별도 렌더 시작')+' · Esc로 취소';return {'RUNNING_MODAL'}
        except Exception as exc:self.cancel(context);ui_settings(context.scene).message=str(exc);self.report({'WARNING'},str(exc));return {'CANCELLED'}

    def _finish(self,context):
        if self._timer:context.window_manager.event_timer_remove(self._timer);self._timer=None

    def modal(self,context,event):
        from building_creator.blender.compositor_export import _jobs
        if _jobs.get(self._scene.as_pointer()) is not self._job:self._finish(context);return {'CANCELLED'}
        if event.type=='ESC' and event.value=='PRESS':
            from building_creator.ui import preset_browser
            if context.region and context.region.type=='WINDOW' and not preset_browser.is_open(context):self.cancel(context);return {'CANCELLED'}
        if event.type!='TIMER':return {'PASS_THROUGH'}
        try:
            if self._job.poll() is None:
                if not self.scaled_preview:ui_settings(self._scene).message='시퀀스 출력 '+str(self._job.progress())+'/'+str(len(self._job.frames))+' · 완료 전 결과 폴더 게시 없음'
                return {'PASS_THROUGH'}
            if self.scaled_preview:
                path=self._job.result();self._job.cleanup();self._finish(context);controls=ui_settings(self._scene)
                controls.scaled_preview_png=path
                controls.message='합성 미리보기 완료 · %d × %d'%(tuple(self._job.size))
                return {'FINISHED'}
            path=self._job.result();self._job.cleanup();self._finish(context);ui_settings(self._scene).message='PNG RGBA16 시퀀스 저장 완료 · '+path;ui_settings(self._scene).recovery_path=str(self._job.root);return {'FINISHED'}
        except Exception as exc:
            path=str(self._job.root);self.cancel(context);ui_settings(self._scene).recovery_path=path;ui_settings(self._scene).message=str(exc).splitlines()[-1];self.report({'WARNING'},ui_settings(self._scene).message);return {'CANCELLED'}

    def cancel(self,context):
        if self._job:self._job.cancel();ui_settings(self._scene).message='합성 미리보기 취소' if self.scaled_preview else '시퀀스 출력 취소 · 원본/확정 범위 유지 · 검증되지 않은 부분은 진단 보존'
        self._finish(context)


CLASSES=(BC_OT_compositor_capture,BC_OT_compositor_controls,BC_OT_compositor_publish,BC_OT_compositor_export)
