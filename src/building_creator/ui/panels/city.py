import bpy
from building_creator.blender.adapters.city import load_city,root_facts
from building_creator.core.values import digest
from building_creator.blender import city_catalog
from building_creator.operators.city import selected,overlap_ids


class BC_PT_city(bpy.types.Panel):
    bl_label='도시 배치 모드 / City layout'
    bl_idname='BC_PT_city'
    bl_space_type='VIEW_3D'
    bl_region_type='UI'
    bl_category='Building Creator'
    bl_order=-10

    @classmethod
    def poll(cls,context):
        return not context.scene.get('bc_preview') and not context.scene.get('bc_city_design_id')

    def draw(self,context):
        from building_creator.operators.jobs import generation_running
        layout=self.layout; settings=context.scene.bc_city
        row=layout.row(align=True)
        row.operator('building_creator.city_action',text='현재 건물을 배치 목록에 추가',icon='ADD').action='ADD'
        row.operator('building_creator.city_action',text='',icon='FILE_REFRESH').action='REFRESH'
        layout.label(text='목록에는 적용된 설계가 추가됩니다.',icon='INFO')
        layout.operator('building_creator.preset_browser',text='이미지 카드로 배치 설계 선택',icon='ASSET_MANAGER').mode='CITY'
        layout.template_icon_view(settings,'catalog',show_labels=True,scale=5,scale_popup=6)
        layout.prop(settings,'catalog',text='')
        item=city_catalog.entries(context.scene).get(settings.catalog)
        if item:
            layout.label(text=item['type']+' · '+('사용자 프리셋' if settings.catalog.startswith('preset:') else '이 프로젝트'))
            for missing in item['missing'][:3]:
                layout.label(text='누락: '+missing[:65],icon='ERROR')
            row=layout.row(align=True)
            row.operator('building_creator.city_action',text='다른 프로젝트용으로 저장',icon='PRESET').action='SAVE'
            if item['ready']:
                row.operator('building_creator.city_action',text='',icon='RENDER_STILL').action='THUMBNAIL'
            if not item['ready']:
                row.operator('building_creator.city_action',text='준비',icon='TIME').action='PREPARE'
                layout.label(text='처음 준비하면 건물 썸네일이 생성됩니다.')
        row=layout.row()
        row.enabled=bool(item) and not settings.active and not (item and item['missing'])
        row.operator('building_creator.city_place',text='연속 배치 시작',icon='EMPTY_ARROWS').mode='PLACE'
        if settings.active: layout.label(text='클릭 배치 · R/Q/E 회전 · Esc 종료',icon='MOUSE_LMB')
        grid=layout.grid_flow(columns=2,align=True)
        for field,text in (('grid','격자(m)'),('rotation_step','회전(°)'),('clearance','여유(m)'),
                           ('block_overlap','겹침 차단'),('align','인접 정렬'),('align_distance','정렬 거리(m)')):
            grid.prop(settings,field,text=text)
        layout.prop(settings,'ground')
        if settings.ground is None: layout.prop(settings,'plane_z')
        obj=selected(context);city=load_city(context.scene)
        if obj:
            box=layout.box(); box.label(text='선택한 건물 한 채',icon='OUTLINER_OB_GROUP_INSTANCE')
            row=box.row(align=True); row.enabled=not generation_running() and not settings.active
            for mode,text in (('MOVE','집만 이동 G'),('ROTATE','회전 R'),('DUPLICATE','복제 Shift D')):
                row.operator('building_creator.city_place',text=text).mode=mode
            row=box.row(align=True); row.enabled=not generation_running()
            row.operator('building_creator.city_change',text='삭제',icon='TRASH').action='DELETE'
            row.operator('building_creator.city_action',text='목록 설계로 교체',icon='FILE_REFRESH').action='REPLACE'
            box.prop(settings,'edit_scope',expand=True)
            from building_creator.blender.design_edit_scope import preview_scope,impact_label
            action=box.row()
            try:box.label(text=impact_label(preview_scope(context.scene,city,obj.get('bc_city_placement_id'),obj.get('bc_city_design_id'),settings.edit_scope)),icon='LINKED')
            except ValueError as exc:box.label(text=str(exc),icon='ERROR');action.enabled=False
            op=action.operator('building_creator.city_edit',text='이 범위로 건물 설정 편집',icon='PREFERENCES')
            op.scope=settings.edit_scope
            if obj.get('bc_city_realized_hash')!=digest(root_facts(obj)):
                box.operator('building_creator.city_change',text='일반 도구로 옮긴 위치 반영',icon='IMPORT').action='ACCEPT_TRANSFORM'
            if settings.editing_placement==obj['bc_city_placement_id']:
                box.label(text='아래 빌딩 크리에이터에서 층수·외벽·창문 등을 수정하세요.')
        if city:
            if city.read_only: layout.label(text='새 도시 형식 · 읽기 전용',icon='LOCKED')
            else:
                layout.label(text=f"배치 {len(city.data['placements'])}채 · 설계 {len(city.data['designs'])}종")
                overlap=city_catalog.overlapping_placements(context.scene)
                if overlap: layout.label(text=f'점유 영역이 겹치는 건물 {len(overlap)}채',icon='ERROR')
        if settings.message: layout.label(text=settings.message[:75])
        layout.label(text='겹침은 바닥 영역 + 여유 공간 기준 · 경사 자동 기울임 없음')
