import bpy
from building_creator.blender.display_environment import load_environment, display_panel

@display_panel
class BC_PT_parcels(bpy.types.Panel):
    bl_label='필지 · 생성과 경계 편집'
    bl_idname='BC_PT_parcels'
    bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='Building Creator'
    @classmethod
    def poll(cls,context):return context.region and context.region.type=='UI' and load_environment(context.scene) is not None
    def draw(self,context):
        from building_creator.operators.parcels import _drafts
        s=context.scene.bc_environment;e=load_environment(context.scene);col=self.layout.column();col.enabled=not s.busy and not e.read_only
        col.prop(s,'parcel_operation')
        if s.parcel_operation in ('FRONTAGE','WATER_FRONTAGE'):
            water=s.parcel_operation=='WATER_FRONTAGE'
            col.prop(s,'region');col.prop(s,'water_edge' if water else 'frontage_road');col.prop(s,'parcel_name')
            row=col.row(align=True);row.prop(s,'frontage_first');row.prop(s,'frontage_last')
            col.prop(s,'frontage_side');col.prop(s,'frontage_offset');col.prop(s,'frontage_count')
            row=col.row(align=True);row.prop(s,'frontage_width');row.prop(s,'frontage_depth')
            col.prop(s,'frontage_setback',text='하상·강변 바깥 이격' if water else '도로·보도 이격');col.prop(s,'frontage_gap');col.prop(s,'frontage_boundary');col.prop(s,'frontage_entry')
            col.label(text='각 선분에 지정 개수만 신규 생성 · 기존 필지 유지')
            col.label(text='일부 후보 부적합이면 전체 확정 차단 · 생략 없음')
            if water:
                from building_creator.ui.panels.parcel_layout import wrap
                wrap(col,'선택한 일반 수로의 직선·다중 선분 · 강변 바깥 25cm 이상 이격',context.region.width)
                wrap(col,'필지 내부의 건물 진입만 연결 · 도로 연결이나 수로 횡단을 추측하지 않습니다.',context.region.width)
            else:col.label(text='곡선: 실제 보도 경계 사용 · 경계 128점 초과 차단')
        elif s.parcel_operation=='CREATE':
            col.prop(s,'region');col.prop(s,'parcel_name');col.prop(s,'parcel_shape')
            if s.parcel_shape=='POLYGON':col.prop(s,'parcel_polygon')
            else:
                col.prop(s,'parcel_center');row=col.row(align=True);row.prop(s,'parcel_width');row.prop(s,'parcel_depth')
                if s.parcel_shape=='TRAPEZOID':col.prop(s,'parcel_top_width')
                col.prop(s,'parcel_yaw')
        else:
            col.prop(s,'parcel')
            if s.parcel_operation=='SPLIT':
                col.prop(s,'parcel_cut_edge_a');col.prop(s,'parcel_cut_t_a');col.prop(s,'parcel_cut_edge_b');col.prop(s,'parcel_cut_t_b')
                col.label(text='각 선분 시작 0 → 끝 1 · 내부의 단일 분할선')
            elif s.parcel_operation=='MERGE':
                col.prop(s,'parcel_merge');col.label(text='첫 필지 ID 유지 · 다른 이름은 함께 보존')
            elif s.parcel_operation!='REMOVE':
                col.prop(s,'parcel_index')
                if s.parcel_operation in ('ADD','MOVE'):col.prop(s,'parcel_position')
        if s.parcel_operation in ('SPLIT','MERGE'):
            import json
            from building_creator.core.shared_boundary_topology import joint_neighbors
            from building_creator.ui.panels.parcel_layout import wrap
            required=joint_neighbors(e.data,[s.parcel_selection_id]+([s.parcel_merge_selection_id] if s.parcel_operation=='MERGE' else []))
            chosen=json.loads(s.parcel_joint_ids)
            if required or chosen:
                group=col.box();wrap(group,'공유 담장 이웃을 명시적으로 선택 · 이웃의 필지 형상과 건물은 유지',context.region.width)
                for pid in sorted(set(required)|set(chosen)):
                    row=group.operator('building_creator.parcel_joint_target',text=e.data['parcels'].get(pid,{}).get('name','끊어진 필지')+' · '+pid[-8:],icon='CHECKBOX_HLT' if pid in chosen else 'CHECKBOX_DEHLT');row.parcel_id=pid
                    wrap(group,pid+' · 담장 '+', '.join(required.get(pid,[])),context.region.width)
                group.operator('building_creator.parcel_joint_target',text='공동 대상 비우기').action='CLEAR'
        col.operator('building_creator.parcel_boundary',text='필지 변경 미리보기').action='PREVIEW'
        draft=_drafts.get(context.scene.as_pointer())
        if draft:
            box=col.box()
            shown=False
            for r in draft['proposal']['report']:
                p=r['after'] or r['before'];v=e.data.get('villages',{}).get(p['owner_id'],{}).get('name','장면')
                box.label(text=r['action']+' · '+p['name']+' · '+v)
                box.label(text='구역 '+p['region_id'][-8:]+' · '+str(len(p['polygon']))+'점')
                if r['action'] in ('FRONTAGE','WATER_FRONTAGE'):
                    from building_creator.ui.panels.parcel_layout import wrap
                    wrap(box,'선분 '+str(r['segment'])+' / 후보 '+str(r['slot'])+' · 신규 '+r['parcel_id'],context.region.width)
                    if r['action']=='WATER_FRONTAGE':
                        from building_creator.core.water_frontage import KEY as WATER
                        value=p['extensions'][WATER]
                        wrap(box,'유지할 수로 · '+value['water_edge_id'],context.region.width)
                        wrap(box,'실제 연결점 · '+' / '.join(value['binding']['point_ids']),context.region.width)
                    box.label(text='부적합 · 빨강' if r['reasons'] else '생성 가능 · 주황')
                    for reason in r['reasons']:wrap(box,reason,context.region.width)
                    wrap(box,'청록 화살표: '+('수로' if r['action']=='WATER_FRONTAGE' else '도로')+' 쪽 전면 · 수동 배치 초기 회전',context.region.width)
                if r['action'] in ('SPLIT','MERGE'):
                    box.label(text=r['parcel_id'][-12:]+' · '+('생성' if not r['before'] else '제거' if not r['after'] else '유지'))
                    box.label(text='점 '+str(len(r['before']['point_ids']) if r['before'] else 0)+' → '+str(len(r['after']['point_ids']) if r['after'] else 0))
                    if not shown:
                        shown=True;changes=r['point_changes']
                        box.label(text='점 ID 유지 '+str(len(changes['retained']))+' / 종료 '+str(len(changes['retired']))+' / 새로 '+str(len(changes['created'])))
                        for label,keys in (('종료 점',changes['retired']),('새 점',changes['created'])):
                            for i in range(0,len(keys),3):box.label(text=label+' · '+', '.join(k[-8:] for k in keys[i:i+3]))
                        for ref in r['references']:
                            box.label(text='대지 '+ref['site_id'][-8:]+' · 건물 '+str(len(ref['placements']))+'채')
                            box.label(text=ref['before'][-8:]+' → '+ref['after'][-8:])
                            for pid in ref['placements']:box.label(text='배치 '+pid[-8:]+' · 위치·높이 유지')
                        for xy in r.get('cut_world') or []:box.label(text='분할 월드 XY '+str(tuple(round(v,4) for v in xy)))
                        for yard in r.get('yard_changes',[]):
                            from building_creator.ui.panels.parcel_layout import wrap
                            wrap(box,'마당 '+yard['yard_id']+' · '+yard['before_parcel_id']+' → '+yard['after_parcel_id'],context.region.width)
                            if yard.get('clipped_captured_surface'):
                                wrap(box,'절단 원본 마당 · '+yard['source_yard_id']+' → 결과 · '+yard['yard_id'],context.region.width)
                                wrap(box,'기존 실측 표면을 절단 · 원래 높이·재질 유지 · 새 지면 생성/재측정 없음',context.region.width)
                                wrap(box,'이전 경계 '+str(yard['before_polygon'])+' → 변경 경계 '+str(yard['after_polygon']),context.region.width)
                            else:wrap(box,'기존 마당 형상·실측 표면·재질·점 ID 유지 · 소속 참조와 접지 의존성만 대응',context.region.width)
                            box.prop(s,'parcel_attachment_details')
                            if s.parcel_attachment_details:
                                wrap(box,'마당 점 ID · '+', '.join(yard['point_ids']),context.region.width)
                                for pair in yard.get('source_point_correspondence',[]):wrap(box,'원본 점 '+str(pair['source_point_id'])+' → '+pair['point_id'],context.region.width)
                        attachments=r.get('attachment_changes')
                        if attachments and attachments.get('shared_correspondence'):
                            from building_creator.ui.panels.parcel_layout import wrap
                            for change in attachments['shared_correspondence']:
                                wrap(box,'공유 담장 하나 유지 · '+change['fence_id'],context.region.width)
                                wrap(box,'공동 대상 · '+', '.join(attachments['explicit_joint_parcel_ids']),context.region.width)
                                for member in change['after_members']:wrap(box,'소속 구간 · '+member['member_id']+' / '+member['parcel_id']+' / '+member['boundary_id'],context.region.width)
                        if attachments and attachments.get('boundary_joins'):
                            from building_creator.ui.panels.parcel_layout import wrap
                            for join in attachments['boundary_joins']:
                                wrap(box,'외곽 담장 절단 접합: '+' / '.join(join['fence_ids']),context.region.width)
                                wrap(box,'양쪽 경계점: '+' / '.join(join['point_ids']),context.region.width)
                        if attachments:
                            from building_creator.ui.panels.parcel_layout import wrap
                            wrap(box,'영향 담장 · '+', '.join(attachments['before_fence_ids'])+' → '+', '.join(attachments['after_fence_ids']),context.region.width)
                            wrap(box,'원본 담장 데이터는 대응 기록에 보관 · 공유 이웃/잠금/직접 부착물은 자동 해제하지 않습니다.',context.region.width)
                            box.prop(s,'parcel_attachment_details')
                            for label,field in (('기존 부품 ID 유지','retained_components'),('제거할 부품','removed_components'),('새 부품','new_components')):
                                wrap(box,label+' · '+str(len(attachments[field]))+'개',context.region.width)
                                if s.parcel_attachment_details:
                                    wrap(box,', '.join(attachments[field]),context.region.width)
                if r['action'] not in ('FRONTAGE','WATER_FRONTAGE'):box.label(text='주황 결과 · 파랑 점선 원본 · 물리 영역 유지')
            row=box.row(align=True)
            apply=row.row(align=True);apply.enabled=not draft['proposal'].get('blocked')
            apply.operator('building_creator.parcel_boundary',text='필지 확정',icon='CHECKMARK').action='APPLY'
            row.operator('building_creator.parcel_boundary',text='필지 취소',icon='X').action='CANCEL'
        box=col.box();box.prop(s,'use_parcel');box.prop(s,'parcel')
        box.label(text='선택 필지 안에 보호 대지 전체가 들어가야 합니다.')
        box.operator('building_creator.preset_browser',text='건물 이미지 선택 · 필지 수동 배치',icon='ASSET_MANAGER').mode='CITY'
        box.operator('building_creator.environment',text='선택한 도시 건물의 대지 연결').action='CONNECT'
        p=e.data.get('parcels',{}).get(s.parcel_selection_id)
        if p:
            box.label(text=p['name']+' · 경계 '+str(len(p['polygon']))+'점')
            from building_creator.core.road_frontage import KEY,SUPPORTED
            front=p.get('extensions',{}).get(KEY,{})
            if front.get('version') in SUPPORTED:
                box.label(text='도로 '+front['road_id'][-8:]+' · 전면 기록 유지')
                box.label(text='진입 '+str(round(front['entry_angle'],2))+'° · Q/E로 수동 회전 가능')
            from building_creator.core.water_frontage import KEY as WATER,VERSION
            value=p.get('extensions',{}).get(WATER,{})
            if value.get('version')==VERSION:
                from building_creator.ui.panels.parcel_layout import wrap
                wrap(box,'수로 전면 · '+value['water_edge_id'],context.region.width)
                wrap(box,'강변 이격 '+str(value['bank_setback'])+'m · 내부 진입만 연결 · Q/E 수동 회전',context.region.width)
            refs=[k for k,v in e.data['sites'].items() if v.get('parcel_id')==s.parcel_selection_id]
            if refs:box.label(text='사용 중: 안전한 분할·병합만 가능 · 대지 '+refs[0][-8:])
        if s.message:
            for line in s.message.split('\n'):self.layout.label(text=line[:100])
