from building_creator.blender.property_groups.compositing import settings as ui_settings
import bpy


class BC_PT_compositing(bpy.types.Panel):
    bl_label='합성 · 프레임 범위와 VFX 분리'
    bl_idname='BC_PT_compositing'
    bl_space_type='VIEW_3D'
    bl_region_type='UI'
    bl_category='Building Creator'
    bl_options={'DEFAULT_CLOSED'}
    def draw(self,context):
        from building_creator.blender import compositor_runtime as flow
        from building_creator.blender.adapters.scene_look import load_look
        scene=context.scene;s=ui_settings(scene);layout=self.layout;d=flow._captures.get(scene.as_pointer());running=bool(d and d['refs'] is None)
        box=layout.column();box.enabled=not running;box.prop(s,'vfx_collection');box.prop_search(s,'layer',scene,'view_layers');box.label(text='배경: 선택한 VFX를 제외한 현재 장면');box.prop(scene.render,'engine',text='원본 렌더 엔진')
        box.label(text='현재 카메라·최종 해상도 캡처');box.label(text='장면/카메라 변경 후에는 다시 캡처')
        row=box.row(align=True);row.prop(scene.view_settings,'exposure',text='원본 출력 EV');row.prop(scene.view_settings,'gamma',text='감마')
        box.prop(scene.view_settings,'use_curve_mapping',text='원본 출력 커브 · 변경 후 다시 캡처')
        if scene.view_settings.use_curve_mapping:box.template_curve_mapping(scene.view_settings,'curve_mapping',type='COLOR',levels=True)
        box.prop(s,'isolated_output');box.prop(s,'capture_mode')
        box.prop(s,'background_response')
        if s.background_response:
            box.prop(s,'background_response_ev');box.label(text='EEVEE · 현재 고정 프레임 · 렌더 1회 추가')
            box.label(text='Emission 배경 + World 지원 · BSDF 배경 제외')
            box.label(text='배경 노출만 측정 EV와 같을 때 실제 응답 사용')
            if s.capture_mode=='RANGE':box.label(text='배경 응답을 끄거나 현재 프레임을 선택하세요.',icon='ERROR')
            if scene.render.engine!='BLENDER_EEVEE':box.label(text='배경 응답 측정은 현재 EEVEE 엔진에서만 지원됩니다.',icon='ERROR')
            if s.background_response_ev==0.:box.label(text='측정할 배경 EV는 0 이외의 값으로 지정하세요.',icon='ERROR')
        if s.capture_mode=='RANGE':
            row=box.row(align=True);row.prop(s,'frame_start');row.prop(s,'frame_end');row.prop(s,'frame_step');box.label(text='최대120개 · 원본 시간 유지 · 전체 완료 후 확정')
        box.operator('building_creator.compositor_capture',text='프레임 범위 분리 캡처' if s.capture_mode=='RANGE' else '현재 프레임 분리 캡처',icon='RENDER_ANIMATION' if s.capture_mode=='RANGE' else 'RENDER_STILL')
        box.prop(s,'preset');box.operator('building_creator.compositor_controls',text='선택 프리셋 읽기').action='PRESET';box.operator('building_creator.compositor_controls',text='저장된 효과 읽기').action='LOAD';box.prop(s,'scope')
        if s.scope!='VFX':box.prop(s,'effect')
        e=s.vfx if s.scope=='VFX' else s.background if s.scope=='BACKGROUND' else s.whole;effects=box.box();effect='glow' if s.scope=='VFX' else s.effect
        if effect=='color':
            for key in ('ev','temperature','tint','contrast','saturation','shadows','highlights'):effects.prop(e,key)
        else:
            group=effect;effects.prop(e,group+'_enabled')
            if getattr(e,group+'_enabled'):
                keys={'fog':('start','end','density','color','sky'),'outline':('thickness','strength','color','depth','normal','depth_scale','normal_scale','fade_start','fade_end'),'paint':('radius','anisotropic','uniformity','eccentricity','sharpness','mix'),'glow':('threshold','smoothness','size','strength','color')}[group]
                for key in keys:effects.prop(e,group+'_'+key)
        if s.scope=='GLOBAL':box.label(text='전체 화면 효과는 VFX에도 적용됩니다.',icon='INFO')
        if s.scope=='VFX':box.label(text='기존 본체는 유지 · 분리 발광의 번짐만 추가',icon='INFO')
        external=flow.external_glow(scene)
        if external:box.label(text='기존 발광 유지 · 프리셋의 추가 발광 기본 해제',icon='INFO')
        if external and (s.vfx.glow_enabled or s.background.glow_enabled or s.whole.glow_enabled):box.label(text='기존·추가 발광 동시 적용 · 중복 번짐 확인',icon='ERROR')
        if s.whole.paint_enabled:box.label(text='전체 회화 효과가 VFX에도 적용됩니다.',icon='INFO')
        draft=flow._drafts.get(scene.as_pointer())
        if d or draft and draft.get('kind')=='CONTROLS':
            row=layout.row(align=True);row.enabled=not running;row.operator('building_creator.compositor_controls',text='변경 미리보기').action='PREVIEW';row.operator('building_creator.compositor_publish',text='확정').action='CONFIRM';layout.operator('building_creator.compositor_controls',text='취소',icon='X').action='CANCEL'
        if draft and draft.get('kind')=='FRAME':layout.operator('building_creator.compositor_controls',text='프레임 미리보기 닫기',icon='X').action='CANCEL'
        if scene.as_pointer() in flow._drafts or scene.get('bc_compositor_original_set'):
            preview=layout.column();preview.enabled=not running;preview.prop(s,'preview_scale',slider=True)
            preview.operator('building_creator.compositor_export',text='현재 합성 해상도 미리보기').scaled_preview=True
            if s.scaled_preview_png:preview.operator('wm.path_open',text='마지막 미리보기 PNG 열기',icon='IMAGE_DATA').filepath=s.scaled_preview_png
            if scene.get('bc_compositor_result_scene'):layout.label(text='독립 결과: '+scene['bc_compositor_result_scene'].name,icon='SCENE_DATA')
            row=layout.row();row.enabled=not running;row.operator('building_creator.compositor_controls',text='캡처한 프레임 렌더').action='RENDER'
            layout.operator('building_creator.compositor_controls',text='출력 색 PNG 미리보기').action='PNG_VIEW'
        doc=load_look(scene)
        current=draft['doc'] if draft else doc
        if current and not current.read_only:
            actual={**current.data['compositing'],**flow._controls(scene)}
            status=flow.response_status(actual)
            if status:layout.label(text=status,icon='INFO')
        if doc and doc.data['compositing']['enabled'] and not d:
            if not draft:layout.operator('building_creator.compositor_controls',text='저장된 입력으로 효과 미리보기').action='PREVIEW'
            from building_creator.core.compositor_sequence import is_sequence
            if is_sequence(doc.data['compositing']):
                box=layout.box();box.label(text='확정한 범위 · 원본 시간 유지');box.prop(s,'preview_frame');box.operator('building_creator.compositor_controls',text='캡처한 결과 프레임 미리보기').action='FRAME';box.prop(s,'output_directory')
                box.operator('building_creator.compositor_export',icon='RENDER_ANIMATION');box.label(text='신규 결과 폴더 · PNG16 RGBA · FPS 기록');box.label(text='범위 출력은 위 버튼 사용 · 일반 렌더는 한 프레임')
            layout.operator('building_creator.compositor_publish',text='원래 컴포지터 복원').action='RESTORE'
        if s.message:
            for line in s.message.splitlines():layout.label(text=line[:120])
        if s.recovery_path:layout.prop(s,'recovery_path',text='캡처 진단 보존')
