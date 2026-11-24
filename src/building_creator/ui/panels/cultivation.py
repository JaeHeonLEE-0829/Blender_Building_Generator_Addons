import bpy


class BC_PT_cultivation(bpy.types.Panel):
    bl_label='경작 필지 · 작물·둑·지형 추종';bl_idname='BC_PT_cultivation';bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='Building Creator';bl_options={'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls,context):
        from building_creator.blender.cultivation_editor import available
        return available(context.scene)

    def draw(self,context):
        from building_creator.application.commands.cultivation import FIELDS,EDIT_FIELDS
        from building_creator.operators.cultivation import _drafts
        from building_creator.ui.panels.parcel_layout import wrap
        s=context.scene.bc_environment;layout=self.layout;column=layout.column();column.enabled=not s.busy
        column.label(text='기존 필지 ID·지면·보호 높이 유지')
        column.prop(s,'cultivation_selection');column.prop(s,'cultivation_operation')
        if s.cultivation_operation=='RESTORE':column.prop(s,'cultivation_history_selection')
        column.operator('building_creator.cultivation_edit',text='선택 필지·작업 값 읽기').action='LOAD'
        fields=FIELDS if s.cultivation_operation=='EDIT' else EDIT_FIELDS if s.cultivation_operation=='CREATE' else ()
        for field in fields:column.prop(s,'cultivation_'+field)
        if s.cultivation_operation=='TO_GENERAL':wrap(column,'선택 필지의 작물·둑만 제거합니다. 경계·지면·건물·도로·식생은 유지하고 원본 경작 설정을 보관합니다.',context.region.width)
        elif s.cultivation_operation=='RESTORE':wrap(column,'선택한 원본 설정을 정확히 복원합니다. 현재 경계·대지·시설과 충돌하면 자동 수정 없이 차단합니다.',context.region.width)
        if s.cultivation_operation in ('EDIT','CREATE'):
            wrap(column,'새로 지정하거나 전환한 경작은 기존 삼각형 지면을 추종합니다. 최대 경사35%, 둑 예각·붕괴는 차단하며 지형을 평탄화하지 않습니다.',context.region.width)
        if s.cultivation_operation=='EDIT':column.operator('building_creator.cultivation_edit',text='선택 경작 필지 · 기존 경계 도구로').action='BOUNDARY'
        column.operator('building_creator.cultivation_edit',text='작물·둑·경계 변경 미리보기').action='PREVIEW'
        q=_drafts.get(context.scene.as_pointer())
        if q:
            r=q['report'];box=column.box();box.label(text='차단됨' if q['blocked'] else '변경 대상 확인',icon='ERROR' if q['blocked'] else 'CHECKMARK')
            for k in ('parcel_id','owner_id','frame_id','ground_id','region_id'):wrap(box,k+' '+r[k],context.region.width)
            labels={'EDIT':'기존 경작 편집','TO_GENERAL':'일반 필지로 전환','CREATE':'새 경작 지정','RESTORE':'보관 설정 복원'}
            wrap(box,'작업 '+labels[r['operation']],context.region.width)
            if r['operation']=='RESTORE':wrap(box,'보관 원본 '+r.get('history_id',''),context.region.width)
            for kind in ('created_components','removed_components'):
                for component_id in r.get(kind,()):wrap(box,('생성할 실체 ' if kind=='created_components' else '제거할 실체 ')+component_id,context.region.width)
            box.label(text='유지할 경계 점 '+str(len(r['point_ids']))+' / 변경 부품 '+str(len(r['changed_components'])))
            for reason in r['reasons']:wrap(box,reason,context.region.width)
            row=box.row();apply=row.row();apply.enabled=not q['blocked'];apply.operator('building_creator.cultivation_edit',text='경작 변경 확정').action='APPLY';row.operator('building_creator.cultivation_edit',text='취소').action='CANCEL'
        if s.message:wrap(layout,s.message,context.region.width)
