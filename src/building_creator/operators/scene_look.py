import bpy
from bpy.props import EnumProperty,StringProperty,FloatProperty
from building_creator.blender import runtime
from building_creator.blender.adapters.scene_look import load_look,SceneLookAdapter
from building_creator.core.scene_look import SceneLookDocument
from building_creator.core.contracts.generation import PlanDiffService
from building_creator.application.services.transaction import BuildingTransaction

_input_watchers=set()


class BC_OT_scene_look(bpy.types.Operator):
    bl_idname='building_creator.scene_look'
    bl_label='환경 조명 적용'
    bl_options={'REGISTER','UNDO'}
    preset:EnumProperty(items=[('DAY','낮',''),('NIGHT','밤',''),('HDRI','HDRI 파일',''),('RESTORE','이전 조명 복원','')])
    filepath:StringProperty(subtype='FILE_PATH')
    strength:FloatProperty(name='HDRI 밝기',default=.5,min=0,max=100)
    rotation:FloatProperty(name='HDRI 회전',subtype='ANGLE',default=0)
    def invoke(self,context,event):
        if self.preset=='HDRI':
            context.window_manager.fileselect_add(self);return {'RUNNING_MODAL'}
        return self.execute(context)
    def execute(self,context):
        try:
            from building_creator.operators.jobs import generation_running
            if generation_running():raise ValueError('다른 작업·조명 미리보기를 먼저 확정하거나 취소하세요.')
            old=load_look(context.scene);desired=old or SceneLookDocument()
            if old and old.data['version']=='1.2.0' and old.data['compositing']['enabled']:raise ValueError('현재 합성을 먼저 복원한 뒤 조명을 바꾸고 다시 캡처하세요.')
            if self.preset=='RESTORE':desired=desired.restore_lighting()
            elif self.preset=='HDRI':
                from building_creator.blender.adapters.scene_look import source_binding
                desired=desired.controls({'preset':'HDRI','hdri':bpy.path.abspath(self.filepath),'hdri_source':source_binding(self.filepath),'strength':self.strength,'rotation':self.rotation})
            elif self.preset!='RESTORE':desired=desired.edited(lambda d:d.update(active=True)).preset(self.preset)
            previous=old.plan() if old else None;plan=desired.plan()
            with runtime.MutationGuard():
                BuildingTransaction(SceneLookAdapter(context.scene),runtime.diagnostics()).execute(
                    desired,previous,plan,PlanDiffService().diff(previous,plan),runtime.diagnostics().operation())
            return {'FINISHED'}
        except Exception as exc:
            self.report({'WARNING'},str(exc));return {'CANCELLED'}


class BC_OT_scene_look_controls(bpy.types.Operator):
    bl_idname='building_creator.scene_look_controls'
    bl_label='조명 미리보기'
    bl_options={'REGISTER'}
    action:EnumProperty(items=[(x,x,'') for x in ('LOAD','PRESET','PREVIEW','CANCEL','VIEW')])
    def execute(self,context):
        try:
            from building_creator.operators.jobs import generation_running
            from building_creator.blender import look_runtime as look
            if generation_running(exclude_look=True):raise ValueError('진행 중인 다른 작업을 먼저 마무리하세요.')
            scene=context.scene
            if self.action=='CANCEL':look.cancel(scene)
            elif self.action=='LOAD':look.load_controls(scene)
            elif self.action=='PRESET':look.load_controls(scene,scene.bc_environment.look_mode)
            elif self.action=='VIEW':
                draft=look._drafts.get(scene.as_pointer())
                if not draft:raise ValueError('조명 미리보기부터 만드세요.')
                if context.area.type!='VIEW_3D':raise ValueError('3D 뷰에서 조명 표시를 선택하세요.')
                space=context.area.spaces.active
                if 'view' not in draft:draft['view']=(space,space.shading.type,space.shading.use_scene_world,space.shading.use_scene_lights)
                space.shading.type='MATERIAL';space.shading.use_scene_world=True;space.shading.use_scene_lights=True
            else:
                look.preview(scene);self._scene=scene;self._scene_pointer=scene.as_pointer()
                scene.bc_environment.message='조명 실제 미리보기 · 권위 문서는 확정 전까지 유지 · World/태양 독립 제어'
                if not bpy.app.background and self._scene_pointer not in _input_watchers:
                    _input_watchers.add(self._scene_pointer);context.window_manager.modal_handler_add(self);return {'RUNNING_MODAL'}
            return {'FINISHED'}
        except Exception as exc:self.report({'WARNING'},str(exc));context.scene.bc_environment.message=str(exc);return {'CANCELLED'}
    def modal(self,context,event):
        from building_creator.blender.look_runtime import _drafts
        # Native Undo/load may already have replaced the old Scene wrapper.
        if self._scene_pointer not in _drafts:_input_watchers.discard(self._scene_pointer);return {'FINISHED'}
        from building_creator.ui import preset_browser
        if event.type=='ESC' and preset_browser.is_open(context):return {'PASS_THROUGH'}
        if event.type=='ESC' and event.value=='PRESS' and context.region and context.region.type=='WINDOW':
            from building_creator.blender.look_runtime import cancel
            try:cancel(self._scene)
            except Exception as exc:self.report({'WARNING'},str(exc));return {'PASS_THROUGH'}
            _input_watchers.discard(self._scene_pointer);return {'CANCELLED'}
        return {'PASS_THROUGH'}

class BC_OT_scene_look_confirm(bpy.types.Operator):
    bl_idname='building_creator.scene_look_confirm'
    bl_label='조명 미리보기 확정'
    bl_options={'REGISTER','UNDO'}
    def execute(self,context):
        try:
            from building_creator.operators.jobs import generation_running
            if generation_running(exclude_look=True):raise ValueError('다른 작업이 진행 중입니다.')
            from building_creator.blender.look_runtime import confirm
            confirm(context.scene);context.scene.bc_environment.look_accept_source=False;context.scene.bc_environment.look_preset_path='';context.scene.bc_environment.look_preset_hash='';context.scene.bc_environment.message='조명 확정 · 이전 World 보존 · Undo/Redo 가능';return {'FINISHED'}
        except Exception as exc:self.report({'WARNING'},str(exc));context.scene.bc_environment.message=str(exc);return {'CANCELLED'}

class BC_OT_lighting_preset_save(bpy.types.Operator):
    bl_idname='building_creator.lighting_preset_save'
    bl_label='적용 조명 프리셋 저장'
    bl_options={'REGISTER'}
    def execute(self,context):
        try:
            from building_creator.operators.jobs import generation_running
            if generation_running():raise ValueError('미리보기·진행 중인 작업을 먼저 확정하거나 취소하세요.')
            doc=load_look(context.scene)
            if not doc or doc.read_only or not doc.data.get('active',True):raise ValueError('확정된 적용 조명부터 저장하세요.')
            from building_creator.validation.reconciliation import reconcile
            if reconcile(doc.plan(),SceneLookAdapter(context.scene).bindings(doc.building_id)):raise ValueError('직접 수정한 조명을 자동 저장하지 않습니다. 권위 문서와의 차이를 먼저 해결하세요.')
            from building_creator.blender.persistence import lighting_presets
            from building_creator.blender import thumbnail_jobs,preset_browser_index
            s=context.scene.bc_environment;path=lighting_presets.save(doc,s.look_preset_name,copy_hdri=s.look_preset_copy);thumbnail_jobs.lighting(path)
            for library in preset_browser_index._libraries.values():
                if library.mode=='LIGHT':library.refresh()
            s.message='조명 프리셋 저장 · 원본 보존: '+str(path);return {'FINISHED'}
        except Exception as exc:self.report({'WARNING'},str(exc));context.scene.bc_environment.message=str(exc);return {'CANCELLED'}

class BC_OT_lighting_preset_load(bpy.types.Operator):
    bl_idname='building_creator.lighting_preset_load'
    bl_label='조명 프리셋 입력 읽기'
    bl_options={'REGISTER'}
    filepath:StringProperty(subtype='FILE_PATH')
    filter_glob:StringProperty(default='*.json',options={'HIDDEN'})
    def invoke(self,context,event):context.window_manager.fileselect_add(self);return {'RUNNING_MODAL'}
    def execute(self,context):
        try:
            from building_creator.operators.jobs import generation_running
            if generation_running():raise ValueError('기존 작업을 먼저 확정하거나 취소하세요.')
            from building_creator.blender.look_runtime import load_preset
            load_preset(context.scene,self.filepath);return {'FINISHED'}
        except Exception as exc:self.report({'WARNING'},str(exc));context.scene.bc_environment.message=str(exc);return {'CANCELLED'}

CLASSES=(BC_OT_scene_look,BC_OT_scene_look_controls,BC_OT_scene_look_confirm,BC_OT_lighting_preset_save,BC_OT_lighting_preset_load)
