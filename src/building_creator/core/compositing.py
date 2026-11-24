"""Pure compositing controls, explicit plate contracts and neutral recomposition.

This is data for the existing SceneLook authority, never a second scene model.
Lighting, output display transforms and captured linear-image corrections remain
separate. A caller must supply real inputs; a missing background is not replaced
with the whole scene.
"""
from copy import deepcopy
import math

from building_creator.core.values import canonical_json,validate_id

VERSION='1.5.0'
EXPOSURE_VERSION='1.6.0'
SUPPORTED_VERSIONS=('1.0.0','1.1.0','1.2.0','1.3.0','1.4.0',VERSION,EXPOSURE_VERSION)
PRESETS=('NEUTRAL','ANIME_CLEAR','PAINTERLY_BACKGROUND','REALISTIC_DAY','REALISTIC_NIGHT')
ROLES=('FULL','BACKGROUND','TRANSMITTANCE','BG_DEPTH','BG_NORMAL','BG_MASK','FULL_DEPTH','FULL_NORMAL','FULL_MASK','EMISSION')


def effects():
    return {'color':{'ev':0.,'temperature':6500.,'tint':10.,'contrast':0.,'saturation':1.,'shadows':[0.,0.,0.],'highlights':[1.,1.,1.]},
            'fog':{'enabled':False,'start':10.,'end':100.,'density':1.,'color':[.6,.7,.8],'include_sky':False},
            'outline':{'enabled':False,'thickness':1,'strength':1.,'color':[0.,0.,0.],'depth':True,'normal':True,'depth_scale':1.,'normal_scale':1.,'fade_start':50.,'fade_end':200.},
            'paint':{'enabled':False,'radius':6.,'anisotropic':True,'uniformity':4,'eccentricity':1.,'sharpness':1.,'mix':1.},
            'glow':{'enabled':False,'threshold':1.,'smoothness':.1,'size':.5,'strength':1.,'color':[1.,1.,1.]}}


def defaults():
    return {'composition_version':VERSION,'enabled':False,'mode':'SEPARATED','preset':'NEUTRAL','background':effects(),'global':effects(),
            'vfx_glow':effects()['glow'],'inputs':{},'tail_inputs':[],'prepared_tail':{},'sequence':{},'external_glow':False,'preview_scale':.5,'extensions':{}}


def _number(record,key,lo,hi):
    v=record.get(key)
    if type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi:raise ValueError('합성 값 범위 밖: '+key)


def _boolean(record,key):
    if type(record.get(key)) is not bool:raise ValueError('합성 참/거짓 선택을 명시하세요: '+key)


def _rgb(record,key,hi=4.):
    v=record.get(key)
    if not isinstance(v,list) or len(v)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) or not 0<=x<=hi for x in v):raise ValueError('유한한 합성 RGB가 필요합니다: '+key)


def validate_effects(value):
    for key in effects():
        if not isinstance(value.get(key),dict):raise ValueError('합성 효과 설정이 없습니다: '+key)
    c=value['color']
    for key,lo,hi in (('ev',-16.,16.),('temperature',1000.,40000.),('tint',-100.,100.),('contrast',-100.,100.),('saturation',0.,4.)):_number(c,key,lo,hi)
    _rgb(c,'shadows');_rgb(c,'highlights')
    for key in ('fog','outline','paint','glow'):_boolean(value[key],'enabled')
    f=value['fog'];_boolean(f,'include_sky');_number(f,'start',0.,1e6);_number(f,'end',0.,1e6);_number(f,'density',0.,20.);_rgb(f,'color')
    if f['end']<=f['start']:raise ValueError('안개 끝 거리는 시작 거리보다 커야 합니다.')
    o=value['outline']
    for key in ('depth','normal'):_boolean(o,key)
    if type(o.get('thickness')) is not int or not 1<=o['thickness']<=16:raise ValueError('윤곽선 두께는1–16픽셀입니다.')
    for key,lo,hi in (('strength',0.,1.),('depth_scale',0.,100.),('normal_scale',0.,100.),('fade_start',0.,1e6),('fade_end',0.,1e6)):_number(o,key,lo,hi)
    if o['enabled'] and not (o['depth'] or o['normal']):raise ValueError('윤곽선의 깊이 또는 노멀 경계를 명시하세요.')
    if o['fade_end']<=o['fade_start']:raise ValueError('윤곽선 감쇠 끝은 시작보다 커야 합니다.')
    _rgb(o,'color')
    p=value['paint'];_boolean(p,'anisotropic')
    for key,lo,hi in (('radius',1.,64.),('eccentricity',0.,2.),('sharpness',.01,16.),('mix',0.,1.)):_number(p,key,lo,hi)
    if type(p.get('uniformity')) is not int or not 1<=p['uniformity']<=16:raise ValueError('회화 균일도는1–16입니다.')
    validate_glow(value['glow'])


def validate_glow(g):
    _boolean(g,'enabled');_rgb(g,'color')
    for key,lo,hi in (('threshold',0.,1e4),('smoothness',0.,1.),('size',0.,1.),('strength',0.,100.)):_number(g,key,lo,hi)


def active(value):
    """Neutral knobs do not demand an otherwise absent background plate."""
    base=effects()
    return any(value['color'][k]!=v for k,v in base['color'].items()) or any(value[k]['enabled'] and (k!='paint' or value[k]['mix']>0) for k in ('fog','outline','paint','glow'))


def uses_exposure_response(config):
    """The extra native frame is valid for one measured background correction."""
    if config.get('composition_version') != EXPOSURE_VERSION or config['mode'] != 'SEPARATED':
        return False
    ref = config.get('inputs', {}).get('EXPOSED_FULL')
    if not ref:
        return False
    background = config['background']
    color = background['color']
    measured = ref.get('background_response_ev')
    ev = color.get('ev')
    if type(measured) not in (int, float) or type(ev) not in (int, float) or not math.isclose(ev, measured, rel_tol=0.0, abs_tol=1e-5):
        return False
    neutral = effects()['color']
    return (all(color[key] == value for key, value in neutral.items() if key != 'ev')
            and not any(background[key]['enabled'] for key in ('fog', 'outline', 'paint', 'glow')))


def validate_exposure_response(config):
    inputs = config.get('inputs', {})
    if not isinstance(inputs, dict):
        raise ValueError('합성 입력 목록을 확인하세요.')
    ref = inputs.get('EXPOSED_FULL')
    if config['composition_version'] != EXPOSURE_VERSION:
        if 'EXPOSED_FULL' in inputs and config.get('enabled'):
            raise ValueError('노출 응답 입력에는 합성 형식 1.6이 필요합니다.')
        return
    capture = config.get('capture', {})
    if (not isinstance(ref, dict) or not isinstance(capture, dict) or capture.get('mode') != 'FIXED_FRAME'
            or capture.get('engine') != 'BLENDER_EEVEE' or config.get('sequence')
            or 'sequence_frame' in capture):
        raise ValueError('노출 응답에는 실제 Eevee 단일 프레임 캡처가 필요합니다.')
    _number(ref, 'background_response_ev', -16., 16.)
    if (ref['background_response_ev'] == 0 or ref.get('channel') != 'Combined'
            or ref.get('layer') != capture.get('layer') or ref.get('alpha') != 'PREMULTIPLIED'):
        raise ValueError('노출 응답의 EV·레이어·RGBA 입력이 캡처와 다릅니다.')


def required_inputs(config):
    roles={'FULL'}
    if uses_exposure_response(config):roles.add('EXPOSED_FULL')
    if config['mode']=='SEPARATED':roles.update(('BACKGROUND','TRANSMITTANCE'))
    elif active(config['background']):raise ValueError('배경 전용 보정에는 실제 분리 배경 입력이 필요합니다. 전체 화면으로 대체하지 않습니다.')
    for scope in ('background','global'):
        v=config[scope];prefix='BG_' if scope=='background' else 'FULL_'
        if v['fog']['enabled']:roles.add(prefix+'DEPTH');roles.add(prefix+'MASK')
        if v['outline']['enabled']:
            roles.update((prefix+'DEPTH',prefix+'MASK'))
            if v['outline']['normal']:roles.add(prefix+'NORMAL')
    if config['vfx_glow']['enabled']:roles.add('EMISSION')
    return roles


def validate(config,*,require_inputs=True):
    canonical_json(config)
    if config.get('composition_version') not in SUPPORTED_VERSIONS:raise ValueError('미지원 합성 기록은 원본을 보존합니다.')
    validate_exposure_response(config)
    if config['composition_version']=='1.5.0':
        if not isinstance(config.get('sequence',{}),dict):raise ValueError('명시적 시퀀스 기록이 잘못됐습니다.')
        if config.get('sequence'):
            from building_creator.core.compositor_sequence import validate_sequence
            validate_sequence(config,require_inputs=require_inputs);return
    tails=config.get('tail_inputs',[])
    if not isinstance(tails,list) or tails and config['composition_version'] not in ('1.1.0','1.2.0','1.3.0','1.4.0','1.5.0',EXPOSURE_VERSION):raise ValueError('보조 합성 입력에는 새 공개 형식이 필요합니다.')
    ids=set();paths=set()
    for item in tails:
        validate_id(item.get('source_id'),'csrc');path=item.get('node_path');channels=item.get('inputs')
        if not isinstance(path,list) or not path or any(type(i) is not int or i<0 for i in path) or tuple(path) in paths or item['source_id'] in ids:raise ValueError('보조 입력의 ID·노드 경로가 누락·중복됐습니다.')
        if not isinstance(item.get('layer'),str) or not item['layer'] or not isinstance(channels,dict) or not channels or any(not isinstance(k,str) or not k for k in channels):raise ValueError('보조 입력의 실제 레이어·소켓이 필요합니다.')
        for channel,ref in channels.items():
            if ref.get('layer')!=item['layer'] or ref.get('channel')!=('Combined' if channel=='Image' else channel) or ref.get('alpha')!=('PREMULTIPLIED' if channel=='Image' else 'DATA'):raise ValueError('보조 입력의 실제 출력 소켓·레이어·알파 의미가 다릅니다: '+item['source_id']+' / '+channel)
        ids.add(item['source_id']);paths.add(tuple(path))
    for k in ('enabled','external_glow'):_boolean(config,k)
    if config.get('mode') not in ('SEPARATED','COMBINED') or config.get('preset') not in PRESETS:raise ValueError('합성 입력 방식과 프리셋을 명시하세요.')
    _number(config,'preview_scale',.125,1.)
    for scope in ('background','global'):validate_effects(config[scope])
    validate_glow(config['vfx_glow'])
    if 'capture' in config:
        c=config['capture']
        if not isinstance(c,dict) or c.get('version') not in (1,2) or c.get('mode')!='FIXED_FRAME':raise ValueError('미지원 합성 캡처 기록은 보존합니다.')
        validate_id(c.get('source_set_id'),'cset')
        if c.get('engine') not in ('BLENDER_EEVEE','CYCLES') or not isinstance(c.get('layer'),str) or not c['layer'] or type(c.get('frame')) is not int:raise ValueError('캡처의 실제 엔진·레이어·프레임을 명시하세요.')
        _number(c,'subframe',0.,1.)
        if c['version']==2:
            if config['composition_version'] not in ('1.2.0','1.3.0','1.4.0','1.5.0',EXPOSURE_VERSION) or c.get('output')!='ISOLATED':raise ValueError('독립 결과 장면에는 새 합성 형식과 명시적 출력 선택이 필요합니다.')
            validate_id(c.get('output_scene_id'),'cscene')
            size=c.get('size')
            if not isinstance(size,list) or len(size)!=2 or any(type(v) is not int or not 1<=v<=32768 for v in size):raise ValueError('독립 결과 장면의 실제 영역이 필요합니다.')
            if config['composition_version']=='1.5.0' and 'sequence_frame' in c:
                from building_creator.core.values import stable_id
                marker=c['sequence_frame']
                if not isinstance(marker,dict) or marker.get('version')!=1 or type(marker.get('frame')) is not int or marker.get('frame')!=c['frame']:raise ValueError('파생 프레임의 명시적 시퀀스 참조가 다릅니다.')
                validate_id(marker.get('source_set_id'),'cset')
                if c['source_set_id']!=stable_id('cset',marker['source_set_id'],str(c['frame'])):raise ValueError('파생 프레임의 안정적 소스 ID가 다릅니다.')
    prepared=config.get('prepared_tail',{})
    if not isinstance(prepared,dict):raise ValueError('준비된 합성 입력 기록이 잘못됐습니다.')
    if prepared:
        if config['composition_version'] not in ('1.2.0','1.3.0','1.4.0','1.5.0',EXPOSURE_VERSION) or config.get('capture',{}).get('version')!=2 or tails:raise ValueError('준비된 꼬리는 명시적 독립 결과 경로로만 사용합니다.')
        if prepared.get('version')==2 and config['composition_version'] not in ('1.3.0','1.4.0','1.5.0',EXPOSURE_VERSION):raise ValueError('제공자 출력 기본 설정에는 새 공개 합성 형식이 필요합니다.')
        if prepared.get('version')==3 and config['composition_version'] not in ('1.4.0','1.5.0',EXPOSURE_VERSION):raise ValueError('캡처한 출력 색 관리에는 새 공개 합성 형식이 필요합니다.')
        validate_id(prepared.get('tree_id'),'ctail')
        if prepared.get('version') not in (1,2,3) or not isinstance(prepared.get('sha256'),str) or len(prepared['sha256'])!=64 or any(c not in '0123456789abcdef' for c in prepared['sha256']) or not isinstance(prepared.get('inputs'),dict):raise ValueError('준비된 합성의 실제 내용 참조가 필요합니다.')
    elif config.get('capture',{}).get('version')==2:raise ValueError('독립 결과 장면의 준비된 실제 꼬리가 없습니다.')
    if not config['enabled']:return
    needed=required_inputs(config);inputs=config.get('inputs')
    if not isinstance(inputs,dict):raise ValueError('명시적 합성 입력이 필요합니다.')
    if not require_inputs:return
    missing=needed-set(inputs)
    if missing:raise ValueError('실제 합성 입력이 없습니다: '+', '.join(sorted(missing)))
    domain=None
    all_inputs=list(inputs.items())+[(item['source_id']+'/'+channel,ref) for item in tails for channel,ref in item['inputs'].items()]+[('PREPARED/'+key,ref) for key,ref in prepared.get('inputs',{}).items()]
    for role,ref in all_inputs:
        auxiliary='/' in role
        measured_exposure = role == 'EXPOSED_FULL' and config['composition_version'] == EXPOSURE_VERSION
        if not auxiliary and role not in ROLES and not measured_exposure:raise ValueError('미지원 입력의 의미를 추측하지 않습니다: '+role)
        validate_id(ref.get('image_id'),'cimg')
        if not isinstance(ref.get('sha256'),str) or len(ref['sha256'])!=64 or any(c not in '0123456789abcdef' for c in ref['sha256']):raise ValueError('합성 입력의 실제 내용 확인값이 필요합니다: '+role)
        size=ref.get('size')
        if not isinstance(size,list) or len(size)!=2 or any(type(v) is not int or not 1<=v<=32768 for v in size):raise ValueError('합성 입력 해상도가 잘못됐습니다: '+role)
        if ref.get('space')!='SCENE_LINEAR' or ref.get('alpha') not in ('PREMULTIPLIED','DATA'):raise ValueError('합성 입력의 선형 색/알파 계약이 다릅니다: '+role)
        if not auxiliary and ref['alpha']!=('PREMULTIPLIED' if role in ('FULL','BACKGROUND','EMISSION','EXPOSED_FULL') else 'DATA'):raise ValueError('합성 역할의 알파 의미가 다릅니다: '+role)
        if role in needed or role=='EXPOSED_FULL' or auxiliary:
            if domain is not None and domain!=size:raise ValueError('합성 입력의 해상도/영역이 다릅니다: '+role)
            domain=size
    if config.get('capture',{}).get('version')==2 and domain!=config['capture']['size']:raise ValueError('독립 결과 장면과 실제 입력의 해상도/영역이 다릅니다.')


def preset(name,previous=None,*,external_glow=False):
    if name not in PRESETS:raise ValueError('알 수 없는 합성 프리셋입니다.')
    result=deepcopy(previous) if previous is not None else defaults()
    # Presets update declared controls only; opaque fields remain intact.
    styles=effects()
    if name=='ANIME_CLEAR':styles['color'].update(contrast=12.,saturation=1.15);styles['outline']['enabled']=True
    elif name=='PAINTERLY_BACKGROUND':styles['paint']['enabled']=True;styles['color'].update(contrast=4.,saturation=1.05)
    elif name=='REALISTIC_DAY':styles['color'].update(ev=.2,temperature=6200.);styles['fog'].update(enabled=True,start=30.,end=250.,density=.35)
    elif name=='REALISTIC_NIGHT':styles['color'].update(ev=-.5,temperature=8000.);styles['glow'].update(enabled=not external_glow,threshold=1.5,strength=.4)
    def update(target,values):
        for k,v in values.items():
            if isinstance(v,dict):update(target.setdefault(k,{}),v)
            else:target[k]=deepcopy(v)
    update(result['background'],styles);update(result['global'],effects());update(result['vfx_glow'],effects()['glow']);result.update(preset=name,external_glow=external_glow)
    return result


def recompose(background,corrected,full,transmission):
    """Reference scene-linear residual composition, including alpha coverage.

    RGB transmission is an independently rendered plate, not an object mask.
    A neutral background returns the exact original full input, including HDR
    emission, partial transparency, volume scatter and negative residuals.
    """
    if any(len(v)!=4 for v in (background,corrected,full)) or len(transmission)!=3:raise ValueError('RGBA 입력과 RGB 투과가 필요합니다.')
    if any(type(v) not in (int,float) or not math.isfinite(v) for row in (background,corrected,full,transmission) for v in row):raise ValueError('합성 픽셀은 유한한 값이어야 합니다.')
    if any(not 0<=v<=1 for v in transmission) or any(not 0<=v[3]<=1 for v in (background,corrected,full)):raise ValueError('유효한 투과/알파 범위가 필요합니다.')
    if background==corrected:return list(full)
    rgb=[full[i]+transmission[i]*(corrected[i]-background[i]) for i in range(3)]
    if background[3]==corrected[3]:return rgb+[full[3]]
    coverage=(1-full[3])/(1-background[3]) if background[3]<1 else 1.
    if not 0<=coverage<=1:raise ValueError('분리 입력의 알파/가림 관계가 일치하지 않습니다.')
    return rgb+[full[3]+coverage*(corrected[3]-background[3])]
