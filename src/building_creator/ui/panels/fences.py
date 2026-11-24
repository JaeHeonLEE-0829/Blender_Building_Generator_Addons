import bpy
from building_creator.blender.display_environment import load_environment, display_panel
from building_creator.ui.panels.parcel_layout import wrap
@display_panel
class BC_PT_fences(bpy.types.Panel):
    bl_label='필지 담장 · 대문';bl_idname='BC_PT_fences';bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='Building Creator';bl_order=-14
    @classmethod
    def poll(cls,c):return load_environment(c.scene) is not None
    def draw(self,c):
        s=c.scene.bc_environment;col=self.layout.column();col.enabled=not s.busy
        col.prop(s,'fence_shared')
        if not s.fence_shared:col.prop(s,'fence_seam_joint')
        keys=('fence_shared_selection','fence_parcel','fence_edge','fence_shared_parcel','fence_shared_edge','fence_action') if s.fence_shared else ('fence_parcel','fence_action','fence_edge')
        for k in keys:col.prop(s,k)
        col.operator('building_creator.fence',text='선택 필지·구간 값 읽기').action='LOAD'
        candidate_box=col.box();candidate_box.label(text='사용자 담장 부품 자산 검사')
        candidate_box.prop(s,'fence_asset_panel');candidate_box.prop(c.scene.bc_settings,'asset_choice',text='등록된 사용자 에셋')
        if not s.fence_shared:candidate_box.prop(s,'fence_seam_asset_pair')
        candidate_box.operator('building_creator.fence',text='선택 코너의 실제 접합값 확인').action='CORNER_INFO'
        from building_creator.operators.fences import _corner_info
        corner=_corner_info.get(c.scene.as_pointer())
        if corner:
            if corner['part_id']!=s.fence_asset_panel_id or corner['document']!=c.scene.get('bc_environment_document'):
                wrap(candidate_box,'코너 또는 문서가 바뀌었습니다. 접합값을 다시 확인하세요.',c.region.width)
            else:
                wrap(candidate_box,'접합 코너 '+corner['part_id'],c.region.width)
                wrap(candidate_box,'들어오는 포트 위치 '+str(corner['incoming_position'])+' · 방향 '+str(corner['incoming_direction']),c.region.width)
                wrap(candidate_box,'나가는 포트 위치 '+str(corner['outgoing_position'])+' · 방향 '+str(corner['outgoing_direction']),c.region.width)
                wrap(candidate_box,'에셋 좌표계 기준입니다. 자산 검사 화면에서 두 연결 포트를 직접 지정하세요.',c.region.width)
        candidate_box.operator('building_creator.fence',text='선택 부품과 공간 계약 검사').action='ASSET_INSPECT'
        from building_creator.operators.fences import _asset_candidates
        candidate=_asset_candidates.get(c.scene.as_pointer())
        if candidate:
            if candidate['part_id']!=s.fence_asset_panel_id or candidate['choice']!=c.scene.bc_settings.asset_choice or candidate['document']!=c.scene.get('bc_environment_document'):
                wrap(candidate_box,'선택 또는 문서가 바뀌었습니다. 다시 검사하세요.',c.region.width)
            else:
                wrap(candidate_box,'기존 부품 '+candidate['part_id']+' · 자산 '+candidate['choice'],c.region.width)
                wrap(candidate_box,'실제 치수 '+str(candidate['result']['dimensions'])+' · 연결 포트 '+str(candidate['result']['port_ids']),c.region.width)
        candidate_box.operator('building_creator.fence',text='검사한 부품 교체 미리보기').action='ASSET_PREVIEW'
        candidate_box.operator('building_creator.fence',text='기본 부품으로 복구 미리보기').action='ASSET_RESET_PREVIEW'
        candidate_box.prop(s,'fence_asset_history')
        candidate_box.operator('building_creator.fence',text='선택한 이전 자산 복구 미리보기').action='ASSET_HISTORY_PREVIEW'
        candidate_box.operator('building_creator.fence_export_assets',text='선택 담장의 사용자 자산 보관 파일 내보내기')
        wrap(candidate_box,'복원 작업을 선택하면 보존 담장의 자산을 내보냅니다. 기존 파일은 덮어쓰지 않습니다.',c.region.width)
        candidate_box.prop(s,'fence_archive_path')
        candidate_box.prop(s,'fence_archive_other')
        if s.fence_archive_other:
            candidate_box.operator('building_creator.fence',text='보관 원본 부품 목록 읽기').action='ARCHIVE_LIST'
            candidate_box.prop(s,'fence_archive_source')
        candidate_box.operator('building_creator.fence',text='보관 파일 및 선택 부품 검사').action='ARCHIVE_INSPECT'
        from building_creator.operators.fences import _archive_candidates
        archive=_archive_candidates.get(c.scene.as_pointer())
        if archive:
            target=load_environment(c.scene).data.get('fences',{}).get(s.fence_shared_id) if s.fence_shared else next((f for f in load_environment(c.scene).data.get('fences',{}).values() if f.get('parcel_id')==s.fence_parcel_id and not f.get('shared')),None)
            source_part=s.fence_archive_source_part if s.fence_archive_other else s.fence_asset_panel_id
            stale=(archive['document']!=c.scene.get('bc_environment_document') or archive['path']!=s.fence_archive_path or not target or archive['fence_id']!=target['fence_id'] or archive['part_id']!=s.fence_asset_panel_id or archive['source_part_id']!=source_part or archive['allow_other']!=s.fence_archive_other)
            if stale:wrap(candidate_box,'원본 또는 대상 선택이 바뀌었습니다. 보관 파일을 다시 검사하세요.',c.region.width)
            else:
                wrap(candidate_box,'보관 원본 · '+str(archive['source'])+' · 부품 '+archive['source_part_id'],c.region.width)
                wrap(candidate_box,'적용 대상 · '+str(archive['target'])+' · 부품 '+archive['part_id'],c.region.width)
        candidate_box.prop(s,'fence_archive_asset')
        candidate_box.operator('building_creator.fence',text='선택한 보관 자산 복원 미리보기').action='ARCHIVE_PREVIEW'
        wrap(candidate_box,'다른 부품 사용은 명시적 선택 · 기존 자산 이력과 양쪽 공유 권한 유지',c.region.width)
        wrap(candidate_box,'패널은 경사 추종/계단식 · 기둥·마감·코너는 평지 · 원본 자산 유지',c.region.width)
        if s.fence_action=='RESTORE':col.prop(s,'fence_retired')
        if s.fence_shared:
            e=load_environment(c.scene);selected=e.data.get('fences',{}).get(s.fence_shared_id) if e else None
            if e and s.fence_action=='RESTORE':
                from building_creator.core.fence_archive import KEY
                parcel=e.data.get('parcels',{}).get(s.fence_parcel_id,{});v=e.data.get('villages',{}).get(parcel.get('owner_id'),{});selected=v.get('extensions',{}).get(KEY,{}).get('fences',{}).get(s.fence_retired_id)
            if selected:
                import json
                chosen=json.loads(s.fence_shared_confirm_ids);box=col.box();wrap(box,'모든 소속 필지를 명시적으로 확인 · 물리 담장 하나를 함께 편집',c.region.width)
                for pid in sorted({m['parcel_id'] for m in selected['shared']['members']}|set(chosen)):
                    op=box.operator('building_creator.fence_joint_confirm',text=e.data['parcels'].get(pid,{}).get('name','끊어진 필지')+' · '+pid[-8:],icon='CHECKBOX_HLT' if pid in chosen else 'CHECKBOX_DEHLT');op.parcel_id=pid
                    wrap(box,pid,c.region.width)
                box.operator('building_creator.fence_joint_confirm',text='공동 확인 비우기').clear_all=True
        if (s.fence_seam_joint or s.fence_seam_asset_pair) and not s.fence_shared:
            import json
            from building_creator.application.commands.fence_seam_edit import targets
            e=load_environment(c.scene);box=col.box();wrap(box,'절단 접합의 모든 대상 필지를 명시적으로 확인',c.region.width)
            try:
                if s.fence_seam_asset_pair:
                    from building_creator.core.fence_asset_seams import pair
                    f=next((v for v in e.data['fences'].values() if v['parcel_id']==s.fence_parcel_id and not v.get('shared')),None)
                    if f is None:raise ValueError('접합 담장을 선택하세요.')
                    selected={(f['fence_id'],p['edge_id']) for f,p in pair(e.data,f['fence_id'],s.fence_asset_panel_id)}
                else:selected=targets(e.data,s.fence_parcel_id,s.fence_edge)
                chosen=json.loads(s.fence_shared_confirm_ids)
                pids={e.data['fences'][fid]['parcel_id'] for fid,_ in selected}
                for pid in sorted(pids|set(chosen)):
                    op=box.operator('building_creator.fence_joint_confirm',text=e.data['parcels'].get(pid,{}).get('name','끊어진 필지')+' · '+pid[-8:],icon='CHECKBOX_HLT' if pid in chosen else 'CHECKBOX_DEHLT');op.parcel_id=pid
                    wrap(box,pid,c.region.width)
                box.operator('building_creator.fence_joint_confirm',text='공동 확인 비우기').clear_all=True
            except (ValueError,KeyError,TypeError) as exc:wrap(box,str(exc),c.region.width)
        if s.fence_action not in ('REMOVE','RESTORE'):
            if not s.fence_shared:
                if s.fence_action=='EDIT':col.prop(s,'fence_scope')
                if not s.fence_seam_joint:col.prop(s,'fence_joint_style',text='전체 경계 이음' if s.fence_action=='CREATE' else '패널 이음')
            for k in ('fence_kit','fence_material'):col.prop(s,k)
            row=col.row();row.prop(s,'fence_height');row.prop(s,'fence_shared_inset' if s.fence_shared else 'fence_inset')
            col.prop(s,'fence_mode');col.prop(s,'fence_omitted');col.prop(s,'fence_gate')
            if not s.fence_shared and s.fence_gate in ('SWING','SLIDE'):
                col.prop(s,'fence_site');row=col.row();row.prop(s,'fence_gate_width');row.prop(s,'fence_gate_position');col.prop(s,'fence_opened')
        col.operator('building_creator.fence',text='담장·대문 미리보기',icon='HIDE_OFF').action='PREVIEW'
        from building_creator.operators.fences import _drafts
        p=_drafts.get(c.scene.as_pointer())
        if p:
            row=col.row(align=True);button=row.row();button.enabled=not p['blocked'];button.operator('building_creator.fence',text='담장 확정',icon='CHECKMARK').action='APPLY';row.operator('building_creator.fence',text='미리보기 취소',icon='X').action='CANCEL'
            r=p['report'];box=col.box();wrap(box,('차단' if p['blocked'] else '확정 가능')+' · '+r['fence_id'],c.region.width)
            if r.get('retained_fence_id'):wrap(box,'제거할 담장·사용자 자산과 이력은 소유 마을에 보존됩니다: '+r['retained_fence_id'],c.region.width)
            wrap(box,'필지 '+r['parcel_id']+' · '+str(len(r['parts']))+' 부품 · 원본 파랑/결과 주황/차단 빨강',c.region.width)
            if r['action'] in ('REPLACE_PANEL','RESET_PANEL'):
                wrap(box,'대상 부품 '+r['part_id']+' · 이전 사용자 자산은 담장 이력에 보존',c.region.width)
                part=next((x for x in r['parts'] if x['part_id']==r['part_id']),None)
                if part and part.get('clearance_polygon'):wrap(box,'대문 전체 움직임·진입 보호 범위 · '+str(part['clearance_polygon']),c.region.width)
            for eid in r['edge_ids']:wrap(box,'영향 경계 '+eid,c.region.width)
            if r.get('joint_changes'):
                from building_creator.blender.property_groups.fences import JOINT_LABELS
                for eid,(before,after) in r['joint_changes'].items():
                    wrap(box,'패널 이음 '+eid+' · '+JOINT_LABELS[before]+' → '+JOINT_LABELS[after],c.region.width)
            for fid in r.get('fence_ids',[]):wrap(box,'공동 변경 담장 '+fid,c.region.width)
            for pid in r.get('asset_part_ids',[]):wrap(box,'같은 원본 자산 적용 · 접합 마감 '+pid,c.region.width)
            if r.get('shared'):
                for m in r['members']:wrap(box,'공동 대상 '+m['parcel_id']+' · '+m['boundary_id']+' · '+str(m['points']),c.region.width)
                for part in r['parts']:wrap(box,'변경 부품 '+part['role']+' · '+part['part_id'],c.region.width)
                for related in r['related']:wrap(box,('공동 변경 ' if related['changed'] else '보존 ')+'담장·부착물 '+str(related),c.region.width)
            if r['after'] and r['after'].get('gate'):wrap(box,'대문 '+str(r['after']['gate']),c.region.width)
            for ref in r['references']:wrap(box,'보존 참조 '+str(ref),c.region.width)
            for reason in r['reasons']:wrap(box,reason,c.region.width)
        wrap(col,('공유: 신규는 일치하는 두 경계 · 재편집된 담장은 모든 소속 확인 · 같은 소유자/프레임/구역/지면 · 공유 대문 차단' if s.fence_shared else '공유 구간은 공유 경계 공동 편집을 사용하거나 생략')+' · 패널 0.3–2.4m / 추종 15% / 계단 0.25m · 기존 진입로 2.1m 보호',c.region.width)
        if s.message:wrap(col,s.message,c.region.width)
