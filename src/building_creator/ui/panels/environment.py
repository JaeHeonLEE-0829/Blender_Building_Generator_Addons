import bpy
from building_creator.blender.display_environment import load_environment, display_panel
from building_creator.ui.panels.parcel_layout import wrap


@display_panel
class BC_PT_environment(bpy.types.Panel):
    bl_label = '환경 · 지면과 대지'
    bl_idname = 'BC_PT_environment'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Building Creator'
    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        return context.region is not None and context.region.type == 'UI'

    def draw(self, context):
        layout = self.layout; s = context.scene.bc_environment
        doc = load_environment(context.scene)
        body = layout.column(); body.enabled = not s.busy
        from building_creator.blender.cache_runtime import preferences, draw_setup,status
        prefs = preferences()
        if prefs and (not prefs.cache_setup_dismissed or status()['error']):
            draw_setup(body)
        from building_creator.operators.village import _drafts
        body.operator('building_creator.preset_browser',text='환경 이미지 · 건물 없는 환경 추가',icon='IMAGE_DATA').mode='ENVIRONMENT'
        from building_creator.operators.ground import _drafts as ground_drafts
        ground_box=body.box();ground_box.label(text='기존 지면 · 원본은 읽기 전용',icon='MESH_GRID')
        ground_box.prop(s,'ground')
        ground_box.operator('building_creator.ground_copy',text='외부 지면 → 편집용 복사 미리보기').action='PREVIEW'
        ground_box.operator('building_creator.ground_copy',text='선택 복사본의 직접 수정 수락').action='ACCEPT'
        ground_box.operator('building_creator.ground_copy',text='선택 복사 지면의 재질·이미지 저장 원본 갱신').action='RESOURCES'
        ground_box.operator('building_creator.ground_copy',text='지정 생성 지형 → 보호 대지 경계 반영 미리보기').action='CONFORM'
        ground_box.label(text='명시적 지형 전환 · 주변 접지 변경 시 차단')
        if context.scene.as_pointer() in ground_drafts:
            proposal=ground_drafts[context.scene.as_pointer()]['proposal']
            if proposal.get('conform_ground_id'):
                report=proposal['report'];ground_box.label(text='보호 평면 유지 · 지형 경계만 명시적으로 전환')
                ground_box.label(text='소유자: '+report['owner_id'])
                ground_box.label(text='지형: '+report['ground_id'])
                for key in report['site_ids']:ground_box.label(text='보호 대지: '+key)
                for key in report['changed_components']:ground_box.label(text='변경 지형: '+key)
            row=ground_box.row(align=True)
            row.operator('building_creator.ground_copy',text='지면 미리보기 확정',icon='CHECKMARK').action='APPLY'
            row.operator('building_creator.ground_copy',text='지면 미리보기 취소',icon='X').action='CANCEL'
        if context.scene.as_pointer() in _drafts:
            draft=_drafts[context.scene.as_pointer()]
            box=body.box();box.label(text='마을·지면 연결 미리보기 · 원래 장면 유지')
            report=_drafts[context.scene.as_pointer()].get('terrain_transition')
            if report:
                labels={'DELETE':'마을 삭제 · 지형 복원: ','MOVE':'적용 마을 이동: ','RELINK':'지면 재연결: ','REAPPLY':'지형 재적용: '}
                box.label(text=labels.get(report.get('transition'),'적용 해제 · 마을: ')+report['village_id'])
                for target,source in report['ground_pairs']:
                    box.label(text='대상 지형: '+target);box.label(text=('제거할 마을 지면: ' if report.get('transition')=='DELETE' else '유지할 지면 연결: ')+source)
                if report.get('new_ground_id'):box.label(text='새 지면: '+report['new_ground_id'])
                if report.get('transition')=='MOVE':box.label(text='이동 기준점: '+', '.join(f'{v:.2f}' for v in report['position']))
                box.label(text='대지·도로·식생 접지가 맞을 때만 확정')
            from building_creator.operators.environment import _previews
            if _previews.get(context.scene.as_pointer(),{}).get('affected_bounds'):box.label(text='주황 테두리: 변경되는 면의 전체 영향 경계')
            row=box.row(align=True)
            row.operator('building_creator.village',text='미리보기 확정',icon='CHECKMARK').action='APPLY'
            row.operator('building_creator.village',text='미리보기 취소',icon='X').action='CANCEL'
            if draft.get('kind')=='REBIND_IMAGES':
                from building_creator.application.commands.village import SOURCE_RECORD
                recovered,_,_,owner=draft['result'];record=recovered.data['villages'][owner]['extensions'][SOURCE_RECORD]
                wrap(box,'원본 이미지 연결 · 마을 '+owner,context.region.width)
                wrap(box,'선택한 원본 폴더 · '+record['texture_guard_binding']['root'],context.region.width)
                for name,item in sorted(record['texture_guard_binding']['bindings'].items()):wrap(box,name+' · '+str(item['size'])+' bytes · '+item['sha256'],context.region.width)
            if draft.get('kind')=='RECOVER':
                recovered,town,designs,restored_id=draft['result']
                wrap(box,'원래 ID 복구 · 마을 '+restored_id,context.region.width)
                if draft.get('recovery_link_id'):
                    gid=draft['recovery_link_id'];wrap(box,'원래 지면 연결 · '+gid+' → '+recovered.data['grounds'][gid]['target_ground_id'],context.region.width)
                for sid in draft.get('recovery_cross_ids',[]):
                    span=recovered.data['utility_spans'][sid]
                    wrap(box,'원래 마을 간 전선 · '+sid+' · '+span['source_facility_id']+' → '+span['target_facility_id'],context.region.width)
                    for item in span['channels'].values():wrap(box,'원래 전선 · '+item['wire_id'],context.region.width)
                for cid in draft.get('archived_road_ids',[]):
                    wrap(box,'보관된 도로 연결 · '+cid+' · 마을 복구 후 도로 패널에서 명시적으로 복구',context.region.width)
                wrap(box,'복구할 건물 설계 · '+', '.join(sorted(designs)),context.region.width)
                wrap(box,'복구할 배치 · '+', '.join(sorted(k for k,v in town.data['placements'].items() if v.get('owner_id')==restored_id)),context.region.width)
                for sid,span in sorted(recovered.data.get('utility_spans',{}).items()):
                    ends=[recovered.data.get('facilities',{}).get(span.get(k),{}).get('owner_id') for k in ('source_facility_id','target_facility_id')]
                    if ends==[restored_id,restored_id]:
                        wrap(box,'복구할 내부 전선 · '+sid+' / '+span['source_facility_id']+' / '+span['target_facility_id'],context.region.width)
                if draft.get('wire_precheck')=='PARTIAL_PLANTS_BUILDINGS':wrap(box,'전선 사전 검사는 현재 장면과 복구할 전신주·지면·도로·교차로·식생·건물의 계획 형상을 확인했습니다. 확정 시 실제 형상을 다시 검사합니다.',context.region.width)
                elif draft.get('wire_precheck')=='PARTIAL_BUILDINGS':wrap(box,'전선 사전 검사는 현재 장면과 계획 건물·전신주·지면·도로·교차로를 확인했습니다. 새 식생은 확정 시 실제 형상으로 검사합니다.',context.region.width)
                elif draft.get('wire_precheck')=='PARTIAL_PLANTS':wrap(box,'전선 사전 검사는 현재 장면과 복구할 전신주·지면·도로·교차로·식생을 확인했습니다. 새 건물은 확정 시 실제 형상으로 추가 검사합니다.',context.region.width)
                elif draft.get('wire_precheck')=='PARTIAL':wrap(box,'전선 사전 검사는 현재 장면 형상과 계획 전신주·지면·도로·교차로를 확인했습니다. 새 건물·식생은 확정 시 실제 형상으로 추가 검사합니다.',context.region.width)
                elif draft.get('wire_precheck')=='UNSUPPORTED':wrap(box,'이 전신주 자산은 사전 검사 미지원 · 확정 시 실제 형상으로 검사합니다.',context.region.width)
                for reason in draft.get('wire_precheck_reasons',[]):wrap(box,'사전 검사 제한 · '+reason,context.region.width)
        if doc is None:
            kind_box=body.box()
            kind_box.label(text='환경 유형',icon='WORLD')
            kind_box.prop(s,'development_kind',text='유형')
            specialized=s.development_kind!='NONE'
            from building_creator.blender.environment_ui import start_items
            if not specialized:
                cards=body.row(align=True)
                for key,label,help_text,icon,number in start_items(s,context):
                    card=cards.column(align=True)
                    if icon:card.template_icon(icon_value=icon,scale=4)
                    card.prop_enum(s,'start',key,text='단일 구역' if key=='SINGLE' else '조합 시작 장면')
                body.label(text='비탈진 거주지 · 100m 기준', icon='HOME')
            else:
                kind_labels={
                    'VALLEY':'계곡 · 수계·폭포 (96–256m)',
                    'SEA':'바다·해안 · 해변·파도 (64–256m)',
                    'MOUNTAIN':'산 · 능선·등고 도로 (96–256m)',
                    'COUNTRYSIDE':'시골 · 경작 필지·농가 (128–256m)',
                    'COMMERCIAL':'상업지 · 교차로·상가·광장 (128–256m)',
                    'INDUSTRIAL':'공단 · 공장·하역 마당·전력 (192–256m)',
                    'GREEN':'녹지 · 산책로·수목 군락 (128–256m)',
                }
                body.label(text=kind_labels.get(s.development_kind,s.development_kind), icon='WORLD')
            body.prop(s, 'size'); body.prop(s, 'seed')
            body.prop(s,'expression')
            if specialized and s.development_kind in ('COMMERCIAL','INDUSTRIAL'):body.prop(s,'crossing_rule',text='기반 시설 규칙')
            if specialized and s.development_kind=='COMMERCIAL':
                body.prop(s,'commercial_street_width')
                body.prop(s,'commercial_custom_shop_spacing')
                if s.commercial_custom_shop_spacing:
                    body.prop(s,'commercial_shop_spacing')
                body.prop(s,'commercial_fixture_spacing')
            if specialized and s.development_kind=='INDUSTRIAL':
                body.prop(s,'industrial_factory_offset')
                body.prop(s,'industrial_custom_plot_gap')
                if s.industrial_custom_plot_gap:
                    body.prop(s,'industrial_plot_gap')
                wrap(body,'새 초안 공장만 도로에서 추가 이격 · 보호 필지 범위를 벗어나면 차단 · 기존 건물 이동 없음',context.region.width)
            if specialized and s.development_kind=='COUNTRYSIDE':
                body.prop(s,'countryside_tree_spacing')
                wrap(body,'새 초안 수목 띠 간격4.5–24m · 작성 뒤 기존 식생 추가/제거/교체·직접 수정·잠금 사용 · 기존 수목 자동 재배치 없음',context.region.width)
            if specialized and s.development_kind=='GREEN':
                from building_creator.generators.green import FIELDS as GREEN_FIELDS
                for field in GREEN_FIELDS:body.prop(s,'green_'+field)
                wrap(body,'작성 뒤 식생은 기존 추가·제거·교체/잠금 브러시로 편집 · 군락을 자동 재생성하지 않음',context.region.width)
            if not specialized:body.prop(s, 'roads');body.prop(s, 'vegetation')
            if not specialized and s.start == 'HILLSIDE':
                body.prop(s, 'buildings')
                if s.buildings:
                    from building_creator.profiles.environment_starters import RECIPES
                    for slot,recipe in enumerate(RECIPES):
                        key=getattr(s,'starter_'+str(slot))
                        label=next((r[1] for r in RECIPES if 'builtin:'+r[0]==key),'선택한 사용자 프리셋')
                        op=body.operator('building_creator.preset_browser',text=str(slot+1)+' · '+label,icon='IMAGE_DATA')
                        op.mode='STARTER';op.starter_slot=slot
            body.operator('building_creator.environment', text='지면 확인 → 블록아웃 미리보기', icon='HIDE_OFF').action='PREVIEW'
            row = body.row(align=True)
            row.operator('building_creator.environment', text='환경 확정', icon='CHECKMARK').action='APPLY'
            row.operator('building_creator.environment', text='미리보기 취소', icon='X').action='CANCEL'
            if specialized and s.development_kind=='COUNTRYSIDE':
                from building_creator.operators.environment import _previews
                from building_creator.generators.countryside import CREATION_RECEIPT
                preview=_previews.get(context.scene.as_pointer())
                if preview:
                    receipt=preview['document'].data['extensions'].get(CREATION_RECEIPT)
                    if receipt and receipt.get('version')=='1.0.0':
                        count=sum(len(v.get('frozen_points',{}).get('TREE',())) for v in preview['document'].data['vegetation'].values())
                        wrap(body,'수목 띠2곳 · 실제 수목 '+str(count)+'개 · 간격 '+format(receipt['tree_spacing'],'.3g')+'m',context.region.width)
            if specialized and s.development_kind=='GREEN':
                from building_creator.operators.environment import _previews
                from building_creator.generators.green import RECEIPT
                preview=_previews.get(context.scene.as_pointer())
                if preview:
                    for settings in preview['document'].data['vegetation'].values():
                        receipt=settings.get('extensions',{}).get(RECEIPT)
                        if receipt:
                            wrap(body,'수목·수풀 군락 4곳 / 개방 잔디 / 보호 공간 제외',context.region.width)
                            for kind,count in receipt['counts'].items():body.label(text=kind+' '+str(count))
                            for reason,count in receipt['protected_candidates'].items():wrap(body,reason+' · 제외 후보 '+str(count),context.region.width)
        elif doc.read_only:
            body.label(text='지원하지 않는 문서 버전 · 읽기 전용', icon='ERROR')
        else:
            villages=doc.data.get('villages',{})
            box=body.box();box.label(text='장면과 마을',icon='OUTLINER_COLLECTION')
            if villages:
                box.prop(s,'village')
                box.operator('building_creator.village',text='이 범위의 건물·지형 선택').action='SELECT'
                row=box.row(align=True);row.enabled=s.village in villages
                row.operator('building_creator.village',text='마을 이동·수평 회전').action='MOVE'
                row.operator('building_creator.village',text='마을 삭제').action='DELETE'
                row=box.row();row.enabled=s.village in villages
                row.operator('building_creator.village',text='선택 마을 → 지정 지면 연결 미리보기').action='LINK'
                row=box.row();row.enabled=s.village in villages and villages[s.village].get('ground_mode')=='APPLY_TERRAIN'
                row.operator('building_creator.village',text='지형 적용 해제 → 기존 지면 연결 미리보기').action='UNAPPLY'
                row=box.row();row.enabled=s.village in villages
                row.operator('building_creator.village',text='편집 가능한 마을 설계 저장').action='SAVE'
                box.operator('building_creator.village_backup_review',text='저장된 마을과 현재 문서 비교')
                from building_creator.application.commands.village import SOURCE_RECORD
                selected=villages.get(s.village,{})
                record=selected.get('extensions',{}).get(SOURCE_RECORD,{})
                if isinstance(record,dict) and record.get('texture_guard') and not record.get('texture_guard_binding'):
                    op=box.operator('building_creator.village',text='보존 이미지 원본 폴더 연결',icon='FILE_FOLDER');op.action='REBIND_IMAGES';op.village_id=s.village
                from building_creator.operators.village import _backup_reviews
                review=_backup_reviews.get(context.scene.as_pointer())
                if review:
                    r=review['result'];stale=review['document']!=context.scene.get('bc_environment_document') or review['city']!=context.scene.get('bc_city_document') or r['village_id']!=s.village
                    wrap(box,('문서가 바뀌었습니다 · 다시 비교하세요' if stale else '비교 당시 검사 항목 일치' if r['documents_equal'] else '다른 항목: '+', '.join(r['different_fields'])),context.region.width)
                    if r.get('tested_resources'):wrap(box,'검사한 묶음 자원: '+', '.join(r['tested_resources']),context.region.width)
                    wrap(box,'나머지 자원 완전성 및 삭제 권한은 별도 확인 필요',context.region.width)
                from building_creator.application.commands.village_resources import KEY as LIGHT_RESOURCE
                if s.village in villages and LIGHT_RESOURCE in villages[s.village].get('extensions',{}):
                    op=box.operator('building_creator.village',text='포함 조명 입력 읽기 · World는 별도 확정',icon='WORLD');op.action='LIGHTING';op.village_id=s.village
            else:
                box.operator('building_creator.village',text='기존 환경을 마을로 묶기').action='GROUP'
            box.prop(s,'village_ground_mode')
            if s.village_ground_mode=='APPLY_TERRAIN':
                box.prop(s,'terrain_blend')
                row=box.row();row.enabled=s.village in villages
                row.operator('building_creator.village',text='선택 마을 → 편집 지형 적용 미리보기').action='TERRAIN'
            box.operator('building_creator.preset_browser',text='마을 이미지 브라우저 · 추가 미리보기',icon='IMAGE_DATA').mode='VILLAGE'
            box.operator('building_creator.village',text='마을 JSON 직접 선택 · 블록아웃 미리보기').action='IMPORT'
            box.operator('building_creator.village',text='같은 장면의 원래 ID 마을 복구 미리보기').action='RECOVER'
            wrap(box,'복구는 원래 환경·도시 ID와 사용되지 않은 원래 ID가 필요합니다. 묶인 이미지·조명은 정확히 일치하는 기존 원본을 재사용하거나 새 폴더에 복사합니다. 기존 파일은 덮어쓰지 않으며 외부·연결 지면은 차단합니다.',context.region.width)
            box.label(text='연결: 지정 지면·보호 높이·저장된 식생 유지')
            box.label(text='적용: 지정 지형 변형 · 자원 묶음 저장은 후속 기능')
            body.label(text='대지·도로 높이 보호', icon='LOCKED')
            body.operator('building_creator.preset_browser',text='건물 이미지 선택 · 배치',icon='ASSET_MANAGER').mode='CITY'
            body.prop(s,'expression')
            body.operator('building_creator.environment',text='선택한 표현 적용').action='EXPRESSION'
            body.prop(context.scene.bc_city, 'follow_terrain')
            body.operator('building_creator.environment', text='선택한 도시 건물의 대지 연결').action='CONNECT'
            box = body.box(); box.label(text='3D 커서 주변 지형 높이')
            box.prop(s, 'radius'); box.prop(s, 'amount')
            box.operator('building_creator.environment_brush',text='뷰포트에서 높이 그리기',icon='BRUSH_DATA')
            box.operator('building_creator.environment', text='높이 한 획 적용').action='HEIGHT'
            box = body.box(); box.label(text='도로와 식생')
            box.prop(s, 'road_width')
            box.operator('building_creator.environment', text='도로 폭 적용 · 충돌 시 차단').action='ROAD'
            box.prop(s, 'density')
            box.operator('building_creator.environment', text='식생 밀도 적용').action='DENSITY'
            box=body.box();box.label(text='환경 조명 · 실제 장면 전체에 영향')
            row=box.row(align=True)
            row.operator('building_creator.scene_look',text='낮',icon='LIGHT_SUN').preset='DAY'
            row.operator('building_creator.scene_look',text='밤',icon='LIGHT_SUN').preset='NIGHT'
            box.operator('building_creator.scene_look',text='HDRI 연결',icon='WORLD').preset='HDRI'
            box.operator('building_creator.scene_look',text='이전 World·조명 복원',icon='LOOP_BACK').preset='RESTORE'
        if s.message:
            wrap(layout,s.message,context.region.width)
