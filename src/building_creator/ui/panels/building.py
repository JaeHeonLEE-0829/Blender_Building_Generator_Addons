import bpy
import json
import textwrap
from building_creator.ui.localization.strings import tr,search
from building_creator.blender.runtime import diagnostics


def _prop_with_reset(layout,settings,field,text=None):
    row=layout.row(align=True)
    row.prop(settings,field,text=text if text is not None else '')
    reset=row.operator('building_creator.action',text='',icon='LOOP_BACK')
    reset.action='RESET_PROPERTY'; reset.target_property=field
    return row


class BC_PT_building(bpy.types.Panel):
    bl_label='Building Creator / 빌딩 크리에이터'
    bl_idname='BC_PT_building'
    bl_space_type='VIEW_3D'
    bl_region_type='UI'
    bl_category='Building Creator'

    @classmethod
    def poll(cls,context):
        # Blender 5.2 can crash while wrapping child panels in wm.call_panel.
        # This panel is a sidebar, not a popover; use its actual UI region.
        return context.region is not None and context.region.type=='UI'

    def draw(self,context):
        from building_creator.ui.panels.tasks import draw_summary
        from building_creator.operators.jobs import generation_running
        from building_creator.operators.building import authoring_scene,selected_id
        from building_creator.blender.adapters.execution import load_blueprint
        from building_creator.blender.property_groups.settings import parameter_values
        from building_creator.ui.controls import GROUPS,CONTROLS,label,hint,search_fields
        layout=self.layout
        draw_summary(layout,context)
        if generation_running():
            return
        bid=selected_id(context)
        settings=authoring_scene(context,bid).bc_settings
        ko=settings.language=='KO'
        row=layout.row(align=True)
        row.prop(settings,'language',text='')
        row.prop(settings,'new_profile',text='')
        create=row.operator('building_creator.generate',text='새 건물' if ko else 'New',icon='ADD')
        create.new_building=True
        create.create_profile=settings.new_profile
        layout.operator('building_creator.clear_scene',text='현재 장면 전체 초기화' if ko else 'Clear generated buildings in this scene',icon='TRASH')
        blueprint=load_blueprint(bid) if bid else None
        if blueprint is None:
            layout.label(text='유형별 기본 건물을 먼저 생성하세요.' if ko else 'Create a building from a profile first.')
            layout.label(text='생성 후 대상별로 크기와 디자인을 편집합니다.' if ko else 'Then edit size and design by subject.')
            return
        if context.scene.get('bc_preview'):
            layout.label(text='미리보기 장면 · 편집 장면으로 돌아가세요' if ko else 'Preview scene · return to edit',icon='INFO')
            layout.operator('building_creator.action',text='편집 장면으로 돌아가기' if ko else 'Return to authoring').action='RETURN_SOURCE'
            return
        from building_creator.blender.design_edit_scope import require
        try:scope=require(context,bid)
        except ValueError as exc:
            layout.label(text='도시 패널에서 건물 수정 범위를 먼저 선택하세요.' if ko else 'Choose the building edit scope in City layout first.',icon='LOCKED')
            for line in textwrap.wrap(str(exc),34):layout.label(text=line)
            return
        if scope['placements']:
            name=('이 건물만' if ko else 'This building') if scope['scope']=='ONE' else ('공유 설계 전체' if ko else 'All shared placements')
            from building_creator.blender.design_edit_scope import impact_label
            layout.label(text=name+' · '+impact_label(scope,ko),icon='LINKED')
            for row in scope['placements'][:4]:layout.label(text=row['placement_id'])
            if len(scope['placements'])>4:layout.label(text=('외 ' if ko else 'Plus ')+str(len(scope['placements'])-4))
        if settings.building_id!=bid:
            layout.operator('building_creator.design_load',text='선택 건물 설정 불러오기' if ko else 'Load selected building settings',icon='IMPORT')
            return
        doc=blueprint.project('metadata','parameters','stage_graph')
        omitted=blueprint.extension('org.buildingcreator.architecture',{}).get('omitted',[])
        if omitted:
            box=layout.box()
            box.label(text=f'공간 부족으로 생략한 부품: {len(omitted)} / Clearance omissions',icon='INFO')
            reasons={'MODULE_CLEARANCE':'창호 최소 치수 부족',
                     'OPPOSING_BALCONY_CLEARANCE':'마주 보는 발코니 간격 부족',
                     'ROOFTOP_CLEARANCE':'옥탑을 놓을 지붕 공간 부족'}
            for item in omitted[:3]:
                box.label(text=f'{item["face"]} · {item["floor"]}층 · {reasons.get(item["reason"],item["reason"])}')
        layout.label(text=('편집 중: ' if ko else 'Editing: ')+doc['metadata']['display_name'],icon='OUTLINER_OB_MESH')
        layout.prop(settings,'profile',text='1 · 건물 용도' if ko else '1 · Building use')
        layout.prop(settings,'architectural_style',text='2 · 건축 양식' if ko else '2 · Architecture')
        if settings.architectural_style!='LEGACY':
            from building_creator.profiles.architecture import STYLES
            layout.label(text=STYLES[settings.architectural_style]['scope'])
            if settings.kit_version<2:
                layout.operator('building_creator.design_preset',text='용도별 새 조립 규칙 사용 · 적용 전 검토',icon='FILE_REFRESH').preset='UPGRADE_ARCHITECTURE'
            elif settings.profile=='HOUSE' and settings.architectural_style=='TOKYO_SHOWA':
                layout.label(text='쇼와 주택: 주거 현관·목재 창호·경사지붕')
            if settings.profile not in ('APARTMENT','HOUSE','CUSTOM'):
                layout.label(text='이 양식은 주거·상가 복합 용도만 지원합니다.',icon='ERROR')
        box=layout.box()
        box.operator('building_creator.preset_browser',text='이미지로 전체 프리셋 선택',icon='ASSET_MANAGER').mode='DESIGN'
        row=box.row(align=True)
        row.prop(settings,'building_preset',text='')
        transition=row.operator('building_creator.design_transition',text='적용' if ko else 'Apply',icon='FILE_REFRESH')
        transition.target_profile=''; transition.preset_path=''
        transition.building_id=''; transition.expected_hash=''
        box.operator('building_creator.save_building_preset',text='건물 전체 프리셋 저장' if ko else 'Save whole-building preset',icon='PRESET')
        layout.prop(settings,'design_tab',text='편집 대상' if ko else 'Edit')
        row=layout.row(align=True)
        row.prop(settings,'search',text='',icon='VIEWZOOM')
        row.prop(settings,'show_control_help',text='',icon='QUESTION')
        changes={key:value for key,value in parameter_values(settings,doc['parameters']).items()
                 if key not in doc['parameters'] or value!=doc['parameters'][key]}
        layout.label(text=(f'적용 전 변경: {len(changes)}개' if ko else f'{len(changes)} pending changes'))
        row=layout.row(align=True)
        row.operator('building_creator.generate',text='미리보기' if ko else 'Preview').preview_mode='SANDBOX'
        row.operator('building_creator.generate',text='변경 적용' if ko else 'Apply changes',icon='FILE_REFRESH').new_building=False
        row.operator('building_creator.design_load',text='',icon='LOOP_BACK')
        if settings.mode!='AUTO':
            layout.label(text='수동·정확 모드: 자동 배치를 다시 계산하지 않습니다.' if ko else 'Manual/Exact mode preserves the layout.',icon='INFO')
        locked=sum(s['state']=='LOCKED' for s in doc['stage_graph']['nodes'].values())
        if locked:
            layout.label(text=(f'잠긴 단계 {locked}개 · 전문가 메뉴에서 확인' if ko else f'{locked} locked stages · see Expert tools'),icon='LOCKED')
        tab=settings.design_tab
        from building_creator.blender.architecture_ui import draw_kit
        kit_handled=draw_kit(layout,settings,tab,ko) if not settings.search else False
        if not settings.search and not kit_handled and tab in ('ROOF','LANDSCAPE','OPENINGS','SURFACE'):
            row=layout.row(align=True)
            choices=(('SURFACE_BRICK','벽돌','Brick'),('SURFACE_PLASTER','미장','Plaster'),
                     ('SURFACE_CONCRETE','콘크리트','Concrete'),('SURFACE_WOOD','목재','Wood')) if tab=='SURFACE' else (
                ('ROOF_RESIDENTIAL','주거형 평옥상','Residential'),('ROOF_SERVICE','설비형 평옥상','Service')) if tab=='ROOF' else (
                ('FOLIAGE_PAINTERLY','회화형 잎·수풀','Painterly leaves'),('FOLIAGE_SOLID','둥근 수관','Solid canopy')) if tab=='LANDSCAPE' else (
                ('ENTRANCE','유형별 상세 출입구','Detailed entrance'),)
            for preset,korean,english in choices:
                row.operator('building_creator.design_preset',text=korean if ko else english).preset=preset
            if tab=='LANDSCAPE':
                layout.label(text='잎 표현만 변경 · 배치와 크기는 유지' if ko else 'Appearance only · keeps layout and dimensions',icon='INFO')
        groups=(('Search results','검색 결과',tuple(search_fields(settings.search))),) if settings.search else (
            () if kit_handled else GROUPS[tab])
        for english,korean,fields in groups:
            if not settings.search and tab=='LANDSCAPE':
                classic=settings.vegetation_style=='CLASSIC'
                fields=tuple(f for f in fields if not (
                    (classic and f in ('vegetation_kind','vegetation_tree_weight','vegetation_shrub_weight','vegetation_grass_weight','vegetation_scale','vegetation_variation','vegetation_tree_height','vegetation_tree_width','vegetation_shrub_scale','vegetation_grass_scale','vegetation_planters','vegetation_planter_height','vegetation_palette','vegetation_quality','vegetation_seed')) or
                    (f.endswith('_weight') and settings.vegetation_kind!='MIXED') or
                    (f in ('vegetation_density','vegetation_wind') and settings.vegetation_style!='PAINTERLY') or
                    (f=='vegetation_planter_height' and not settings.vegetation_planters) or
                    (f in ('vegetation_tree_height','vegetation_tree_width') and settings.vegetation_kind not in ('MIXED','TREE')) or
                    (f=='vegetation_shrub_scale' and settings.vegetation_kind not in ('MIXED','SHRUB')) or
                    (f=='vegetation_grass_scale' and settings.vegetation_kind not in ('MIXED','GRASS'))))
                if not fields:continue
            if not settings.search and tab=='SURFACE':
                if english=='Image channels' and (settings.surface_version<2 or settings.wall_texture not in ('IMAGE','TRIM')):
                    continue
                if english=='Toon shading' and (settings.surface_version<2 or settings.material_style!='NPR'):
                    continue
                if english=='Wall finish' and settings.surface_version==1:
                    fields=('surface_version','wall_texture','texture_scale','texture_strength')
            box=layout.box()
            box.label(text=korean if ko else english)
            grid=box.column(align=True); grid.use_property_split=True; grid.use_property_decorate=False
            for field in fields:
                row=grid.row()
                if field in ('roof_access','roof_tank','roof_equipment','roof_screens','roof_walkway'):
                    row.enabled=settings.slope==0 and settings.roof_design!='MINIMAL'
                if field in ('texture_scale','texture_strength'):
                    row.enabled=settings.wall_texture!='SMOOTH'
                if field in ('texture_width','texture_height','texture_relief','texture_rotation'):
                    row.enabled=settings.wall_texture!='SMOOTH'
                if field=='texture_grout':
                    row.enabled=settings.wall_texture in ('BRICK','STONE','TILE')
                if field in ('texture_contrast','texture_variation','color'):
                    row.enabled=settings.wall_texture not in ('IMAGE','TRIM')
                if field=='texture_contrast' and settings.wall_texture=='SMOOTH':
                    row.enabled=False
                if field=='texture_relief' and settings.wall_texture in ('IMAGE','TRIM'):
                    row.enabled=bool(settings.texture_height_image)
                if field=='texture_normal_strength':
                    row.enabled=bool(settings.texture_normal_image)
                if field=='wall_roughness' and settings.wall_texture in ('IMAGE','TRIM'):
                    row.enabled=not bool(settings.texture_roughness_image)
                if field=='roof_color':
                    row.enabled=settings.wall_texture!='TRIM'
                if field=='material_mapping':
                    row.enabled=settings.wall_texture not in ('IMAGE','TRIM')
                if field in ('trim_rows','trim_padding'):
                    row.enabled=settings.wall_texture=='TRIM'
                if field in ('vegetation_scale','vegetation_variation','vegetation_palette','vegetation_quality'):
                    row.enabled=settings.vegetation_style in ('URBAN','PAINTERLY')
                if field=='vegetation_planters':
                    row.enabled=settings.vegetation_style in ('URBAN','PAINTERLY')
                if field in ('vegetation_density','vegetation_wind'):
                    row.enabled=settings.vegetation_style=='PAINTERLY'
                row.prop(settings,field,text=label(field,settings.language))
            if settings.show_control_help and fields:
                message=hint(fields[0],settings.language)
                for line in textwrap.wrap(message,32 if ko else 46):
                    box.label(text=line)
        if not settings.search:
            authoring=blueprint.extension('org.buildingcreator.authoring',{})
            if tab=='ROOF':
                info=authoring.get('roof_layout',{})
                if settings.slope and settings.roof_design!='MINIMAL':
                    layout.label(text='옥상 구조물은 경사 0°에서 배치됩니다.' if ko else 'Roof modules require zero slope.',icon='INFO')
                if info.get('omitted'):
                    layout.label(text=(f"저장 결과: 공간 부족 {len(info['omitted'])}개 제외" if ko else
                                      f"Saved result: {len(info['omitted'])} modules did not fit"),icon='INFO')
            if tab=='LANDSCAPE':
                if settings.vegetation==0:
                    layout.label(text='조경 구역 수를 늘린 뒤 변경 적용을 누르세요.' if ko else 'Increase planting groups, then Apply changes.',icon='INFO')
                info=authoring.get('vegetation_placement',{}).get('metrics',{})
                if info:
                    layout.label(text=(f"저장 결과: {info['accepted']} / {info['requested']} 구역" if ko else
                                      f"Saved placement: {info['accepted']} / {info['requested']} groups"))
                    if info['accepted']<info['requested']:
                        layout.label(text='공간 부족: 식재 띠를 넓히거나 식물 크기를 줄이세요.' if ko else 'More band width or smaller plants will fit more groups.',icon='INFO')
                layout.label(text='출입구와 수관 여유 공간을 자동 확보합니다.' if ko else 'Reserves entrance and canopy clearance.')
            if tab in ('SURFACE','FINISH') and settings.wall_texture!='SMOOTH':
                for line in textwrap.wrap('절차 무늬는 Blender용입니다. 엔진용 텍스처는 별도 베이크가 필요합니다.' if ko else
                                          'Procedural finishes render in Blender. Bake textures for engine export.',32 if ko else 46):
                    layout.label(text=line)
            if tab=='SURFACE':
                if settings.surface_version==1:
                    layout.label(text='기존 재질 · 위 프리셋으로 새 시스템을 적용하세요.' if ko else
                                 'Legacy material · choose a preset to upgrade.',icon='INFO')
                if settings.wall_texture in ('IMAGE','TRIM'):
                    layout.operator('building_creator.refresh_surface_images',icon='FILE_REFRESH')
                    layout.label(text='이미지 원래 색상 · BC Surface UV 사용' if ko else 'Original image colors · BC Surface UV')
                if settings.wall_texture=='TRIM':
                    layout.label(text='아래부터: 벽 / 프레임 / 지붕 / 문 / 금속 / 포장' if ko else
                                 'Bottom up: wall / frame / roof / door / metal / paving')
                if settings.material_style=='NPR' and settings.toon_lighting=='SCENE':
                    layout.label(text='장면 조명 툰 셰이딩은 Eevee 전용입니다.' if ko else
                                 'Scene-light toon shading requires Eevee.',icon='INFO')
            if tab=='FINISH':
                layout.operator('building_creator.inspect',text='메시·성능 확인' if ko else 'Review mesh budgets').kind='PERFORMANCE'
                layout.operator('building_creator.action',text='편집 상태 저장' if ko else 'Save editable snapshot').action='SNAPSHOT'
                layout.operator('building_creator.export',text='GLB / FBX / Blend 내보내기' if ko else 'Export GLB / FBX / Blend',icon='EXPORT')


class BC_PT_workflow(bpy.types.Panel):
    bl_label='전문가: 단계·에셋·규칙 / Expert tools'
    bl_idname='BC_PT_workflow'
    bl_space_type='VIEW_3D'
    bl_region_type='UI'
    bl_category='Building Creator'
    bl_parent_id='BC_PT_building'
    bl_options={'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls,context):
        from building_creator.operators.jobs import generation_running
        return context.region is not None and context.region.type=='UI' and not generation_running()

    def draw(self,context):
        from building_creator.operators.building import authoring_scene, selected_id
        layout=self.layout; source_scene=authoring_scene(context,selected_id(context)); settings=source_scene.bc_settings; language=settings.language
        if context.scene.get('bc_preview'):
            banner=layout.box(); banner.label(text='Preview scene (read-only) / 미리보기 장면 (읽기 전용)',icon='INFO')
            banner.operator('building_creator.action',text='Return to authoring scene / 편집 장면으로 돌아가기').action='RETURN_SOURCE'
            return
        bid=selected_id(context)
        if bid:
            from building_creator.blender.design_edit_scope import require
            try:scope=require(context,bid)
            except ValueError as exc:
                layout.label(text='도시 패널에서 건물 수정 범위를 먼저 선택하세요.',icon='LOCKED')
                for line in textwrap.wrap(str(exc),34):layout.label(text=line)
                return
            if scope['placements']:
                from building_creator.blender.design_edit_scope import impact_label
                layout.label(text=('이 건물만 · ' if scope['scope']=='ONE' else '공유 설계 전체 · ')+impact_label(scope),icon='LINKED')
                for row in scope['placements'][:4]:layout.label(text=row['placement_id'])
                if len(scope['placements'])>4:layout.label(text='외 '+str(len(scope['placements'])-4)+'개 연결 배치')
        packs=layout.box()
        packs.prop(settings,'pack_directory')
        row=packs.row()
        row.operator('building_creator.action',text='Load data pack / 데이터 팩 로드').action='LOAD_PACK'
        if settings.pack_id:
            row.operator('building_creator.action',text='Unload / 해제').action='UNLOAD_PACK'
            packs.label(text=settings.pack_id)
        asset_box=layout.box()
        asset_box.label(text='Asset source / 에셋 원본')
        asset_box.prop(settings,'asset_source',text='Source / 원본')
        asset_box.operator('building_creator.register_asset',text='Register chosen source / 선택 원본 에셋 등록',icon='ASSET_MANAGER')
        if not settings.building_id and not (context.active_object and context.active_object.get('bc_building_id')):
            layout.label(text=tr('none',language)); return
        layout.prop(settings,'stage',text=tr('stage',language))
        if settings.pack_profile_id:
            packs.prop(settings,'pack_profile_id')
            packs.operator('building_creator.action',text='Apply profile / 프로파일 적용').action='APPLY_PROFILE'
        row=layout.row()
        row.operator('building_creator.action',text=tr('lock',language),icon='LOCKED').action='LOCK'
        row.operator('building_creator.action',text=tr('favorite',language),icon='SOLO_ON').action='BOOKMARK'
        try:
            bookmarks=json.loads(settings.bookmarks)
        except ValueError:
            bookmarks=[]
        if bookmarks:
            favorites=layout.box()
            favorites.label(text='Bookmarked stages / 즐겨찾는 단계')
            from building_creator.profiles.authoring import STAGES
            for saved_stage in bookmarks:
                if saved_stage in STAGES:
                    button=favorites.operator('building_creator.action',text=tr(saved_stage,language),icon='BOOKMARKS')
                    button.action='OPEN_BOOKMARK'; button.target_stage=saved_stage
        layout.prop(settings,'search',text=tr('search',language),icon='VIEWZOOM')
        stage=settings.stage
        fields={'SETUP':['seed','mode'],'SITE':['width','depth'],'MASSING':['floors','floor_height'],
                'FACADE':['bays','facade_linked'],'DOORS':['door_width','door_height','entrance_facade','entrance_bay','entrance_canopy'],
                'OPENINGS':['window_width','window_height','mullions'],'EXTERIOR':['balcony'],'ROOF':['slope'],
                'MATERIALS':['color'],'AGING':['aging'],'VEGETATION':['vegetation'],'LIGHTING':['energy'],'DESTRUCTION':['damage']}.get(stage,[])
        labels={'floor_height':'height'}
        if settings.search:
            matches=search(settings.search)
            fields=[f for f in ['seed','floors','floor_height','width','depth','bays','slope','balcony','color','aging','vegetation','energy','damage']
                    if labels.get(f,f) in matches]
        for field in fields:
            label_key=labels.get(field,field)
            text=tr(label_key,language) if label_key in ('seed','floors','height','width','depth','bays','slope','balcony','color','aging','vegetation','energy','damage') else None
            _prop_with_reset(layout,settings,field,text=text)
        if stage=='SITE':
            layout.prop(settings,'site_source',text='Boundary source / 경계 소스')
            layout.label(text=('Pick/search a Mesh or closed Poly/Bezier curve.' if language=='EN' else
                               '메시 또는 닫힌 Poly/Bezier 커브를 선택하거나 이름으로 검색하세요.'),icon='INFO')
            layout.operator('building_creator.action',text='Use chosen boundary / 지정 경계선 사용',icon='CURVE_PATH').action='CAPTURE_SITE'
        advanced=layout.box()
        advanced.prop(settings,'show_advanced',text=tr('detail_settings',language),icon='DISCLOSURE_TRI_DOWN' if settings.show_advanced else 'DISCLOSURE_TRI_RIGHT')
        advanced.label(text=('Guided controls; Expert JSON is optional.' if language=='EN' else '직관적 조절 단계이며 전문가 JSON은 선택 사항입니다.'),icon='INFO')
        if settings.show_advanced:
            advanced_fields={
                'SETUP':['floors','floor_height','width','depth','bays','window_width','window_height','columns_enabled','column_width','entrance_facade','entrance_bay'],
                'SITE':['site_setback','site_orientation'],
                'MASSING':['massing_taper','massing_offset','podium','mechanical','penthouse','columns_enabled','column_width','column_inset'],
                'FACADE':['facade_linked','window_width','window_height','door_width','door_height','frame','mullions'],
                'DOORS':['door_width','door_height','frame'],
                'OPENINGS':['window_width','window_height','frame','mullions'],
                'ROOF':['roof_parapet'],
                'FIXTURES':['fixture_type'],
                'MEP':['mep_radius','mep_support_spacing'],
                'MATERIALS':['material_style','material_mapping','material_roughness','material_metallic'],
                'AGING':['aging_kind'],
                'VEGETATION':['vegetation_spacing','vegetation_setback'],
                'LIGHTING':['window_glow'],
                'DESTRUCTION':['destruction_state','destruction_severity'],
            }.get(stage,[])
            for field in advanced_fields:
                _prop_with_reset(advanced,settings,field)
            if stage in ('SETUP','FACADE','OPENINGS'):
                spacing=settings.width/max(1,settings.bays)
                advanced.label(text=(f'Approx. front bay spacing: {spacing:.2f} m' if language=='EN' else
                                     f'전면 베이 근사 간격: {spacing:.2f} m'))
                advanced.label(text=(f'Approx. facade cells: {settings.floors*settings.bays*4}' if language=='EN' else
                                     f'입면 셀 근사 수: {settings.floors*settings.bays*4}'))
            advanced.operator('building_creator.edit_json',text=tr('expert_json',language),icon='TEXT').target='PARAMETERS'
        preview_box=layout.box()
        preview_box.label(text=('Change-count preview: calculates CREATE/UPDATE/DELETE only; scene is untouched.' if language=='EN' else
                                '변경량 미리보기: 생성/수정/삭제 개수만 계산하며 장면은 바꾸지 않습니다.'),icon='INFO')
        preview_box.operator('building_creator.generate',text=tr('preview',language),icon='INFO').preview_mode='PLAN'
        preview_box.label(text=('Preview scene: builds temporary geometry while showing your existing user objects.' if language=='EN' else
                                '미리보기 장면: 임시 형상을 만들고 기존 사용자 오브젝트도 함께 보여줍니다.'),icon='SCENE_DATA')
        preview_box.operator('building_creator.generate',text=tr('preview_scene',language),icon='SCENE_DATA').preview_mode='SANDBOX'
        apply=layout.operator('building_creator.generate',text=tr('regenerate',language),icon='FILE_REFRESH')
        apply.new_building=False
        from building_creator.ui.help.content import stage_help
        from building_creator.blender.adapters.execution import load_blueprint
        blueprint=load_blueprint(selected_id(context))
        document=blueprint.project('stage_graph') if blueprint else {}
        stages=document.get('stage_graph',{}).get('nodes',{})
        current_stage=next((node for node in stages.values() if node['stage_type']==stage),None)
        if blueprint:
            from building_creator.ui.inspectors.report import stage_overview
            overview=stage_overview(blueprint)
            progress=layout.box()
            progress.label(text=(f"Stages ready: {overview['ready']}/{overview['enabled']}" if language=='EN' else
                                 f"단계 준비: {overview['ready']}/{overview['enabled']}"))
            states={'EMPTY':('Empty','미설정'),'CONFIGURED':('Configured','설정됨'),
                    'PREVIEW':('Preview','미리보기'),'GENERATED':('Generated','생성됨'),
                    'MODIFIED':('Modified','수정됨'),'DIRTY':('Needs update','갱신 필요'),
                    'WARNING':('Warning','경고'),'ERROR':('Error','오류'),
                    'LOCKED':('Locked','잠김'),'COMPLETE':('Complete','완료')}
            for item in overview['stages']:
                row=progress.row(align=True)
                icon=('HIDE_ON' if item['disabled'] else 'LOCKED' if item['locked'] else
                      'ERROR' if item['state'] in ('WARNING','ERROR') else 'FILE_REFRESH' if item['dirty'] else
                      'CHECKMARK' if item['ready'] else 'TIME')
                label=tr(item['stage_type'],language)
                button=row.operator('building_creator.action',text=label,icon=icon,
                                    depress=item['stage_type']==stage)
                button.action='OPEN_BOOKMARK'; button.target_stage=item['stage_type']
                state=states.get(item['state'],(item['state'],item['state']))[language=='KO']
                if item['disabled']:
                    state=('Disabled' if language=='EN' else '비활성')+' · '+state
                elif item['locked'] and item['dirty']:
                    state+=' · '+('Needs update' if language=='EN' else '갱신 필요')
                row.label(text=state)
            progress.label(text='Dependency order / 선행 의존성 순서')
        layout.prop(settings,'help_detail',text='Help detail / 도움말 수준')
        help_box=layout.box()
        for line in stage_help(stage,language,settings.help_detail,current_stage,{key:node['stage_type'] for key,node in stages.items()}):
            for wrapped in textwrap.wrap(line,48 if language=='EN' else 30):
                help_box.label(text=wrapped)
        if settings.last_message:
            layout.label(text=settings.last_message[:100])
        if stage=='FINISH':
            layout.operator('building_creator.inspect',text='Review performance / 성능 검토',icon='VIEWZOOM').kind='PERFORMANCE'
            layout.operator('building_creator.action',text='Finalize editable building / 편집 가능 건물 마무리',icon='CHECKMARK').action='FINALIZE'
            layout.operator('building_creator.action',text=tr('snapshot',language)).action='SNAPSHOT'
            layout.operator('building_creator.export',text=tr('export',language))
        if stage=='DESTRUCTION':
            layout.operator('building_creator.action',text='Build selected fracture simulation / 선택 파쇄 시뮬레이션 생성').action='SIMULATION'
        box=layout.box()
        box.prop(settings,'overlay',text='Semantic overlays / 의미 정보 표시')
        box.operator('building_creator.inspect',text=tr('inspect',language))
        for kind,label in [('PROVENANCE','Parameter sources / 매개변수 출처'),('DEPENDENCIES','Dependencies / 의존성'),('RULES','Rules and results / 규칙과 결과')]:
            box.operator('building_creator.inspect',text=label).kind=kind
        rule_row=box.row()
        rule_row.operator('building_creator.edit_json',text='Edit rules / 규칙 편집').target='RULES'
        rule_row.operator('building_creator.edit_json',text='Edit distributions / 분포 편집').target='DISTRIBUTIONS'
        selected=context.active_object
        component=blueprint.component(selected.get('bc_component_id')) if blueprint and selected else None
        if component is not None:
            box.operator('building_creator.edit_json',text='Edit selected component / 선택 구성 요소 편집').target='COMPONENT'
            component_locked=component['state']['lock']=='LOCKED'
            box.operator('building_creator.action',text='Unlock selected component / 선택 부품 전체 잠금 해제' if component_locked else
                         'Lock selected component / 선택 부품 전체 잠금',icon='LOCKED' if component_locked else 'UNLOCKED').action='COMPONENT_LOCK'
            seed_locked=component.get('extensions',{}).get('org.buildingcreator.authoring',{}).get('seed_locked',False)
            box.label(text=('Component seed / 구성 요소 시드: '+str(component.get('seed',''))))
            box.operator('building_creator.action',text='Unlock component seed / 구성 요소 시드 잠금 해제' if seed_locked else
                         'Lock component seed / 구성 요소 시드 잠금',icon='LOCKED' if seed_locked else 'UNLOCKED').action='SEED_LOCK'
            box.prop(settings,'snap_roles',text='Anchor roles / 앵커 역할')
            box.prop(settings,'snap_distance',text='Snap distance / 스냅 거리')
            box.operator('building_creator.action',text='Snap to semantic anchor / 의미 앵커에 스냅',icon='SNAP_ON').action='SNAP'
        for key in ('accept','detach','restore'):
            box.operator('building_creator.action',text=tr(key,language)).action=key.upper()
        asset_assign=layout.box()
        asset_assign.label(text='Exact asset assignment / 에셋 정확 지정')
        asset_assign.prop(settings,'asset_target',text='Target / 적용 대상')
        asset_assign.prop(settings,'asset_choice',text='Registered asset / 등록 에셋')
        asset_assign.operator('building_creator.action',text='Assign chosen asset / 지정 에셋 적용').action='ASSIGN_ASSET'


class BC_PT_diagnostics(bpy.types.Panel):
    bl_label='Diagnostics / 진단'
    bl_idname='BC_PT_diagnostics'
    bl_space_type='VIEW_3D'
    bl_region_type='UI'
    bl_category='Building Creator'
    bl_options={'DEFAULT_CLOSED'}

    def draw(self,context):
        layout=self.layout; lang=context.scene.bc_settings.language; diag=diagnostics()
        status=diag.status
        layout.label(text=('Health / 상태: '+status['health']),icon='ERROR' if status['health']!='OK' else 'CHECKMARK')
        layout.label(text=diag.last_outcome or 'READY')
        layout.label(text='Session: '+diag.session_id[-12:])
        if diag.last_operation:
            layout.label(text='Operation: '+diag.last_operation[-12:])
        counts=status['counts']
        layout.label(text=f"Warnings / 경고: {counts['WARNING']}  Errors / 오류: {counts['ERROR']}  Critical / 심각: {counts['CRITICAL']}")
        layout.label(text='Storage failures / 저장 실패: '+str(status['sink_failures']))
        layout.label(text='Retired evidence / 보존 기간 종료 증거: '+str(status['retired_evidence']))
        for incident in diag.incidents[-3:]:
            row=layout.row()
            row.label(text=incident['severity']+' '+incident['title_key'],icon='ERROR')
            button=row.operator('building_creator.inspect',text='Inspect / 검사')
            button.kind='INCIDENT'; button.incident_id=incident['incident_id']
        for key,action in [('health','HEALTH'),('capture','CAPTURE'),('report','REPORT'),('logs','LOGS')]:
            layout.operator('building_creator.action',text=tr(key,lang)).action=action
        layout.operator('building_creator.action',text='Restore missing components / 누락 요소 복원').action='RESTORE_MISSING'
        layout.operator('building_creator.export_bundle',text=tr('bundle',lang))
