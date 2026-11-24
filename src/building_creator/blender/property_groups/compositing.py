"""Editable UI inputs; SceneLook remains the single saved authority."""
import bpy
from bpy.props import BoolProperty,EnumProperty,FloatProperty,FloatVectorProperty,IntProperty,PointerProperty,StringProperty


class BCCompositorEffects(bpy.types.PropertyGroup):
    ev:FloatProperty(name='노출 EV',default=0.,min=-16.,max=16.)
    temperature:FloatProperty(name='색온도',default=6500.,min=1000.,max=40000.)
    tint:FloatProperty(name='색조',default=10.,min=-100.,max=100.)
    contrast:FloatProperty(name='대비',default=0.,min=-100.,max=100.)
    saturation:FloatProperty(name='채도',default=1.,min=0.,max=4.)
    shadows:FloatVectorProperty(name='그림자 보정',size=3,subtype='COLOR',default=(0,0,0),min=0,max=4)
    highlights:FloatVectorProperty(name='밝은 영역 배율',size=3,subtype='COLOR',default=(1,1,1),min=0,max=4)
    fog_enabled:BoolProperty(name='거리 안개')
    fog_start:FloatProperty(name='시작 거리',default=10.,min=0,max=1e6,unit='LENGTH')
    fog_end:FloatProperty(name='끝 거리',default=100.,min=0,max=1e6,unit='LENGTH')
    fog_density:FloatProperty(name='밀도',default=1.,min=0,max=20.)
    fog_color:FloatVectorProperty(name='안개 색',size=3,subtype='COLOR',default=(.6,.7,.8),min=0,max=4)
    fog_sky:BoolProperty(name='하늘 포함')
    outline_enabled:BoolProperty(name='윤곽선')
    outline_thickness:IntProperty(name='두께 · 최종 픽셀',default=1,min=1,max=16)
    outline_strength:FloatProperty(name='윤곽선 강도',default=1,min=0,max=1)
    outline_color:FloatVectorProperty(name='윤곽선 색',size=3,subtype='COLOR',default=(0,0,0),min=0,max=4)
    outline_depth:BoolProperty(name='깊이 경계',default=True)
    outline_normal:BoolProperty(name='노멀 경계',default=True)
    outline_depth_scale:FloatProperty(name='깊이 민감도',default=1,min=0,max=100)
    outline_normal_scale:FloatProperty(name='노멀 민감도',default=1,min=0,max=100)
    outline_fade_start:FloatProperty(name='감쇠 시작',default=50,min=0,max=1e6,unit='LENGTH')
    outline_fade_end:FloatProperty(name='감쇠 끝',default=200,min=0,max=1e6,unit='LENGTH')
    paint_enabled:BoolProperty(name='Kuwahara 회화 효과')
    paint_radius:FloatProperty(name='반경 · 최종 픽셀',default=6,min=1,max=64)
    paint_anisotropic:BoolProperty(name='방향성',default=True)
    paint_uniformity:IntProperty(name='균일도',default=4,min=1,max=16)
    paint_eccentricity:FloatProperty(name='방향 편향',default=1,min=0,max=2)
    paint_sharpness:FloatProperty(name='선명도',default=1,min=.01,max=16)
    paint_mix:FloatProperty(name='혼합',default=1,min=0,max=1)
    glow_enabled:BoolProperty(name='발광')
    glow_threshold:FloatProperty(name='밝기 기준',default=1,min=0,max=1e4)
    glow_smoothness:FloatProperty(name='경계 부드러움',default=.1,min=0,max=1)
    glow_size:FloatProperty(name='번짐 크기',default=.5,min=0,max=1)
    glow_strength:FloatProperty(name='발광 강도',default=1,min=0,max=100)
    glow_color:FloatVectorProperty(name='발광 색',size=3,subtype='COLOR',default=(1,1,1),min=0,max=4)


class BCCompositorSettings(bpy.types.PropertyGroup):
    scene:PointerProperty(type=bpy.types.Scene,options={'SKIP_SAVE'})
    vfx_collection:PointerProperty(name='명시적 VFX 컬렉션',type=bpy.types.Collection)
    layer:StringProperty(name='렌더 레이어')
    isolated_output:BoolProperty(name='독립 결과 장면 · 기존 VFX 합성 보존',default=False)
    capture_mode:EnumProperty(name='캡처 범위',items=[('FRAME','현재 프레임',''),('RANGE','프레임 범위','')],default='FRAME')
    background_response:BoolProperty(name='선택 EV의 배경 응답도 실제 캡처',default=False,
        description='EEVEE 고정 프레임 · Emission 배경/World만 지원 · 장면 렌더 1회 추가')
    background_response_ev:FloatProperty(name='측정할 배경 EV',default=1.,min=-16.,max=16.,
        description='0을 제외한 측정 EV. 배경 노출만 이 EV로 맞추면 실제 응답 입력 사용')
    frame_start:IntProperty(name='시작',default=1,min=-1048574,max=1048574)
    frame_end:IntProperty(name='끝',default=120,min=-1048574,max=1048574)
    frame_step:IntProperty(name='간격',default=1,min=1,max=1048574)
    preview_frame:IntProperty(name='결과 프레임',default=1,min=-1048574,max=1048574)
    preview_scale:FloatProperty(name='미리보기 해상도',subtype='FACTOR',min=.125,max=1.,default=.5,
                                description='원본 대비 합성 미리보기의 가로·세로 배율')
    output_directory:StringProperty(name='시퀀스 저장 폴더',subtype='DIR_PATH')
    scaled_preview_png:StringProperty(subtype='FILE_PATH',options={'SKIP_SAVE'})
    preset:EnumProperty(name='합성 프리셋',items=[('NEUTRAL','중립',''),('ANIME_CLEAR','애니메이션 · 선명',''),('PAINTERLY_BACKGROUND','회화 배경',''),('REALISTIC_DAY','사실적 낮',''),('REALISTIC_NIGHT','사실적 밤','')],default='NEUTRAL')
    scope:EnumProperty(name='편집 범위',items=[('BACKGROUND','배경 전용',''),('VFX','VFX 발광 · 실제 분리 입력',''),('GLOBAL','전체 화면 · VFX 포함','')],default='BACKGROUND')
    effect:EnumProperty(name='효과',items=[('color','노출 · 색',''),('fog','거리 안개',''),('outline','윤곽선',''),('paint','회화 효과',''),('glow','발광','')],default='color')
    background:PointerProperty(type=BCCompositorEffects)
    whole:PointerProperty(type=BCCompositorEffects)
    vfx:PointerProperty(type=BCCompositorEffects)
    message:StringProperty()
    recovery_path:StringProperty(subtype='DIR_PATH')


def effect_values(s):
    from building_creator.core.compositing import effects
    value=effects()
    for key in value['color']:value['color'][key]=list(getattr(s,key)) if key in ('shadows','highlights') else getattr(s,key)
    for group in ('fog','outline','paint','glow'):
        for key in value[group]:
            field=group+'_'+('sky' if group=='fog' and key=='include_sky' else key)
            current=getattr(s,field);value[group][key]=list(current) if key=='color' else current
    return value


def assign_effects(s,value):
    for key,v in value['color'].items():
        if hasattr(s,key):setattr(s,key,v)
    for group in ('fog','outline','paint','glow'):
        for key,v in value[group].items():
            field=group+'_'+('sky' if group=='fog' and key=='include_sky' else key)
            if hasattr(s,field):setattr(s,field,v)


def assign_glow(s,value):
    for key,v in value.items():
        if hasattr(s,'glow_'+key):setattr(s,'glow_'+key,v)


CLASSES=(BCCompositorEffects,BCCompositorSettings)


def settings(scene):
    """Transient per-scene UI values live outside native Scene undo data.

    A Scene-owned widget edit pushes the *preview graph* into the undo stack
    before confirmation. WindowManager inputs do not create that snapshot;
    only the authoritative SceneLook publication is an undoable scene change.
    """
    wm=bpy.context.window_manager
    matches=[row for row in wm.bc_compositor_inputs if row.scene==scene]
    if len(matches)>1:raise ValueError('장면의 합성 UI 입력이 중복됐습니다. 기존 입력을 먼저 보존하세요.')
    if matches:return matches[0]
    row=wm.bc_compositor_inputs.add();row.scene=scene
    from building_creator.blender.adapters.scene_look import load_look
    doc=load_look(scene)
    if doc and not doc.read_only and doc.data['version'] in ('1.2.0','1.3.0','1.4.0','1.5.0','1.6.0','1.7.0'):
        c=doc.data['compositing'];row.preset=c['preset'];assign_effects(row.background,c['background']);assign_effects(row.whole,c['global']);assign_glow(row.vfx,c['vfx_glow']);row.layer=c.get('capture',{}).get('layer','');row.vfx_collection=scene.get('bc_compositor_vfx_collection');row.isolated_output=bool(c.get('prepared_tail'))
        measured=c.get('inputs',{}).get('EXPOSED_FULL',{}).get('background_response_ev')
        row.background_response=measured is not None
        if measured is not None:row.background_response_ev=measured
        from building_creator.core.compositor_sequence import is_sequence
        row.preview_scale=c['preview_scale']
        if is_sequence(c):
            sequence=c['sequence'];row.isolated_output=True;row.capture_mode='RANGE';row.frame_start=sequence['start'];row.frame_end=sequence['end'];row.frame_step=sequence['step'];row.preview_frame=sequence['start']
    return row


def clear_ui():
    for wm in bpy.data.window_managers:
        if hasattr(wm,'bc_compositor_inputs'):wm.bc_compositor_inputs.clear()
