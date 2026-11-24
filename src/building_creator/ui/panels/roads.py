import bpy
from building_creator.blender.display_environment import load_environment, display_panel
from building_creator.ui.panels.parcel_layout import wrap

@display_panel
class BC_PT_roads(bpy.types.Panel):
    bl_label='도로 작성 · 점·폭·종단 높이';bl_idname='BC_PT_roads';bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='Building Creator';bl_order=-12
    @classmethod
    def poll(cls,context):return load_environment(context.scene) is not None
    def draw(self,context):
        s=context.scene.bc_environment;col=self.layout.column();col.enabled=not s.busy
        col.prop(s,'road_action')
        if s.road_action not in ('UNJOIN','RESTORE'):col.prop(s,'road_region')
        if s.road_action not in ('CREATE','RESTORE'):col.prop(s,'road_selection')
        if s.road_action=='RESTORE':
            col.prop(s,'road_retired_connection')
            wrap(col,'보관된 양 끝 도로·마을·지면과 원래 연결 ID가 그대로 안전할 때만 복구합니다. 다른 마을은 이동하지 않습니다.',context.region.width)
        if s.road_action in ('MOVE','GRADE','DELETE','JOIN'):col.prop(s,'road_point')
        if s.road_action=='JOIN':
            col.prop(s,'road_connect_target');col.prop(s,'road_connect_point')
            wrap(col,'장면 소유 구역과 서로 다른 두 마을의 끝점을 명시하세요. 같은 실제 지면·정렬된 직선·일치하는 폭/도색·10% 이하 종단만 지원합니다. 기존 도로는 이동하지 않습니다.',context.region.width)
        if s.road_action in ('CURVE','LINEARIZE'):col.prop(s,'road_segment')
        if s.road_action=='ADD':
            col.prop(s,'road_insertion')
            if s.road_insertion=='SEGMENT':col.prop(s,'road_segment')
        if s.road_action not in ('CREATE','RESTORE'):col.operator('building_creator.road_edit',text='선택 점·현재 폭 읽기').action='LOAD'
        if s.road_action in ('MOVE','GRADE','ADD','CREATE'):
            col.prop(s,'road_position');col.operator('building_creator.road_edit',text='3D 커서 위치 읽기').action='CURSOR'
        if s.road_action=='CREATE':
            col.prop(s,'road_end_position');col.operator('building_creator.road_edit',text='새 도로 끝에 3D 커서 위치 읽기').action='CURSOR_END'
            col.prop(s,'road_connection')
            if s.road_connection!='NONE':
                col.prop(s,'road_connect_target');col.prop(s,'road_connect_segment');col.prop(s,'road_connect_height')
            wrap(col,'새 도로와 명시한 교차부를 한 번에 생성 · 기존 필지·대지·건물·식생 유지. 가까운 도로를 추측하지 않습니다.',context.region.width)
        if s.road_action in ('DIMENSIONS','CREATE','LANES'):col.prop(s,'road_edit_width');col.prop(s,'road_edit_sidewalk')
        if s.road_action=='CURVE':
            col.prop(s,'road_handle_start');col.prop(s,'road_handle_end')
            wrap(col,'기존 구간의 자유 큐빅 핸들 · 진행 1–99% 순서 · 종단 10% 이하 · 실제 형상 오차 5mm 이하. 교차로 접근·기존 필지 전면 구간은 직선 유지.',context.region.width)
        if s.road_action=='LANES':
            col.prop(s,'road_lane_count');col.prop(s,'road_lane_forward');col.prop(s,'road_lane_side')
            wrap(col,f'차로당 {s.road_edit_width/s.road_lane_count:g}m · 허용 1.8–5m · 전체 폭은 자동 확대하지 않습니다.',context.region.width)
            wrap(col,'같은 방향 구분선 흰색 · 반대 방향 분리선 노랑 · 연결 도로의 폭은 교차로 도구에서 먼저 공동 편집',context.region.width)
        wrap(col,'직선·다중 선분 · 기존 참조/보호 높이 유지 · 연결 도로는 교차로 패널에서 공동 편집',context.region.width)
        col.operator('building_creator.road_edit',text='도로 변경 미리보기',icon='HIDE_OFF').action='PREVIEW'
        from building_creator.operators.roads import _drafts
        p=_drafts.get(context.scene.as_pointer())
        if p:
            row=col.row(align=True);apply=row.row();apply.enabled=not p['blocked'];apply.operator('building_creator.road_edit',text='도로 편집 확정',icon='CHECKMARK').action='APPLY';row.operator('building_creator.road_edit',text='도로 취소',icon='X').action='CANCEL'
            r=p['report'];box=col.box();wrap(box,('차단' if p['blocked'] else '확정 가능')+' · '+r['road_id'],context.region.width)
            if r.get('connection_id'):
                wrap(box,('명시적 해제 · ' if r['action']=='UNJOIN' else '장면 소유 연결 · ')+r['connection_id'],context.region.width)
                wrap(box,'영향 도로 · '+', '.join(r['affected_road_ids']),context.region.width)
                wrap(box,'영향 마을 · '+', '.join(r['village_ids']),context.region.width)
                wrap(box,'선택한 두 기존 도로는 좌표·폭·도색 유지. 접합 끝마감만 '+('복원합니다.' if r['action']=='UNJOIN' else '열어 실제로 연결합니다.'),context.region.width)
                for item in r.get('link_evidence_changes',[]):wrap(box,'공유 지면 검증 기록 갱신 · '+item['ground_id']+' · 연결 대상 유지 '+item['target_ground_id'],context.region.width)
            a,b=r['before'],r['after']
            if a is None:wrap(box,f"신규 도로 · 점 {len(b['points'])} · 도로 {b['width']:g}m · 한쪽 보도 {b.get('sidewalk',0):g}m",context.region.width)
            else:wrap(box,f"점 {len(a['points'])} → {len(b['points'])} · 도로 {a['width']:g} → {b['width']:g}m · 한쪽 보도 {a.get('sidewalk',0):g} → {b.get('sidewalk',0):g}m",context.region.width)
            for key in ('point_ids_added','point_ids_removed','segment_ids_added','segment_ids_removed'):
                if r[key]:wrap(box,key+' · '+', '.join(r[key]),context.region.width)
            if r.get('junction_id'):
                wrap(box,'동시 생성 교차로 · '+r['junction_id']+' · '+r['kind'],context.region.width)
                wrap(box,'영향 도로망 · '+', '.join(r['road_ids']),context.region.width)
                wrap(box,'영향 교차로 · '+', '.join(r['junction_ids']),context.region.width)
                for rid,after in r['after_roads'].items():
                    if rid in r['new_road_ids']:continue
                    before=r['before_roads'][rid]
                    wrap(box,'기존 도로 유지/접합 · '+rid+' · 점 '+str(len(before['points']))+' → '+str(len(after['points'])),context.region.width)
            if 'lane_after' in r:
                wrap(box,'기존 차로 '+str(r['lane_before'])+' → '+str(r['lane_after'])+' · 차로당 '+str(r['lane_width'])+'m',context.region.width)
                if r.get('retained_junction_ids'):wrap(box,'연결·접합 유지 · '+', '.join(r['retained_junction_ids']),context.region.width)
            if 'curve_after' in r:
                wrap(box,'곡선 대상 구간 · '+r['curve_segment_id']+' · 실제 분할 '+str(r['realized_curve_steps']),context.region.width)
                item=(r['curve_after'] or {}).get('segments',{}).get(r['curve_segment_id'])
                if item:wrap(box,'로컬 핸들 '+str(item['handle_start'])+' / '+str(item['handle_end']),context.region.width)
                else:wrap(box,'명시적 직선화 · 이전 핸들/미지 데이터는 보관 기록 유지',context.region.width)
                if r.get('retained_junction_ids'):wrap(box,'유지할 교차로 · '+', '.join(r['retained_junction_ids']),context.region.width)
            for ref in r['references']:wrap(box,'참조 유지 대상 · '+str(ref),context.region.width)
            for change in r.get('ground_changes',[]):wrap(box,'지면 변경 · '+change['semantic']+' · '+str(change['vertices'])+' 정점',context.region.width)
            for reason in r['reasons']:wrap(box,reason,context.region.width)
        if s.message:wrap(col,s.message,context.region.width)
