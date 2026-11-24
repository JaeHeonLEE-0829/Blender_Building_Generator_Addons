import bpy
from building_creator.blender.adapters.scene_look import load_look

class BC_PT_scene_look(bpy.types.Panel):
    bl_label='조명 · HDRI와 독립 태양'
    bl_idname='BC_PT_scene_look'
    bl_space_type='VIEW_3D'
    bl_region_type='UI'
    bl_category='Building Creator'
    bl_options={'DEFAULT_CLOSED'}
    def draw(self,context):
        from building_creator.blender.look_runtime import _drafts
        from building_creator.operators.jobs import generation_running
        layout=self.layout;s=context.scene.bc_environment;col=layout.column();col.enabled=not generation_running(exclude_look=True);row=col.row(align=True);row.operator('building_creator.scene_look_controls',text='현재 값 읽기').action='LOAD';row.operator('building_creator.scene_look_controls',text='선택 프리셋 읽기').action='PRESET';col.prop(s,'look_mode')
        if s.look_mode!='RESTORE':
            if s.look_mode=='HDRI':col.prop(s,'look_hdri');col.prop(s,'look_accept_source');col.prop(s,'look_rotation')
            else:col.prop(s,'look_color')
            col.prop(s,'look_strength');col.prop(s,'look_sun_enabled');sun=col.column();sun.enabled=s.look_sun_enabled;sun.prop(s,'look_sun_energy');sun.prop(s,'look_sun_angle');sun.prop(s,'look_sun_rotation')
        col.operator('building_creator.scene_look_controls',text='실제 조명 미리보기',icon='WORLD').action='PREVIEW'
        space=getattr(context,'space_data',None)
        if space is None and getattr(context,'area',None) and context.area.type=='VIEW_3D':
            space=context.area.spaces.active
        shading=getattr(space,'shading',None)
        vbox=col.box()
        if shading is not None:
            kind=shading.type
            if kind=='RENDERED':
                world_on=getattr(shading,'use_scene_world_render',True)
                lights_on=getattr(shading,'use_scene_lights_render',True)
                if world_on and lights_on:
                    vbox.label(text='뷰포트 조명: Scene World / Lights (Rendered)',icon='WORLD')
                else:
                    vbox.label(text='뷰포트 조명: Studio (Rendered · Scene World/Lights 일부 꺼짐)',icon='INFO')
            elif kind=='MATERIAL' and shading.use_scene_world and shading.use_scene_lights:
                vbox.label(text='뷰포트 조명: Scene World / Lights (Material)',icon='WORLD')
            else:
                mode='Material · Studio' if kind=='MATERIAL' else f'{kind} · Studio'
                vbox.label(text=f'뷰포트 조명: Studio ({mode} · 실제 World/태양 미표시)',icon='INFO')
        vbox.operator('building_creator.scene_look_controls',text='뷰포트에 실제 조명 표시').action='VIEW'
        draft=_drafts.get(context.scene.as_pointer())
        if draft:
            box=col.box();box.label(text='변경: World / 독립 태양 · 원래 문서 유지');box.label(text='조명 ID: '+draft['doc'].building_id[-12:]);row=box.row(align=True);row.operator('building_creator.scene_look_confirm',text='확정',icon='CHECKMARK');row.operator('building_creator.scene_look_controls',text='취소',icon='X').action='CANCEL'
        doc=load_look(context.scene)
        if doc:col.label(text='저장된 조명: '+doc.data['version']+' · '+doc.building_id[-8:])
        col.label(text='HDRI와 태양은 독립 · 기존 World/노드는 보존')
        box=col.box();box.label(text='조명 프리셋 · 원본은 보존');box.operator('building_creator.preset_browser',text='이미지 브라우저 · 조명 선택',icon='ASSET_MANAGER').mode='LIGHT';box.operator('building_creator.lighting_preset_load',text='조명 JSON 직접 선택');box.prop(s,'look_preset_name');box.prop(s,'look_preset_copy');save=box.row();save.enabled=not draft and bool(doc and doc.data.get('active',True));save.operator('building_creator.lighting_preset_save',text='적용된 조명 새 프리셋 저장')
        if s.look_preset_path:box.label(text='불러온 프리셋 · 미리보기 후 확정');box.prop(s,'look_preset_path')
        for key in context.scene.keys():
            if key.startswith('bc_look_recovered_'):
                item=context.scene[key];col.label(text='수정 보존: '+key+' · '+item.name,icon='RECOVER_LAST')
        if s.message:
            for line in s.message.split('\n'):layout.label(text=line[:100])
