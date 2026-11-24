import bpy
from building_creator.blender.display_environment import load_environment, display_panel
from building_creator.core.vegetation import rows,metadata
from building_creator.ui.panels.parcel_layout import wrap

@display_panel
class BC_PT_vegetation(bpy.types.Panel):
    bl_label='식생 편집 → 필지 건물';bl_idname='BC_PT_vegetation';bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='Building Creator';bl_order=-11
    @classmethod
    def poll(cls,context):return load_environment(context.scene) is not None
    def draw(self,context):
        scene=context.scene;s=scene.bc_environment;col=self.layout.column();col.enabled=not s.busy
        col.prop(s,'veg_ground');col.prop(s,'veg_action');row=col.row(align=True);row.prop(s,'veg_kind');row.prop(s,'veg_filter');col.prop(s,'veg_family');col.prop(s,'veg_radius')
        settings=load_environment(scene).data['vegetation'].get(s.veg_ground_id,{})
        if settings.get('resource_version')==5:wrap(col,'이전 자원5의 외형을 유지합니다. 이 지면의 형태 편집도 기존 원형을 사용하며 자동 교체하지 않습니다.',context.region.width)
        col.operator('building_creator.vegetation_brush',text='뷰포트 식생 브러시 시작',icon='BRUSH_DATA')
        wrap(col,'왼쪽 드래그 한 획 확정 · Esc 획 취소/종료 · 잠금·수동 수정 항목 유지',context.region.width)
        wrap(col,'같은 실제 지면의 다른 마을 도로·대지·담장·시설·포장·제외 기록도 보존합니다. 불가한 후보는 대상 ID와 이유를 표시합니다.',context.region.width)
        col.prop(s,'veg_details')
        if s.veg_details:
            for k in ('veg_spacing','veg_density','veg_seed','veg_scale','veg_scale_jitter','veg_yaw','veg_yaw_jitter','veg_random_variant','veg_variant','veg_keep_variation','veg_slope_max','veg_height_min','veg_height_max','veg_water_distance'):col.prop(s,k)
        col.prop(s,'veg_entity_details')
        if s.veg_entity_details:
            env=load_environment(scene);settings=env.data['vegetation'].get(s.veg_ground_id,{})
            p=next(((k,p) for k,p in rows(settings) if p[6]==s.veg_selected),None)
            if p:
                meta=metadata(settings).get('entities',{}).get(p[1][6],{});status='잠금' if meta.get('locked') else '수동 수정 보호' if meta.get('manual') or meta.get('user_modified') else '브러시 편집 가능';wrap(col,s.veg_selected[-12:]+' · '+status,context.region.width)
            else:wrap(col,'작업을 가까운 항목 선택으로 바꾸고 뷰포트를 클릭하세요.',context.region.width)
            row=col.row(align=True)
            row.operator('building_creator.vegetation',text='선택 잠금',icon='LOCKED').action='LOCK';row.operator('building_creator.vegetation',text='잠금 해제',icon='UNLOCKED').action='UNLOCK'
            for k in ('veg_position','veg_scale','veg_yaw','veg_variant'):col.prop(s,k)
            col.operator('building_creator.vegetation',text='선택 항목에 적용 · 수동 수정 보호').action='EDIT'
            wrap(col,'수동 수정 항목은 일반 제거·교체에서 유지합니다. 되돌리기 또는 선택 수정을 사용하세요.',context.region.width)
        from building_creator.operators.vegetation import _drafts
        if s.veg_action!='PICK':
            col.operator('building_creator.vegetation',text='3D 커서 한 획 미리보기').action='PREVIEW'
        if scene.as_pointer() in _drafts:
            row=col.row(align=True);row.operator('building_creator.vegetation',text='식생 확정').action='APPLY';row.operator('building_creator.vegetation',text='취소').action='CANCEL'
        if s.message:wrap(col,s.message,context.region.width)
        box=col.box();wrap(box,'식생을 정리한 뒤 아래 필지 · 선택 프리셋 자동배치 패널에서 대상·목록·시드를 지정하세요.',context.region.width)
        from building_creator.operators.city import selected
        obj=selected(context)
        if obj:
            box=col.box();box.label(text='선택 건물 한 채 개별 수정')
            box.operator('building_creator.city_edit',text='이 건물만 편집 · 설계 분리',icon='DUPLICATE').scope='ONE'
            if scene.bc_city.editing_placement==obj['bc_city_placement_id'] and scene.bc_settings.building_id==obj['bc_city_design_id']:
                box.prop(scene.bc_settings,'floors');box.operator('building_creator.generate',text='건물 수정 적용')
        wrap(col,'저장: Blender 파일 메뉴 / Ctrl Shift S · 재열기: Ctrl O',context.region.width)
