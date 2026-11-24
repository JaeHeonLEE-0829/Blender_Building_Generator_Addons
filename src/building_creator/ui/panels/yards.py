import bpy
from building_creator.blender.display_environment import load_environment, display_panel
@display_panel
class BC_PT_yards(bpy.types.Panel):
    bl_label='필지 · 마당 포장'
    bl_idname='BC_PT_yards';bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='Building Creator'
    @classmethod
    def poll(cls,context):return context.region and context.region.type=='UI' and load_environment(context.scene) is not None
    def draw(self,context):
        from building_creator.operators.yards import _drafts
        from building_creator.ui.panels.parcel_layout import wrap
        s=context.scene.bc_environment;env=load_environment(context.scene);col=self.layout.column();col.enabled=not s.busy and not env.read_only
        col.prop(s,'yard_parcel');col.prop(s,'yard_action')
        from building_creator.core.yards import patches
        existing=patches(env.data.get('parcels',{}).get(s.yard_parcel_id,{}).get('yard'))
        if s.yard_action!='CREATE':col.prop(s,'yard_selection')
        wrap(col,'기존 포장 '+str(len(existing))+'개 · 생성은 별도 영역 추가, 편집은 지정 ID만 변경',context.region.width)
        if s.yard_action=='CREATE':col.prop(s,'yard_polygon')
        if s.yard_action in ('MOVE','ADD','DELETE'):col.prop(s,'yard_index')
        if s.yard_action in ('MOVE','ADD'):col.prop(s,'yard_position')
        if s.yard_action in ('CREATE','STYLE'):col.prop(s,'yard_material')
        if s.yard_action=='SERVICE':
            col.operator('building_creator.yard_edit',text='기존 운용 설정 불러오기').action='LOAD'
            col.prop(s,'industrial_site');col.prop(s,'industrial_gate')
            wrap(col,'고정 설계 차량8×2.5×3.6m · 측면30cm/상부40cm 여유 · 실제 마당 경사5% 이하',context.region.width)
            col.prop(s,'industrial_turn_center');col.prop(s,'industrial_turn_radius');col.prop(s,'industrial_loading_center');col.prop(s,'industrial_loading_length');col.prop(s,'industrial_loading_width');col.prop(s,'industrial_loading_yaw')
            wrap(col,'후륜 축 반경과 차량 전체 외접원을 구분합니다. 공간이 작으면 차단하며 차량·마당을 줄이지 않습니다.',context.region.width)
            wrap(col,'현재는 하역·연속 회차 공간 예약과 대문 폭 검사입니다. 도로 진출입 회전·연결 주행 경로는 별도 후속 검증입니다.',context.region.width)
        if s.yard_action in ('LINK_SERVICE','CLEAR_LINK'):
            col.operator('building_creator.yard_edit',text='기존 연결·운용 값 읽기').action='LOAD'
            from building_creator.core.industrial_clearance import KEY as SERVICE_USE
            target=next((v for v in existing if v['yard_id']==s.yard_selection_id),None);use=(target or {}).get('extensions',{}).get(SERVICE_USE)
            if use:wrap(col,'지정 대지 '+use['site_id']+' / 대문 '+use['gate_id']+' / 마당 '+s.yard_selection_id,context.region.width)
            wrap(col,'선택 마당의 기존 서비스 대지·대문·회차·하역 위치를 유지합니다. 다른 경로·위치를 자동 탐색하지 않습니다.',context.region.width)
            if s.yard_action=='LINK_SERVICE':
                col.prop(s,'service_entry_side');col.prop(s,'service_entry_radius');col.prop(s,'service_loading_motion');col.prop(s,'service_loading_side');col.prop(s,'service_loading_radius');col.prop(s,'service_margin')
                wrap(col,'하역 좌/우는 후륜 궤적의 진행 방향 기준입니다. 후진은 회차 접점에서 차체 자세를 유지한 채 정지·변속한 다음 진행합니다. 기존 하역 위치·자세는 유지합니다.',context.region.width)
            wrap(col,'연속 BOX·실제 포장/접지·8% 경사·4m 상부 여유. 실제 차량 동역학을 대신하지 않습니다.',context.region.width)
        wrap(col,'지면을 변형하지 않는 경사 20% 이하 포장 · 보호 대지·진입로·담장·식생 유지',context.region.width)
        col.operator('building_creator.yard_edit',text='마당 변경 미리보기').action='PREVIEW'
        draft=_drafts.get(context.scene.as_pointer())
        if draft:
            r=draft['proposal']['report'];box=col.box();wrap(box,'필지 '+r['parcel_id']+' · 마당 '+r['yard_id'],context.region.width)
            box.label(text='경계 점 '+str(len((r['before'] or {}).get('polygon',[])))+' → '+str(len((r['after'] or {}).get('polygon',[]))))
            wrap(box,'재질 · '+str((r['before'] or {}).get('material','없음'))+' → '+str((r['after'] or {}).get('material','없음')),context.region.width)
            from building_creator.core.industrial_clearance import KEY,zones
            for label,yard in (('이전',r['before']),('결과',r['after'])):
                use=(yard or {}).get('extensions',{}).get(KEY)
                if use:
                    result=zones(use)
                    wrap(box,label+' · 운용 대지 '+use['site_id']+' / 대문 '+use['gate_id'],context.region.width)
                    wrap(box,label+' · 후륜 축 '+str(use['turn_radius'])+'m / 실제 전체 여유 반경 '+format(result['outer_radius'],'.3f')+'m / 상부 '+str(result['height'])+'m',context.region.width)
                    wrap(box,label+' · 로컬 회차 '+str(use['turn_center'])+' / 하역 '+str(use['loading_center'])+' · '+str(use['loading_length'])+'×'+str(use['loading_width'])+'m',context.region.width)
                    wrap(box,label+' · 차량 Asset '+use['asset_binding']['asset_id'],context.region.width)
                    from building_creator.core.industrial_service import record
                    connection=record(use)
                    if connection:wrap(box,label+' · 서비스 연결 '+str({k:connection[k] for k in ('entry_side','entry_radius','loading_side','loading_radius','margin')}),context.region.width)
                    if connection and connection['version']=='1.1.0':wrap(box,label+' · 하역 기어 '+connection['loading_motion'],context.region.width)
                elif r['action'] in ('SERVICE','CLEAR_SERVICE'):wrap(box,label+' · 운용 예약 없음',context.region.width)
            if r['after'] and s.yard_action in ('ADD','MOVE','DELETE'):
                for label,yard in (('이전',r['before']),('변경',r['after'])):
                    at=min(s.yard_index-1,len(yard['point_ids'])-1)
                    wrap(box,label+' 점 · '+yard['point_ids'][at]+' · 로컬 XY '+str(yard['polygon'][at]),context.region.width)
            wrap(box,'유지: '+', '.join(r['fixed']),context.region.width)
            if r.get('service_route'):
                route=r['service_route'];wrap(box,'변경 · 대지 '+route['site_id']+' / 대문 '+route['gate_id']+' / 마당 '+route['yard_id'],context.region.width)
                wrap(box,'분기 '+str(route['branch'])+' → 회차 접선 '+str(route['turn_join'])+' → 하역 후륜 '+str(route['loading_rear']),context.region.width)
                for stop in route.get('gear_stops',[]):wrap(box,'정지·변속 · '+str(stop['rear'])+' / '+stop['after_role']+' / '+stop['before']+' → '+stop['after'],context.region.width)
            if r.get('other_yards_preserved'):wrap(box,'유지할 다른 마당 ID · '+', '.join(r['other_yards_preserved']),context.region.width)
            row=box.row(align=True);row.operator('building_creator.yard_edit',text='마당 확정').action='APPLY';row.operator('building_creator.yard_edit',text='마당 취소').action='CANCEL'
        if s.message:wrap(self.layout,s.message,context.region.width)
