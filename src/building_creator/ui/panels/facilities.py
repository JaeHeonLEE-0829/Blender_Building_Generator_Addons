import bpy
from building_creator.blender.display_environment import load_environment, display_panel
from building_creator.ui.panels.parcel_layout import wrap
@display_panel
class BC_PT_facilities(bpy.types.Panel):
    bl_label='생활시설 · 지면/보도/도로변';bl_idname='BC_PT_facilities';bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='Building Creator';bl_order=-14
    @classmethod
    def poll(cls,c):return c.region and c.region.type=='UI' and load_environment(c.scene) is not None
    def draw(self,c):
        from building_creator.operators.facilities import _drafts,_asset_candidates
        from building_creator.assets.living import PROFILES
        s=c.scene.bc_environment;col=self.layout.column();col.enabled=not s.busy and not load_environment(c.scene).read_only
        col.prop(s,'facility_action');col.prop(s,'facility_region')
        if s.facility_action=='RESTORE':
            col.prop(s,'facility_retired')
            wrap(col,'원래 참조와 실제 충돌을 확인합니다. 가져온 마을은 저장된 가져오기 ID 대응만 사용하며 불명확한 기록은 차단합니다.',c.region.width)
        elif s.facility_action!='CREATE':
            col.prop(s,'facility_selection');col.operator('building_creator.facility_edit',text='선택한 기존 시설 값 읽기').action='LOAD'
            item=load_environment(c.scene).data.get('facilities',{}).get(s.facility_selection_id,{})
            if item.get('asset_kind')=='BENCH' or item.get('asset_kind','').startswith(('SIGN_','POLE_')):
                from building_creator.assets.living import CURRENT
                col.label(text='자산 버전 · '+item['asset_binding']['asset_version'])
                if s.facility_action=='MOVE' and not item.get('asset_copy') and item['asset_binding']['asset_version']!=CURRENT[item['asset_kind']]:col.prop(s,'facility_upgrade_asset')
            if s.facility_action=='REPLACE':
                box=col.box();box.prop(s,'facility_asset_source')
                if s.facility_asset_source=='HISTORY':
                    box.prop(s,'facility_history')
                    wrap(box,'이 시설에 보존된 이전 자산만 복원합니다. 현재 자산은 이력에 유지하며 아래 미리보기에서 충돌을 검사합니다.',c.region.width)
                elif s.facility_asset_source=='ARCHIVE':
                    from building_creator.operators.facilities import _archive_candidates
                    box.prop(s,'facility_archive_path');box.prop(s,'facility_archive_other');box.operator('building_creator.facility_edit',text='시설 보관 파일 검사').action='ARCHIVE_INSPECT';box.prop(s,'facility_archive')
                    archive=_archive_candidates.get(c.scene.as_pointer())
                    if archive:
                        if archive['facility_id']!=s.facility_selection_id or archive['document']!=c.scene.get('bc_environment_document'):wrap(box,'대상 또는 문서가 바뀌었습니다. 파일을 다시 검사하세요.',c.region.width)
                        else:
                            wrap(box,'보관 원본 · '+str(archive['source']),c.region.width)
                            wrap(box,'적용 대상 · '+str(archive['target']),c.region.width)
                    wrap(box,'선택한 자산만 복사합니다. 현재 자산과 보관 파일을 보존하고 충돌을 검사합니다.',c.region.width)
                else:
                    box.prop(c.scene.bc_settings,'asset_choice',text='등록된 사용자 에셋')
                    box.operator('building_creator.facility_edit',text='시설 자산 공간 계약 검사').action='ASSET_INSPECT'
                candidate=_asset_candidates.get(c.scene.as_pointer()) if s.facility_asset_source=='REGISTRY' else None
                if candidate:
                    stale=(candidate['facility_id']!=s.facility_selection_id or candidate['choice']!=c.scene.bc_settings.asset_choice or candidate['document']!=c.scene.get('bc_environment_document'))
                    if stale:wrap(box,'선택 또는 문서가 바뀌었습니다. 다시 검사하세요.',c.region.width)
                    else:
                        result=candidate['result'];wrap(box,'시설 '+candidate['facility_id']+' · 에셋 '+candidate['choice'],c.region.width)
                        wrap(box,'실제 치수 XYZ '+str(result['dimensions'])+' · 보호 여유 '+str(len(result['clearance']))+'개',c.region.width)
                        if result.get('sign_art'):wrap(box,'자산의 명시적 표기 · '+str(result['sign_art']),c.region.width)
                        wrap(box,'공간 계약 검사 · 아래 시설 변경 미리보기에서 지면·충돌을 확인하세요. 원본 변경도 확정 직전 다시 검사합니다.',c.region.width)
        if s.facility_action=='CREATE':
            col.prop(s,'facility_kind');col.label(text='고정 W/D/H (m): '+str(PROFILES[s.facility_kind]['dimensions']))
        else:
            col.operator('building_creator.facility_export_assets',text='선택 시설 자산 기록 내보내기')
        if s.facility_action not in ('REMOVE','RESTORE'):
            col.prop(s,'facility_mount_mode')
            if s.facility_mount_mode in ('SIDEWALK','ROADSIDE'):
                for field in ('facility_road','facility_segment','facility_surface_side','facility_surface_station','facility_surface_inset','facility_surface_facing'):col.prop(s,field)
                wrap(col,'선택 구간의 실제 보도 위 받침 · 시설/사용 여유 전체가 보도 안에 있어야 함 · 도로 변경 시 자동 재연결 없음' if s.facility_mount_mode=='SIDEWALK' else '보도 없는 단일 직선 도로 · 차도 밖 8m 이내 · 기존 실제 지면 위 받침 · 도로 변경 시 명시적 재연결',c.region.width)
            else:col.prop(s,'facility_position');col.prop(s,'facility_yaw')
        if s.facility_action not in ('REMOVE','RESTORE') and s.facility_kind=='STREETLIGHT':
            col.prop(s,'facility_light_enabled');col.prop(s,'facility_light_energy');col.prop(s,'facility_light_color')
            wrap(col,'실제 AREA 광원 · 전원 연결망은 별도 기능',c.region.width)
        if s.facility_action not in ('REMOVE','RESTORE') and s.facility_kind.startswith('SIGN_'):
            col.prop(s,'facility_sign_rule');col.prop(s,'facility_sign_travel')
            if s.facility_kind=='SIGN_SPEED':col.prop(s,'facility_sign_speed')
            col.prop(s,'facility_sign_junction')
            if s.facility_kind=='SIGN_SPEED':wrap(col,'도로 전용 속도 표지는 대상 교차로를 선택 없음으로 명시 · 기존 참조를 자동 해제하지 않음',c.region.width)
            if s.facility_kind=='SIGN_CROSSING':col.prop(s,'facility_sign_crossing')
            if s.facility_kind=='SIGN_DIRECTION':col.prop(s,'facility_sign_exit_road');col.prop(s,'facility_sign_arrow')
            wrap(col,'지정 도로의 보도/도로변 연결과 적용 방향 필수 · 교차로 대상은 진행 방향 1–60m 앞 · 다른 도로·출구를 추측하지 않음',c.region.width)
        wrap(col,'지면 위 얕은 받침 · 바닥 높이 차 2cm 이하 · 전면 사용/정비 여유 보호 · 기존 지형·건물·식생 유지',c.region.width)
        col.operator('building_creator.facility_edit',text='시설 변경 미리보기').action='PREVIEW'
        draft=_drafts.get(c.scene.as_pointer())
        if draft:
            q=draft['proposal'];r=q['report'];row=col.row();apply=row.row();apply.enabled=not q['blocked'];apply.operator('building_creator.facility_edit',text='시설 확정').action='APPLY';row.operator('building_creator.facility_edit',text='시설 취소').action='CANCEL'
            box=col.box();wrap(box,'차단' if q['blocked'] else '확정 가능',c.region.width);wrap(box,'생활시설 · '+r['facility_id'],c.region.width);wrap(box,'구역 · '+r['region_id'],c.region.width)
            if r.get('archived_facility_id') and r['archived_facility_id']!=r['facility_id']:
                wrap(box,'보존 원본 ID · '+r['archived_facility_id']+' → 가져온 시설 ID · '+r['facility_id'],c.region.width)
            if r.get('retained_asset_facility_id'):
                wrap(box,'복사 자산과 교체 이력을 이 마을의 삭제 기록에 보존 · '+r['retained_asset_facility_id'],c.region.width)
                wrap(box,'복구는 보존 시설 복구에서 명시적으로 선택 · 기록이 남은 동안 마을 삭제 차단',c.region.width)
            for label,v in [('이전',r['before']),('변경',r['after'])]:
                if v:wrap(box,label+' · '+PROFILES[v['asset_kind']]['name']+' · 자산 '+v['asset_binding']['asset_version']+' · 로컬 XYZ '+str(v['position'])+' · 회전 '+str(v['yaw']),c.region.width)
            if r['action']=='REPLACE' and r['before'] and r['before'].get('asset_copy'):
                old=r['before']['asset_binding'];wrap(box,'이전 복사 자산 보존 · '+old['asset_id']+' @ '+old['asset_version']+' · 시설의 자산 이력에 저장',c.region.width)
            if r['after'] and r['after']['asset_kind']=='STREETLIGHT':wrap(box,'광원 · '+str(r['after']['lighting']),c.region.width)
            for label,value in [('이전 표지',r['before']),('변경 표지',r['after'])]:
                if value and 'road_sign' in value:wrap(box,label+' · '+str(value['road_sign']),c.region.width)
            for label,v in [('이전 표면',r['before']),('변경 표면',r['after'])]:
                if v:wrap(box,label+' · '+str(v.get('surface_binding','기존 지면')),c.region.width)
            for rid in r.get('surface_hosts',[]):wrap(box,'보존할 도로 · '+rid,c.region.width)
            for reason in r['reasons']:wrap(box,reason,c.region.width)
            wrap(box,'유지 · '+', '.join(r['fixed']),c.region.width)
        if s.message:wrap(col,s.message,c.region.width)
