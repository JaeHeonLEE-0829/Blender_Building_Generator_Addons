import bpy
from building_creator.blender.display_environment import load_environment, display_panel
from building_creator.ui.panels.parcel_layout import wrap
@display_panel
class BC_PT_parcel_movement(bpy.types.Panel):
    bl_label='필지 이동 · 진입 편집';bl_idname='BC_PT_parcel_movement';bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='Building Creator';bl_order=-15
    @classmethod
    def poll(cls,c):return load_environment(c.scene) is not None
    def draw(self,c):
        s=c.scene.bc_environment;col=self.layout.column();col.enabled=not s.busy
        col.prop(s,'move_mode');col.prop(s,'move_placement' if s.move_mode=='HOUSE' else 'move_parcel')
        col.operator('building_creator.parcel_movement',text='뷰포트 선택 건물·필지 읽기').action='LOAD'
        if s.move_mode=='GROUP':
            import json
            row=col.row();row.operator('building_creator.parcel_movement',text='필지 추가').action='GROUP_ADD';row.operator('building_creator.parcel_movement',text='필지 제외').action='GROUP_REMOVE';row.operator('building_creator.parcel_movement',text='목록 비우기').action='GROUP_CLEAR'
            e=load_environment(c.scene)
            for pid in json.loads(s.move_group_ids):wrap(col,'공동 대상 · '+e.data['parcels'].get(pid,{}).get('name','끊어진 필지')+' · '+pid,c.region.width)
        if s.move_mode=='ACCESS':
            for field in ('reconnect_site','access_action','access_index'):col.prop(s,field)
            col.operator('building_creator.parcel_movement',text='선택한 기존 점의 XYZ 읽기').action='LOAD_ACCESS'
            if s.access_action!='DELETE':col.prop(s,'access_position')
            wrap(col,'도로→대문 구간과 마지막 건물 출입 두 점 고정 · 통과 폭 2.1m · 종단 경사 15% 이하',c.region.width)
        elif s.move_mode=='ACCESS_SURFACE':
            for field in ('reconnect_site','reconnect_gate'):col.prop(s,field)
            col.operator('building_creator.parcel_movement',text='기존 차량 포장 값 읽기').action='LOAD_ACCESS_SURFACE'
            col.prop(s,'access_surface_action')
            for field in ('access_vehicle_width','access_vehicle_end','access_vehicle_transition'):col.prop(s,field)
            if s.access_surface_action=='SET':
                wrap(col,'고정 Asset · 8×2.5×3.6m 서비스 설계 차량 · 측면/상부 여유 포함 BOX 8.6×3.1×4m',c.region.width)
                col.prop(s,'access_entry_radius');col.prop(s,'access_entry_arrival')
                wrap(col,'회전 포장은3.2m 이상 · 양쪽 구조 가장자리5cm 이상 · 차량 앞면은 기존 포장 끝에서10cm 이전에 정지',c.region.width)
            wrap(col,'공단 · 기존 직선/보도 없는 도로 → 대문 → 지정 끝점. 도로 접합 높이만 전환하고 마지막 출입 두 점·대문 높이 고정. 기존 수동 경로는 덮어쓰지 않습니다.',c.region.width)
            wrap(col,'포장 폭 3.1–3.7m · 양쪽 통과 여유 각 0.15m · 차량 주행/회차 경로 검증은 별도입니다.',c.region.width)
            if s.access_surface_action!='KEEP':wrap(col,'기존 수평 직선 도로에서 직교 진입 · 연속 회전 외곽/실제 앞치마 · 대문 이후 회차/하역 연결과 차량 동역학은 후속입니다.',c.region.width)
        elif s.move_mode=='RECONNECT':
            col.operator('building_creator.parcel_movement',text='기존 도로·진입 연결 값 읽기').action='LOAD_CONNECTION'
            for field in ('reconnect_road','reconnect_segment','reconnect_site','reconnect_gate','reconnect_along'):col.prop(s,field)
            wrap(col,'곡선 구간의 접속 위치는 실제 분할 중심선의 누적 거리입니다.',c.region.width)
        else:col.prop(s,'move_delta');col.prop(s,'move_follow')
        col.operator('building_creator.parcel_movement',text='진입 편집 미리보기' if s.move_mode in ('ACCESS','ACCESS_SURFACE') else '이동 미리보기').action='PREVIEW'
        from building_creator.operators.parcel_movement import _drafts
        p=_drafts.get(c.scene.as_pointer())
        if p:
            row=col.row();button=row.row();button.enabled=not p['blocked'];button.operator('building_creator.parcel_movement',text='이동 확정').action='APPLY';row.operator('building_creator.parcel_movement',text='이동 취소').action='CANCEL'
            r=p['report'];box=col.box();wrap(box,'차단' if p['blocked'] else '확정 가능',c.region.width)
            if r.get('surface_after'):
                value=r['surface_after'];wrap(box,'명시 차량 포장 '+str(value['width'])+'m · 끝점 '+value['end_point_id']+' · 대문 '+value['gate_id'],c.region.width)
                wrap(box,'도로 접합 XYZ · '+str(r['road_anchor_before'])+' → '+str(r['road_anchor_after'])+' · 근접 지형 변경/보호 접지 재검증',c.region.width)
            if r.get('entry_after'):wrap(box,'명시 회전 · '+r['entry_after']['arrival']+' · 반경 '+str(r['entry_after']['radius'])+'m · '+str(r['entry_after']['asset_binding']['asset_id']),c.region.width)
            elif r.get('entry_before'):wrap(box,'회전·앞치마만 제거 · 기존 직선 포장과 점·대문 유지',c.region.width)
            if r.get('entry_surface'):
                e=load_environment(c.scene);f=e.data['frames'][r['before']['sites'][r['site_ids'][0]]['frame_id']]
                from building_creator.core.frames import point
                wrap(box,'후륜 축 정지 한계(월드XY) · '+str(point(f,r['entry_surface']['rear_stop'])[:2])+' · 앞면은 폭넓은 포장 끝10cm 전',c.region.width)
            if r.get('parcel_ids'):wrap(box,'명시적 이동 필지 · '+str(r['parcel_ids']),c.region.width)
            if r.get('fixed_placement_ids'):wrap(box,'위치·형상 유지 건물 · '+str(r['fixed_placement_ids']),c.region.width)
            if r.get('point_change'):
                item=r['point_change'];wrap(box,'변경 점 · '+item['point_id'],c.region.width);wrap(box,'월드 XYZ · '+str(item['before'])+' → '+str(item['after']),c.region.width)
            if s.move_mode=='ACCESS':box.prop(s,'layout_details',text='전체 점·담장·경로 상세')
            keys=[('immutable_prefix_point_ids','도로·대문 구간 유지 점'),('immutable_building_point_ids','건물 출입 유지 점')]
            if s.move_mode!='ACCESS' or s.layout_details:keys.extend([('point_ids_before','이전 경로 점 ID'),('point_ids_after','변경 경로 점 ID')])
            for key,label in keys:
                if r.get(key):wrap(box,label+' · '+str(r[key]),c.region.width)
            for yard in r.get('yards',[]):wrap(box,('함께 이동할 마당 · ' if yard['moved'] else '고정·접지 재검증 마당 · ')+yard['parcel_id']+' / '+yard['yard_id'],c.region.width)
            for relation in r.get('shared_relations',[]):wrap(box,'공동 담장·양쪽 경계/부품 · '+str(relation),c.region.width)
            if r.get('new_front'):
                for key,label in (('old_front','이전 도로·진입 참조'),('new_front','새 도로·진입 참조')):wrap(box,label+' · '+str(r[key]),c.region.width)
            for k,label in [('parcel_id','필지'),('placement_ids','이동 건물'),('site_ids','이동 접지·내부 진입'),('fence_ids','전체 이동/집만 유지 담장'),('revalidated_fences','형상 유지·접지 재검증 담장'),('road_ids','유지 도로')]:wrap(box,label+' · '+str(r.get(k,[])),c.region.width)
            for fid,f in r['before'].get('fences',{}).items():wrap(box,'담장/대문 보존 '+fid+' · '+(str(list(f['edges']))+' · ' if s.move_mode!='ACCESS' or s.layout_details else '')+str(f.get('gate',{}).get('gate_id')),c.region.width)
            for sid,site in r['before'].get('sites',{}).items():
                after=r['after'].get('sites',{}).get(sid,{})
                if s.move_mode!='ACCESS' or s.layout_details:wrap(box,'진입로 '+sid+' · '+str(site.get('access'))+' → '+str(after.get('access')),c.region.width)
            for value in r['fixed']:wrap(box,'유지 · '+value,c.region.width)
            for reason in r['reasons']:wrap(box,reason,c.region.width)
        wrap(col,'평행 이동 · 보호 높이 유지 · 공유 담장 한쪽 이동/수동 진입로/적용 지형 이동은 명시적 차단',c.region.width)
        if s.message:wrap(col,s.message,c.region.width)
