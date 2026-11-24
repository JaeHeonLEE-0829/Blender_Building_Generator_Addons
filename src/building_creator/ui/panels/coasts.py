import bpy


class BC_PT_coasts(bpy.types.Panel):
    bl_label='해안·바다 · 비활성 C 개발';bl_idname='BC_PT_coasts';bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='Building Creator';bl_options={'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls,context):
        from building_creator.blender.coast_editor import available
        return available(context.scene)

    def draw(self,context):
        from building_creator.application.commands.coasts import FIELDS
        from building_creator.operators.coasts import _drafts
        layout=self.layout;s=context.scene.bc_environment;column=layout.column();column.enabled=not s.busy
        column.label(text='일반 환경 활성화·최종 게이트와 구분')
        column.prop(s,'coast_selection');column.operator('building_creator.coast_edit',text='기존 해안 값 읽기').action='LOAD'
        for field in FIELDS:column.prop(s,'coast_'+field)
        column.operator('building_creator.coast_edit',text='해안 변경 미리보기').action='PREVIEW'
        q=_drafts.get(context.scene.as_pointer())
        if q:
            r=q['report'];box=column.box();box.label(text='차단됨' if q['blocked'] else '변경 대상 확인',icon='ERROR' if q['blocked'] else 'CHECKMARK')
            for k in ('coast_id','ground_id','region_id'):box.label(text=k+' '+r[k])
            box.label(text='변경 부품 '+str(len(r['changed_components'])))
            for reason in r['reasons']:
                for i in range(0,len(reason),48):box.label(text=reason[i:i+48])
            row=box.row();apply=row.row();apply.enabled=not q['blocked'];apply.operator('building_creator.coast_edit',text='해안 변경 확정').action='APPLY';row.operator('building_creator.coast_edit',text='취소').action='CANCEL'
        if s.message:layout.label(text=s.message[:88])
