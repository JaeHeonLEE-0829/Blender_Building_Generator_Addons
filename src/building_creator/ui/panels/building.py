import bpy
import json
import textwrap
from building_creator.ui.localization.strings import tr,search
from building_creator.blender.runtime import diagnostics


class BC_PT_building(bpy.types.Panel):
    bl_label='Building Creator / 빌딩 크리에이터'
    bl_idname='BC_PT_building'
    bl_space_type='VIEW_3D'
    bl_region_type='UI'
    bl_category='Building Creator'

    def draw(self,context):
        layout=self.layout; settings=context.scene.bc_settings; language=settings.language
        layout.prop(settings,'language',text='Language / 언어')
        layout.prop(settings,'profile',text=tr('profile',language))
        layout.operator('building_creator.generate',text=tr('create',language),icon='ADD').new_building=True
        if not settings.building_id and not (context.active_object and context.active_object.get('bc_building_id')):
            layout.label(text=tr('none',language)); return
        layout.prop(settings,'stage',text=tr('stage',language))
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
                'FACADE':['bays'],'EXTERIOR':['balcony'],'ROOF':['slope'],'MATERIALS':['color'],
                'AGING':['aging'],'VEGETATION':['vegetation'],'LIGHTING':['energy'],'DESTRUCTION':['damage']}.get(stage,[])
        labels={'floor_height':'height'}
        if settings.search:
            matches=search(settings.search)
            fields=[f for f in ['seed','floors','floor_height','width','depth','bays','slope','balcony','color','aging','vegetation','energy','damage']
                    if labels.get(f,f) in matches]
        for field in fields:
            layout.prop(settings,field,text=tr(labels.get(field,field),language))
        if stage=='SITE':
            layout.operator('building_creator.action',text='Use selected boundary / 선택 경계선 사용',icon='CURVE_PATH').action='CAPTURE_SITE'
        layout.operator('building_creator.edit_json',text=tr('advanced',language),icon='PREFERENCES')
        row=layout.row()
        row.operator('building_creator.action',text=tr('preview',language)).action='PREVIEW'
        row.operator('building_creator.generate',text=tr('regenerate',language),icon='FILE_REFRESH')
        layout.operator('building_creator.action',text='Preview scene / 미리보기 장면').action='SANDBOX'
        from building_creator.ui.help.content import stage_help
        from building_creator.blender.adapters.execution import load_blueprint
        from building_creator.operators.building import selected_id
        blueprint=load_blueprint(selected_id(context))
        document=blueprint.to_dict() if blueprint else {}
        stages=document.get('stage_graph',{}).get('nodes',{})
        current_stage=next((node for node in stages.values() if node['stage_type']==stage),None)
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
        component=document.get('components',{}).get(selected.get('bc_component_id')) if selected else None
        if component is not None:
            box.operator('building_creator.edit_json',text='Edit selected component / 선택 구성 요소 편집').target='COMPONENT'
            seed_locked=component.get('extensions',{}).get('org.buildingcreator.authoring',{}).get('seed_locked',False)
            box.label(text=('Component seed / 구성 요소 시드: '+str(component.get('seed',''))))
            box.operator('building_creator.action',text='Unlock component seed / 구성 요소 시드 잠금 해제' if seed_locked else
                         'Lock component seed / 구성 요소 시드 잠금',icon='LOCKED' if seed_locked else 'UNLOCKED').action='SEED_LOCK'
            box.prop(settings,'snap_roles',text='Anchor roles / 앵커 역할')
            box.prop(settings,'snap_distance',text='Snap distance / 스냅 거리')
            box.operator('building_creator.action',text='Snap to semantic anchor / 의미 앵커에 스냅',icon='SNAP_ON').action='SNAP'
        for key in ('accept','detach','restore'):
            box.operator('building_creator.action',text=tr(key,language)).action=key.upper()
        box.operator('building_creator.register_asset',text=tr('assets',language))
        box.prop(settings,'asset_choice',text='Registered asset / 등록 에셋')
        box.operator('building_creator.action',text='Assign exact asset / 에셋 정확 지정').action='ASSIGN_ASSET'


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
        layout.operator('building_creator.export_bundle',text=tr('bundle',lang))
