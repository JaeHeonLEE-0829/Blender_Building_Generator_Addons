import bpy


class BC_PT_bridges(bpy.types.Panel):
    bl_label='교량 · 도로교·보행교'
    bl_idname='BC_PT_bridges';bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='Building Creator';bl_options={'DEFAULT_CLOSED'}

    def draw(self,context):
        from building_creator.operators.bridges import _drafts
        from building_creator.blender.adapters.environment import load_environment
        layout=self.layout;sc=context.scene;s=sc.bc_environment;env=load_environment(sc)
        if env is None:layout.label(text='기존 환경과 소유 구역을 선택하세요.');return
        col=layout.column();col.enabled=not s.busy;col.prop(s,'region',text='소유 구역');col.prop(s,'bridge_action')
        if s.bridge_action!='CREATE':col.prop(s,'bridge');col.operator('building_creator.bridge_edit',text='기존 교량 값 읽기').action='LOAD'
        if s.bridge_action in ('CREATE','EDIT','RESET_FOUNDATIONS'):
            if s.bridge_action!='RESET_FOUNDATIONS':
                row=col.row();row.enabled=s.bridge_action=='CREATE';row.prop(s,'bridge_kind')
                if s.bridge_kind=='ROAD':
                    for name in ('bridge_road_a','bridge_road_a_end','bridge_road_b','bridge_road_b_end'):col.prop(s,name)
                    col.prop(s,'bridge_coedit_roads')
                else:col.prop(s,'bridge_start');col.prop(s,'bridge_end')
                col.operator('building_creator.bridge_edit',text='선택 가능한 기존 수계 읽기').action='REFRESH'
                box=col.box();box.prop(s,'bridge_show_waters')
                if s.bridge_show_waters:
                    for item in s.bridge_waters:box.prop(item,'selected',text=item.title)
                    if not s.bridge_waters:box.label(text='위 버튼으로 수계 목록을 읽으세요.')
                else:box.label(text='선택 수계 '+str(sum(v.selected for v in s.bridge_waters)))
                for name in ('width','sidewalk','deck_height','approach_length','pier_spacing'):col.prop(s,'bridge_'+name)
                col.prop(s,'bridge_dimensions')
                if s.bridge_dimensions:
                    for name in ('deck_thickness','pier_size','rail_height'):col.prop(s,'bridge_'+name)
                col.prop(s,'bridge_clearances')
                if s.bridge_clearances:
                    for name in ('water_clearance','wave_allowance','channel_clearance','foundation_embed'):col.prop(s,'bridge_'+name)
                if s.bridge_action=='EDIT':col.prop(s,'bridge_reset')
            else:col.prop(s,'bridge_foundation_embed')
        col.label(text='직선 상판2–80m · 진입은 별도 길이')
        col.label(text='도로교10% / 보행교12% · 지형 자동 변경 없음')
        col.operator('building_creator.bridge_edit',text='교량 변경 미리보기',icon='HIDE_OFF').action='PREVIEW'
        draft=_drafts.get(sc.as_pointer())
        if draft:
            q=draft['proposal'];r=q['report'];box=col.box();box.label(text='차단됨' if q['blocked'] else '변경 대상 확인',icon='ERROR' if q['blocked'] else 'CHECKMARK');box.label(text=r['action']+' · '+r['bridge_id'][-8:])
            for reason in r['reasons']:
                for i in range(0,len(reason),48):box.label(text=reason[i:i+48])
            box.label(text='검사 대상 부품 '+str(len(r['affected_part_ids']))+' · 도로 '+str(len(r['affected_road_ids'])));box.prop(s,'bridge_details')
            if s.bridge_details:
                for identity in [r['bridge_id'],*r['affected_part_ids'],*r['affected_road_ids'],*r['water_ids']]:box.label(text=identity)
                for change in r.get('changed_roads',[]):
                    box.label(text='공동 폭 편집 '+change['road_id']);box.label(text='폭 '+str(change['before']['width'])+' → '+str(change['after']['width'])+' / 보도 '+str(change['before'].get('sidewalk',0))+' → '+str(change['after'].get('sidewalk',0)))
                for change in r.get('road_width_requests',[]):
                    box.label(text='진입 도로 검사 '+change['road_id']);box.label(text='도로 폭/보도 '+str(change['before_width'])+' / '+str(change['before_sidewalk']));box.label(text='교량 요청 폭/보도 '+str(change['requested_width'])+' / '+str(change['requested_sidewalk']))
                box.label(text='이전 '+str(r.get('before_bounds')));box.label(text='이후 '+str(r.get('after_bounds')))
                for identity in r.get('changed_components',[]):box.label(text='변경 '+identity)
            row=box.row();apply=row.row();apply.enabled=not q['blocked'];apply.operator('building_creator.bridge_edit',text='변경 확정',icon='CHECKMARK').action='APPLY';row.operator('building_creator.bridge_edit',text='취소',icon='X').action='CANCEL'
        if s.message:layout.label(text=s.message[:90])
