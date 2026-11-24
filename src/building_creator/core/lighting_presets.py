"""Serializable lighting templates; applying never adopts another scene's ID."""
from copy import deepcopy
import json
from building_creator.core.scene_look import SceneLookDocument,lighting_enabled
from building_creator.core.values import new_id,validate_id,canonical_json,digest

FORMAT='org.buildingcreator.lighting_preset'
VERSION='1.0.0'
LIGHT_FIELDS={'preset','hdri','rotation','strength','sun_energy','sun_angle','sun_rotation','sun_enabled','hdri_source','color'}
ROOT_FIELDS={'format','version','look_id','revision','active','lighting_active','lighting','compositing','extensions'}
BINDING='org.buildingcreator.lighting_preset'

def _fields(names):
    return dict.fromkeys(names.split())

# Only declared binding fields may be discarded. Unknown data attached to
# a particular frame, image or provider cannot safely be moved to another look.
_REF = dict(_fields('image_id sha256 space alpha layer channel'), size=[None])
_CHANNELS = {'*': _REF}
_PREPARED = dict(_fields('version tree_id sha256'), inputs=_CHANNELS)
_RATE = _fields('fps fps_base')
_FRAME = dict(_fields('frame source_set_id'), inputs=_CHANNELS, prepared_tail=_PREPARED, extensions={})
_BINDINGS = {
    'inputs': {'*': _REF, 'EXPOSED_FULL': dict(_REF, background_response_ev=None)},
    'tail_inputs': [dict(_fields('source_id layer'), node_path=[None], inputs=_CHANNELS)],
    'prepared_tail': _PREPARED,
    'capture': dict(_fields('version mode source_set_id engine layer frame subframe output output_scene_id source_frame source_subframe'),
                    size=[None], frame_rate=_RATE, sequence_frame=_fields('version source_set_id frame')),
    'sequence': dict(_fields('version start end step'), frame_rate=_RATE, frames=[_FRAME], extensions={}),
}

def _has_bound_records(compositing):
    return any(key in compositing and compositing[key] != ([] if isinstance(schema,list) else {})
               for key,schema in _BINDINGS.items())

def _check_binding(value,schema,path):
    if isinstance(schema,dict) and isinstance(value,dict):
        for key,item in value.items():
            if key not in schema and '*' not in schema:break
            _check_binding(item,schema.get(key,schema.get('*')),path+'.'+key)
        else:return
    elif isinstance(schema,list) and isinstance(value,list):
        for i,item in enumerate(value):_check_binding(item,schema[0],f'{path}[{i}]')
        return
    elif schema is None and not isinstance(value,(dict,list)):return
    raise ValueError('장면에 연결된 합성의 미지 데이터를 먼저 보존하세요: '+path)

def known_binding(v):
    if not isinstance(v,dict) or set(v)!={'version','preset_id','hash'} or type(v.get('version')) is not int or v['version']!=1:return False
    try:validate_id(v.get('preset_id'),'lpreset')
    except ValueError:return False
    return isinstance(v.get('hash'),str) and len(v['hash'])==64 and all(c in '0123456789abcdef' for c in v['hash'])

def merge_opaque(target,source,path):
    """Never choose one of two incompatible opaque records by import order."""
    for key,v in source.items():
        if key not in target:target[key]=deepcopy(v)
        elif isinstance(target[key],dict) and isinstance(v,dict):merge_opaque(target[key],v,path+'.'+key)
        elif target[key]!=v:raise ValueError('미지 데이터 충돌을 자동 덮어쓰지 않습니다: '+path+'.'+key)


def compositing_opaque(value):
    """A lighting template never transports another frame's plate bindings."""
    from building_creator.core.compositing import defaults,ROLES,EXPOSURE_VERSION
    schema=defaults();schema['scope']='BACKGROUND'
    portable=dict(value)
    for key,binding in _BINDINGS.items():
        if key not in portable:continue
        if key=='sequence' and portable[key] and value.get('composition_version')!='1.5.0':
            raise ValueError('이전 합성의 미지 sequence 데이터를 먼저 보존하세요.')
        if key=='inputs' and isinstance(portable[key],dict):
            if 'EXPOSED_FULL' in portable[key] and value.get('composition_version') != EXPOSURE_VERSION:
                raise ValueError('이전 합성의 미지 EXPOSED_FULL 입력을 먼저 보존하세요.')
            allowed=set(ROLES)|({'EXPOSED_FULL'} if value.get('composition_version') == EXPOSURE_VERSION else set())
            if set(portable[key])-allowed:
                raise ValueError('미지 합성 입력 역할을 먼저 보존하세요.')
        _check_binding(portable.pop(key),binding,key)
    def unknown(record,known):
        out={}
        for k,v in record.items():
            if k not in known:out[k]=deepcopy(v)
            elif isinstance(v,dict) and isinstance(known[k],dict):
                nested=unknown(v,known[k])
                if nested:out[k]=nested
            elif isinstance(known[k],dict) or isinstance(v,dict):
                raise ValueError('합성의 미지 데이터 형식을 먼저 보존하세요: '+k)
        return out
    return unknown(portable,schema)

class LightingPreset:
    def __init__(self,data,*,raw=None):
        self.data=deepcopy(data);self._raw=raw;canonical_json(self.data)
        self.read_only=self.data.get('format')!=FORMAT or self.data.get('version')!=VERSION
        if self.read_only:return
        validate_id(self.data['preset_id'],'lpreset')
        if not isinstance(self.data.get('name'),str) or not self.data['name'].strip() or len(self.data['name'])>120:raise ValueError('조명 프리셋 이름을120자 안으로 지정하세요.')
        doc=SceneLookDocument(self.data['look']);self.read_only=doc.read_only
        # A previously serialized scene-bound preset remains available for
        # exact archival round trips, without applying or rewriting its records.
        if not self.read_only and _has_bound_records(doc.data['compositing']):
            self.read_only=True
        if not self.read_only and not lighting_enabled(doc):raise ValueError('비활성 조명/복원 명령을 조명 프리셋으로 저장하지 않습니다.')
    @classmethod
    def capture(cls,document,name):
        if document.read_only:raise ValueError('지원하지 않는 조명 형식은 새 프리셋으로 저장하지 않습니다.')
        look=deepcopy(document.data)
        if look['version'] in ('1.2.0','1.3.0','1.4.0','1.5.0','1.6.0','1.7.0'):
            if not lighting_enabled(document):raise ValueError('비활성 조명을 프리셋으로 저장하지 않습니다.')
            look['compositing']={'enabled':False,'scope':'BACKGROUND',**compositing_opaque(look['compositing'])};look['version']='1.1.0';look.pop('lighting_active')
        elif _has_bound_records(look['compositing']):
            raise ValueError('이전 조명 기록의 장면 연결 데이터를 먼저 보존하세요.')
        return cls({'format':FORMAT,'version':VERSION,'preset_id':new_id('lpreset'),'name':name,'look':look,'extensions':{}})
    @classmethod
    def loads(cls,raw):
        def unique(pairs):
            out={}
            for k,v in pairs:
                if k in out:raise ValueError('중복 조명 프리셋 JSON 키: '+k)
                out[k]=v
            return out
        return cls(json.loads(raw,object_pairs_hook=unique),raw=raw)
    @property
    def hash(self):return digest(self.data)
    def dumps(self):return self._raw if self.read_only and self._raw is not None else canonical_json(self.data)
    def apply(self,base,*,resolved_hdri=None):
        """Resource I/O stays outside Core; current scene identity stays here."""
        if self.read_only or base.read_only:raise ValueError('지원하지 않는 조명 프리셋/장면 형식은 읽기 전용입니다.')
        source=SceneLookDocument(self.data['look']);lighting=deepcopy(source.data['lighting'])
        for key in set(lighting)-LIGHT_FIELDS:
            if key in base.data['lighting'] and base.data['lighting'][key]!=lighting[key]:raise ValueError('미지 조명 설정 충돌: lighting.'+key)
        if resolved_hdri is not None:
            if not lighting['hdri']:raise ValueError('HDRI가 없는 프리셋에 파일을 추측해 연결하지 않습니다.')
            lighting['hdri']=resolved_hdri
        # A1.0 template has no persisted content binding; the boundary must
        # explicitly resolve/verify it before producing a1.1 authoring document.
        if lighting['hdri'] and not lighting.get('hdri_source'):raise ValueError('이전 HDRI 프리셋의 원본 내용 검증이 필요합니다.')
        lighting.setdefault('hdri_source',None);lighting.setdefault('sun_enabled',True);result=base.controls(lighting)
        def merge(d):
            merge_opaque(d,{k:v for k,v in source.data.items() if k not in ROOT_FIELDS},'look')
            extensions=deepcopy(source.data.get('extensions',{}))
            if known_binding(extensions.get(BINDING)):extensions.pop(BINDING)
            merge_opaque(d.setdefault('extensions',{}),extensions,'extensions')
            # Compositing does not become an enabled side effect of loading a
            # lighting preset. Unknown disabled settings remain forward data.
            comp=source.data['compositing']
            if comp.get('enabled'):raise ValueError('조명 프리셋으로 검증되지 않은 합성을 활성화하지 않습니다.')
            merge_opaque(d['compositing'],compositing_opaque(comp),'compositing')
        return result.edited(merge)
