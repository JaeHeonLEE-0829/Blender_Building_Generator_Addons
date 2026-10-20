"""Whole-preset library and deferred profile-switch confirmation."""
import bpy
from bpy.props import StringProperty,EnumProperty
from building_creator.application.commands.designs import capture_preset
from building_creator.blender.adapters.execution import load_blueprint
from building_creator.blender.persistence import presets
from building_creator.blender.property_groups.settings import parameter_values
from building_creator.operators.building import selected_id,authoring_scene

_synchronizing=0
_requests={}


def save_design(blueprint,name):
    """Shared save/discard/cancel flow for profile and city editor transitions."""
    return presets.save(capture_preset(blueprint,name))


def set_profile(settings,value):
    global _synchronizing
    _synchronizing+=1
    try:
        settings.profile=value
    finally:
        _synchronizing-=1


def clear_requests():
    _requests.clear()


def profile_changed(settings,context):
    if _synchronizing or not settings.building_id:
        return
    bid=settings.building_id
    source=load_blueprint(bid)
    if source is None:
        return
    previous=source.to_dict()['parameters']['building.type']
    requested=settings.profile
    if requested==previous:
        return
    # Keep the displayed/current type authoritative until the transaction commits.
    set_profile(settings,previous)
    from building_creator.operators.jobs import generation_running
    if generation_running() or context.scene.get('bc_preview'):
        settings.last_message='진행 중 작업 또는 미리보기에서는 유형을 전환할 수 없습니다.'
        return
    scene_name=settings.id_data.name
    token=object()
    _requests[scene_name]=token
    def prompt():
        if _requests.get(scene_name) is not token:
            return None
        _requests.pop(scene_name,None)
        scene=bpy.data.scenes.get(scene_name)
        if scene is None or not hasattr(scene,'bc_settings') or bpy.context.scene!=scene:
            return None
        if selected_id(bpy.context)!=bid or generation_running():
            return None
        bpy.ops.building_creator.design_transition('INVOKE_DEFAULT',target_profile=requested,
                                                 preset_path='',building_id=bid,expected_hash=source.hash)
        return None
    bpy.app.timers.register(prompt,first_interval=.05)


def current(context,bid=''):
    bid=bid or selected_id(context)
    scene=authoring_scene(context,bid)
    blueprint=load_blueprint(bid)
    if blueprint is None or scene.get('bc_preview'):
        raise ValueError('Select an editable building / 편집할 건물을 선택하세요')
    if scene.bc_settings.building_id!=bid:
        raise ValueError('Load selected building settings first / 선택 건물 설정을 먼저 불러오세요')
    pending=blueprint.edited(lambda d:d['parameters'].update(parameter_values(scene.bc_settings,d['parameters'])))
    return scene,blueprint,pending


class BC_OT_save_building_preset(bpy.types.Operator):
    bl_idname='building_creator.save_building_preset'
    bl_label='Save whole-building preset / 건물 전체 프리셋 저장'
    name: StringProperty(name='프리셋 이름 / Preset name',default='My building',maxlen=120)

    def invoke(self,context,event):
        try:
            _,_,bp=current(context)
            self.name=bp.to_dict()['metadata']['display_name']
        except ValueError as exc:
            self.report({'ERROR'},str(exc)); return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(self,width=430)

    def draw(self,context):
        self.layout.prop(self,'name')
        self.layout.label(text='적용 전 설정·배치·규칙·오버라이드·잠금을 함께 저장합니다.')
        self.layout.label(text='외부 에셋은 참조로 저장됩니다. 원본 에셋이 필요합니다.')

    def execute(self,context):
        from building_creator.operators.jobs import generation_running
        if generation_running():
            return {'CANCELLED'}
        try:
            scene,_,bp=current(context)
            path=presets.save(capture_preset(bp,self.name))
            scene.bc_settings.building_preset=path.name
            scene.bc_settings.last_message='전체 프리셋 저장: '+self.name
            return {'FINISHED'}
        except Exception as exc:
            self.report({'ERROR'},str(exc)); return {'CANCELLED'}


class BC_OT_design_transition(bpy.types.Operator):
    bl_idname='building_creator.design_transition'
    bl_label='Change building design / 건물 디자인 전환'
    target_profile: StringProperty(options={'SKIP_SAVE'})
    preset_path: StringProperty(options={'SKIP_SAVE'})
    building_id: StringProperty(options={'SKIP_SAVE'})
    expected_hash: StringProperty(options={'SKIP_SAVE'})
    save_before: EnumProperty(name='현재 디자인',items=[
        ('SAVE','전체 프리셋으로 저장 후 전환','현재 적용 전 변경도 함께 저장'),
        ('DISCARD','저장하지 않고 전환','잠금·분리·명시적 오버라이드는 유지')],default='SAVE')
    preset_name: StringProperty(name='저장할 프리셋 이름',maxlen=120)

    def invoke(self,context,event):
        try:
            scene,bp,_=current(context,self.building_id)
            self.building_id=bp.building_id
            self.expected_hash=self.expected_hash or bp.hash
            self.preset_name=bp.to_dict()['metadata']['display_name']
            if self.target_profile:
                self.preset_path=''
            else:
                self.preset_path=str(presets.selected_path(scene.bc_settings))
                presets.read(self.preset_path)
        except Exception as exc:
            self.report({'ERROR'},str(exc)); return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(self,width=480,confirm_text='전환 / Switch')

    def draw(self,context):
        layout=self.layout
        if self.target_profile:
            layout.label(text='건물 형식 → '+self.target_profile,icon='FILE_REFRESH')
            layout.label(text='형식 기본값을 바꾸고 직접 변경한 값은 유지합니다.')
        else:
            layout.label(text='선택한 전체 프리셋을 기존 건물에 적용합니다.')
        layout.prop(self,'save_before',expand=True)
        if self.save_before=='SAVE':
            layout.prop(self,'preset_name')
        layout.label(text='잠금·분리·오버라이드 유지 · 취소하면 현재 상태 유지')
        layout.label(text='외부 에셋 참조는 원본 에셋이 필요합니다.')

    def execute(self,context):
        from building_creator.operators.jobs import generation_running
        if generation_running():
            return {'CANCELLED'}
        try:
            scene,source,pending=current(context,self.building_id)
            if selected_id(context)!=source.building_id or (self.expected_hash and source.hash!=self.expected_hash):
                raise ValueError('Building changed while dialog was open; reopen the transition dialog')
            # Validate the requested transition before saving or launching a job.
            from building_creator.profiles.authoring import PROFILES
            if self.target_profile:
                if self.target_profile not in PROFILES or pending.read_only:
                    raise ValueError('Unsupported target profile or read-only building')
                if pending.to_dict()['parameters'].get('authoring.mode','AUTO')!='AUTO':
                    raise ValueError('Switch to Auto editing mode before changing building type / 자동 제작 모드에서 전환하세요')
            else:
                presets.read(self.preset_path)
            if self.save_before=='SAVE':
                path=save_design(pending,self.preset_name)
                scene.bc_settings.building_preset=path.name
            result=bpy.ops.building_creator.generate(target_profile=self.target_profile,
                preset_file=self.preset_path,expected_hash=source.hash,target_building=source.building_id)
            return {'FINISHED'} if result=={'RUNNING_MODAL'} else result
        except Exception as exc:
            self.report({'ERROR'},str(exc)); return {'CANCELLED'}


CLASSES=(BC_OT_save_building_preset,BC_OT_design_transition)
