import bpy


class BC_PT_water_network(bpy.types.Panel):
    bl_label='연결 수계 · 상류·합류·낙차·출구'
    bl_idname='BC_PT_water_network'
    bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='Building Creator';bl_options={'DEFAULT_CLOSED'}

    def draw(self,context):
        from building_creator.operators.water_network import _drafts
        from building_creator.blender.adapters.environment import load_environment
        from building_creator.ui.panels.parcel_layout import wrap
        layout=self.layout;s=context.scene.bc_environment;env=load_environment(context.scene)
        if env is None:layout.label(text='기존 환경과 소유 구역을 먼저 선택하세요.');return
        column=layout.column();column.enabled=not s.busy;column.prop(s,'region',text='소유 구역');column.prop(s,'water_mode',expand=True)
        if s.water_mode=='NODE':
            column.prop(s,'water_node_action')
            if s.water_node_action!='CREATE':column.prop(s,'water_node');column.operator('building_creator.water_network_edit',text='기존 연결점 값 읽기').action='LOAD'
            if s.water_node_action in ('CREATE','EDIT'):column.prop(s,'water_position');column.prop(s,'water_role')
        else:
            column.prop(s,'water_edge_action')
            if s.water_edge_action!='CREATE':column.prop(s,'water_edge');column.operator('building_creator.water_network_edit',text='기존 구간·점 값 읽기').action='LOAD'
            if s.water_edge_action=='CREATE':column.prop(s,'water_source');column.prop(s,'water_target')
            if s.water_edge_action in ('CREATE','EDIT'):
                for name in ('water_kind','water_width','water_depth','water_bank_width','water_wet_width','water_flow_speed'):column.prop(s,name)
            if s.water_edge_action in ('ADD_POINT','MOVE_POINT','DELETE_POINT','LOCK_POINT','UNLOCK_POINT'):column.prop(s,'water_index')
            if s.water_edge_action in ('ADD_POINT','MOVE_POINT'):column.prop(s,'water_position')
        category='water_nodes' if s.water_mode=='NODE' else 'water_edges';identity=s.water_node_id if s.water_mode=='NODE' else s.water_edge_id;record=env.data.get(category,{}).get(identity)
        if record and (s.water_mode=='NODE' and s.water_node_action!='CREATE' or s.water_mode=='EDGE' and s.water_edge_action!='CREATE'):
            column.label(text='대상 잠금: '+('잠김' if record.get('locked') else '해제'))
            if s.water_mode=='EDGE' and s.water_edge_action in ('MOVE_POINT','DELETE_POINT','LOCK_POINT','UNLOCK_POINT') and 0<s.water_index<=len(record['point_ids']):
                pid=record['point_ids'][s.water_index-1];wrap(column,pid,context.region.width);column.label(text='제어점 잠금: '+('잠김' if record.get('point_locks',{}).get(pid) else '해제'))
        wrap(column,'지정 수위 유지 · 보호 대상·기존 식생 자동 변경 없음',context.region.width)
        wrap(column,'환경 소유 지형 지원 · 복사/연결 지면·교량은 후속',context.region.width)
        column.operator('building_creator.water_network_edit',text='수계 변경 미리보기',icon='HIDE_OFF').action='PREVIEW'
        draft=_drafts.get(context.scene.as_pointer())
        if draft:
            q=draft['proposal'];r=q['report'];box=column.box();box.label(text='차단됨' if q['blocked'] else '확정 대상 확인',icon='ERROR' if q['blocked'] else 'CHECKMARK')
            box.label(text=r['action']+' · '+str(len(r['affected_node_ids']))+'연결점 / '+str(len(r['affected_edge_ids']))+'구간')
            levels=r.get('level_impact')
            if levels:
                wrap(box,'월드 수위: 기존 '+str(levels['before'])+' m → 요청 '+str(levels['requested'])+' m'+(' (차단 · 원래 수위 유지)' if q['blocked'] else ' (미확정)'),context.region.width)
                if levels['fixed']:box.label(text='수위 유지 · 인접 잠금 연결점 '+str(len(levels['fixed']))+'개',icon='LOCKED')
            for reason in r['reasons']:wrap(box,reason,context.region.width)
            network=r.get('network',r['network_before']);box.label(text=('변경 연결망' if 'network' in r else '유지할 연결망')+' · 미완성 '+str(len(network['incomplete_node_ids']))+' · 출구 '+str(len(network['outlet_ids'])))
            box.prop(s,'water_details')
            if s.water_details:
                if levels:
                    for nid,z in levels['fixed']:wrap(box,'잠금 연결점 '+nid+' · '+str(z)+' m 유지',context.region.width)
                for identity in r['affected_node_ids']+r['affected_edge_ids']+r.get('affected_point_ids',[]):wrap(box,identity,context.region.width)
                for change in r.get('terrain_changes',[]):
                    wrap(box,change['identity'],context.region.width);wrap(box,'이전 '+str(change['before_bounds']),context.region.width);wrap(box,'이후 '+str(change['after_bounds']),context.region.width)
                for name in ('changed_components','removed_components'):
                    for identity in r.get(name,[]):wrap(box,name+' '+identity,context.region.width)
            row=box.row();apply=row.row();apply.enabled=not q['blocked'];apply.operator('building_creator.water_network_edit',text='변경 확정',icon='CHECKMARK').action='APPLY';row.operator('building_creator.water_network_edit',text='취소',icon='X').action='CANCEL'
        if s.message:wrap(layout,s.message,context.region.width)
