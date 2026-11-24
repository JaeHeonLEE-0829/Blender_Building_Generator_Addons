import bpy
from building_creator.ui.panels.parcel_layout import wrap

REASONS={
 'spatial_contract_version':'저장된 공간 계약 버전을 지원하지 않습니다. 원본은 보존하고 후보에서 제외합니다.',
 'spatial_contract_fields':'알 수 없는 공간 조건을 추측하지 않습니다. 원본을 보존하고 후보에서 제외합니다.',
 'spatial_contract_profile_conflict':'선택한 공간 기본형·저장된 기준·용도가 서로 다릅니다.',
 'spatial_ground_anchor_required':'지면/시작 원점 앵커가 없습니다.',
 'spatial_ground_anchor_origin':'지면/시작 앵커는 에셋 원점이어야 합니다.',
 'spatial_size_range_required':'XYZ 최소·최대 치수 범위가 필요합니다.',
 'spatial_start_end_ports_required':'시작·끝 연결 포트 두 개가 필요합니다.',
 'spatial_linear_port_direction':'시작 -X / 끝 +X 진행 포트 방향을 확인하세요.',
 'spatial_gate_passage_required':'대문 통과 공간이 필요합니다.',
 'spatial_gate_motion_required':'대문의 회전/미닫이 동작 여유가 필요합니다.',
 'spatial_front_access_port_required':'-Y 정면 접근 포트가 필요합니다.',
 'spatial_front_clearance_required':'정면 접근·보수 여유 공간이 필요합니다.',
 'spatial_power_telecom_ports_required':'전력 포트 세 개와 통신 포트 한 개가 필요합니다.',
 'spatial_geometry_ground_origin':'실제 형상의 바닥이 에셋 Z=0에 있지 않습니다. 원본을 자동 이동하지 않습니다.',
 'spatial_geometry_start_origin':'선형 형상의 시작은 에셋 X=0이어야 합니다.',
 'spatial_geometry_size_range':'실제 형상의 치수가 선언한 최소·최대 범위를 벗어납니다.',
}

class BC_PT_asset_inspection(bpy.types.Panel):
    bl_label='사용자 에셋 · 공간 검사';bl_idname='BC_PT_asset_inspection';bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='Building Creator';bl_options={'DEFAULT_CLOSED'};bl_order=-3
    def draw(self,context):
        from building_creator.blender import asset_inspection as inspection
        sc=context.scene;s=sc.bc_asset_inspection;layout=self.layout
        layout.prop(sc.bc_settings,'asset_source',text='검사할 메시 원본')
        layout.prop(s,'profile');layout.prop(s,'replace_template')
        layout.operator('building_creator.asset_inspection',text='측정·연결 시작값 작성').action='DEFAULTS'
        layout.prop(s,'semantic');row=layout.row();row.prop(s,'minimum');row.prop(s,'maximum');layout.prop(s,'include_materials');layout.prop(s,'adapter_mode')
        if s.adapter_mode=='CUSTOM':
            for key in ('adapter_position','adapter_rotation','adapter_scale'):layout.prop(s,key)
        wrap(layout,'소품: 지면 원점 / -Y 정면 / +Z 위 · 선형: 시작 원점 / +X 진행. 표시된 입력은 원본을 이동하거나 고치지 않습니다.',context.region.width)
        if s.profile=='LIVING.STREETLIGHT':wrap(layout,'광원 앵커·전력 포트 위치는 수정 가능한 제안값입니다. 실제 위치를 지정하고 확인하세요.',context.region.width)
        if s.semantic in ('BOUNDARY.SWING','BOUNDARY.SLIDE'):
            obj=sc.bc_settings.asset_source
            if obj:
                for key in (('gate_left_group','gate_right_group') if s.semantic=='BOUNDARY.SWING' else ('gate_slide_group',)):layout.prop_search(s,key,obj,'vertex_groups')
            wrap(layout,'각 문짝의 실제 정점 그룹을 명시하세요. 모든 정점은 정확히 한 그룹에 가중치 1로 속해야 하며 원본을 수정하지 않습니다.',context.region.width)
        if s.profile in ('LIVING.POLE_KR','LIVING.POLE_JP'):
            layout.prop(s,'pole_channels');wrap(layout,'전력 A/B/C와 통신 채널의 포트 ID를 명시하세요. 제안 위치와 매핑을 직접 확인할 때만 등록합니다.',context.region.width)
        if s.profile.startswith('LIVING.SIGN_'):
            layout.prop(s,'sign_rule')
            if s.profile=='LIVING.SIGN_SPEED':layout.prop(s,'sign_speed')
            if s.profile=='LIVING.SIGN_DIRECTION':layout.prop(s,'sign_arrow')
            wrap(layout,'메시의 실제 표기와 일치하는 국가·속도·화살표를 직접 지정하고 확인하세요.',context.region.width)
        layout.prop(s,'details')
        if s.details:
            for key in ('anchors','ports','clearances'):layout.prop(s,key)
        layout.operator('building_creator.asset_inspection',text='방향·치수·포트·여유 미리보기',icon='HIDE_OFF').action='PREVIEW'
        p=inspection._drafts.get(sc.as_pointer())
        if p:
            r=p['report'];box=layout.box();stale=inspection.settings(sc)!=p['settings'] or sc.bc_settings.asset_source!=p['source']
            wrap(box,('입력 변경 · 다시 미리보기' if stale else '등록 차단' if r['reasons'] else '공간 계약 확인 가능')+' · '+r['asset_id'],context.region.width)
            wrap(box,'캡처된 에셋 좌표를 원본 위치에 표시 · 부모 변환을 에셋에 추가 적용하지 않습니다.',context.region.width)
            wrap(box,'빨강 X / 초록 Y / 파랑 Z / 노랑 -Y정면 / 청록 앵커 / 자홍 포트 / 주황 여유',context.region.width)
            wrap(box,'실제 치수 XYZ: '+str(r['dimensions'])+' · 허용: '+str(r['size_range']),context.region.width)
            wrap(box,'시작값의 치수 범위는 실측을 0.1mm 단위로 둘러싼 제안값이며 직접 조절할 수 있습니다.',context.region.width)
            for name,key in (('앵커','anchors'),('포트','ports'),('여유','clearance')):
                for v in r[key]:
                    ident=v.get('anchor_id',v.get('port_id',v.get('clearance_id')))
                    wrap(box,name+' '+ident+' · '+str(v['transform']['position']),context.region.width)
                    if 'direction' in v:wrap(box,'방향 '+str(v['direction'])+' · '+v['type'],context.region.width)
                    if 'dimensions' in v:wrap(box,v['purpose']+' · '+str(v['dimensions']),context.region.width)
            for reason in r['reasons']:wrap(box,REASONS.get(reason,reason),context.region.width)
            box.prop(s,'acknowledged');row=box.row();button=row.row();button.enabled=not stale and not r['reasons'] and s.acknowledged
            button.operator('building_creator.asset_inspection',text='검사한 에셋 등록',icon='CHECKMARK').action='REGISTER'
            row.operator('building_creator.asset_inspection',text='검사 취소',icon='X').action='CANCEL'
        if s.message:wrap(layout,s.message,context.region.width)
