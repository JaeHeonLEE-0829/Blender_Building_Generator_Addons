"""User village library. Source bundles are immutable and never managed cache."""
from pathlib import Path
import hashlib,json,os
from dataclasses import dataclass,field
import bpy
from building_creator.core.values import canonical_json,digest
from building_creator.application.commands.village import FORMAT

LIMIT=128*1024**2

def directory():
    return Path(bpy.utils.user_resource('CONFIG',path='building_creator/villages'))

class _VerifiedTransport(dict):
    __slots__=('_verified_sha256','_verified_payload')

    def __init__(self,data,sha256):
        super().__init__(data)
        self._verified_sha256=sha256
        self._verified_payload=data['payload']


def _file_sha256(path):
    with path.open('rb') as handle:
        return hashlib.file_digest(handle,'sha256').hexdigest()


def _decode_transport(raw):
    def unique(items):
        out={}
        for k,v in items:
            if k in out:raise ValueError('마을 묶음의 중복 JSON 키: '+k)
            out[k]=v
        return out
    if len(raw)>LIMIT:raise ValueError('마을 묶음은 128MiB 이하로 저장하세요.')
    v=json.loads(raw.decode('utf8'),object_pairs_hook=unique)
    if v.get('format')!=FORMAT or v.get('version') not in ('1.0.0','1.1.0','1.2.0','1.3.0','1.4.0','1.5.0','1.6.0','1.7.0','1.8.0'):raise ValueError('지원하지 않는 마을 묶음 형식입니다. 원본을 유지합니다.')
    if digest(v['payload'])!=v['sha256']:raise ValueError('마을 묶음 내용 해시가 다릅니다.')
    return _VerifiedTransport(v,v['sha256'])


def decode(raw):
    return validate_transport(_decode_transport(raw))


def validate_transport(v):
    _source_documents(v)
    return v


def _source_documents(v):
    """Complete resource, environment, city and blueprint validation after transport integrity."""
    if v['version']=='1.2.0' or (v['version'] in ('1.3.0','1.4.0','1.5.0','1.6.0','1.7.0','1.8.0') and 'resources' in v['payload']):
        from building_creator.application.commands.village_resources import validate
        validate(v['payload'].get('resources'))
    if v['version']=='1.4.0' or (v['version'] in ('1.5.0','1.6.0','1.7.0','1.8.0') and 'texture_resources' in v['payload']):
        from building_creator.application.commands.village_textures import validate
        active=v['payload']['city']['designs'];sources=v['payload']['blueprints']
        validate(v['payload'].get('texture_resources'),{bid:sources[bid] for bid in active},allow_unused=bool(set(sources)-set(active)))
    elif 'texture_resources' in v['payload']:raise ValueError('표면 텍스처 원본에는 명시적인1.4 묶음 형식이 필요합니다.')
    if any(v['payload']['blueprints'][bid].get('generator',{}).get('generator_api_version')==5 for bid in v['payload']['city']['designs']):
        if v['version'] not in ('1.6.0','1.7.0','1.8.0') or 'texture_resources' not in v['payload']:raise ValueError('사용자 Asset 이미지에는 명시적인1.6 묶음과 실제 원본이 필요합니다.')
    from building_creator.core.environment import EnvironmentDocument
    from building_creator.core.city import CityDocument
    from building_creator.core.blueprint.model import BuildingBlueprint
    e,c=EnvironmentDocument(v['payload']['environment']),CityDocument(v['payload']['city'])
    if e.read_only or c.read_only or len(e.data.get('villages',{}))!=1:raise ValueError('지원하지 않는 마을 문서 또는 소유권입니다.')
    from building_creator.application.commands.village_cross_utility_bundle import KEY,validate as validate_cross
    if v['version']=='1.7.0' or (v['version']=='1.8.0' and KEY in v['payload']):validate_cross(v['payload'].get(KEY),e.building_id,next(iter(e.data['villages'])))
    elif KEY in v['payload']:raise ValueError('마을 간 전선 보관에는 명시적인 1.7 묶음이 필요합니다.')
    from building_creator.application.commands.village_cross_road_bundle import KEY as ROAD_KEY,validate as validate_roads
    if v['version']=='1.8.0':validate_roads(v['payload'].get(ROAD_KEY),e.building_id,next(iter(e.data['villages'])))
    elif ROAD_KEY in v['payload']:raise ValueError('마을 간 도로 보관에는 명시적인 1.8 묶음이 필요합니다.')
    from building_creator.application.commands import ground_resources
    for ground in e.data['grounds'].values():
        if ground['kind']=='MESH':
            if v['version'] not in ('1.5.0','1.6.0','1.7.0','1.8.0') or ground_resources.KEY not in ground.get('extensions',{}):raise ValueError('독립 사용자 지면에는 명시적인1.5 마을 묶음과 실제 재질 원본이 필요합니다.')
            ground_resources.validate(ground['extensions'][ground_resources.KEY],ground['material_refs'])
    designs={}
    for bid in c.data['designs']:
        bp=BuildingBlueprint(v['payload']['blueprints'][bid])
        if bp.building_id!=bid or bp.read_only:raise ValueError('마을 건물 설계 참조가 다릅니다: '+bid)
        designs[bid]=bp
    return e,c,designs


def merge_transport(environment,city,preset,origin,yaw,*,validate=True):
    """Use one private payload for source validation, remapping and resource handoff."""
    from copy import deepcopy
    from building_creator.application.commands.village import _independent_format,_merge_documents
    from building_creator.core.environment import EnvironmentDocument
    trusted=(isinstance(preset,_VerifiedTransport) and preset._verified_sha256 is not None
             and preset.get('sha256')==preset._verified_sha256 and preset.get('payload') is preset._verified_payload)
    if trusted:
        preset._verified_sha256=None
        snapshot=preset
        payload=snapshot['payload']
    else:
        snapshot=preset
        payload=snapshot['payload']
        if digest(payload)!=snapshot['sha256']:raise ValueError('Village checksum mismatch')
    incoming,town,designs=_source_documents(snapshot)
    _independent_format(snapshot)
    result=_merge_documents(environment or EnvironmentDocument(),city,snapshot,payload,incoming,town,
                            designs,origin,yaw,validate)
    resources=payload.get('resources') if snapshot['version'] in ('1.2.0','1.3.0','1.4.0','1.5.0','1.6.0') else None
    textures=payload.get('texture_resources') if snapshot['version'] in ('1.4.0','1.5.0','1.6.0') else None
    if not trusted:
        if resources is not None:resources=deepcopy(resources)
        if textures is not None:textures=deepcopy(textures)
    return result,resources,textures


def read_transport(path,expected=''):
    path=Path(path).resolve()
    if path.stat().st_size>LIMIT:raise ValueError('마을 묶음은 128MiB 이하로 저장하세요.')
    raw=path.read_bytes();token=hashlib.sha256(raw).hexdigest()
    if expected and token!=expected:raise ValueError('선택 후 마을 묶음 원본이 변경됐습니다. 이미지를 다시 선택하세요: '+str(path))
    return _decode_transport(raw),{'path':str(path),'sha256':token}


def read(path,expected=''):
    preset,binding=read_transport(path,expected)
    return validate_transport(preset),binding

def verify(binding):
    path=Path(binding['path'])
    if not path.is_file() or path.stat().st_size>LIMIT or _file_sha256(path)!=binding['sha256']:raise ValueError('마을 미리보기 후 원본이 변경/누락됐습니다. 원본을 추측으로 대체하지 않습니다: '+str(path))

@dataclass(frozen=True)
class _Prepared:
    data:bytes
    version:str=field(init=False)
    payload_sha256:str=field(init=False)

    def __post_init__(self):
        if type(self.data) is not bytes:raise TypeError('마을 저장 입력은 불변 바이트여야 합니다.')
        value=decode(self.data)
        object.__setattr__(self,'version',value['version']);object.__setattr__(self,'payload_sha256',value['sha256'])

    def verify(self,path):
        path=Path(path)
        if path.stat().st_size!=len(self.data) or path.read_bytes()!=self.data:raise ValueError('저장 직후 마을 파일이 변경됐습니다. 이전 썸네일을 게시하지 않습니다.')
        return {'version':self.version,'sha256':self.payload_sha256},{'path':str(path.resolve()),'sha256':hashlib.sha256(self.data).hexdigest()}


def prepare(preset):
    """Pure validation/serialization; no file or Blender access in a worker."""
    return _Prepared(canonical_json(preset).encode('utf8'))


def prepare_with_blockout(preset,source,raw_documents,cancelled):
    from building_creator.blender.village_blockout import attach
    from building_creator.application.commands.village_blockout import without_known,KEY
    preset=without_known(preset)
    result=attach(preset,source,raw_documents,cancelled)
    if cancelled():raise ValueError('마을 저장 취소')
    data=canonical_json(result).encode('utf8')
    if len(data)>LIMIT and result is not preset and KEY in result:
        return prepare(preset)
    return _Prepared(data)


def write(path,preset):
    return write_prepared(path,prepare(preset))


def write_prepared(path,prepared):
    if type(prepared) is not _Prepared:raise TypeError('검증된 마을 저장 바이트가 필요합니다.')
    path=Path(path).resolve()
    from building_creator.blender import cache_runtime
    for store in (cache_runtime.store(),cache_runtime.temporary_store()):
        if path.is_relative_to(store.root.resolve()):raise ValueError('마을 원본은 managed 캐시 안에 저장하지 않습니다.')
    data=prepared.data
    if not path.name.endswith('.bcvillage.json'):path=path.with_name(path.name+'.bcvillage.json')
    path.parent.mkdir(parents=True,exist_ok=True);identity=None;written=hashlib.sha256()
    try:
        with path.open('xb',buffering=0) as f:
            identity=os.fstat(f.fileno()).st_ino;offset=0
            while offset<len(data):
                n=f.write(data[offset:])
                if not n:raise OSError('마을 묶음 부분 쓰기 실패')
                written.update(data[offset:offset+n]);offset+=n
            os.fsync(f.fileno())
    except BaseException:
        if identity is not None:
            try:
                if path.stat().st_ino==identity and _file_sha256(path)==written.hexdigest():path.unlink()
            except OSError:pass
        raise
    return path

def entries(mode='VILLAGE'):
    from building_creator.blender import thumbnail_jobs
    root=directory().resolve();result={}
    paths=[('village:'+p.name,p) for p in sorted(root.glob('*.bcvillage.json'))]
    if mode=='ENVIRONMENT':paths.insert(0,('builtin:residential-environment',Path(__file__).parents[2]/'resources/environments/residential-environment.bcvillage.json'))
    for key,p in paths:
        try:
            if not key.startswith('builtin:') and not p.resolve().is_relative_to(root):raise ValueError('라이브러리 밖의 마을 링크입니다.')
            preset,binding=read(p);missing=[]
            environment_only=not preset['payload']['city']['placements']
            if mode=='ENVIRONMENT' and not environment_only:continue
            from building_creator.application.commands.village_assets import KEY,inputs
            for bid in preset['payload']['city']['designs']:
                bp=preset['payload']['blueprints'][bid]
                if not bp.get('asset_bindings'):continue
                copied=bp.get('extensions',{}).get(KEY)
                if not copied:missing.append('사용자 에셋 자원의 명시적 묶음 매핑이 필요합니다.');continue
                inputs(copied['records'])
            result[key]={'key':key,'name':preset['name'],'type':'ENVIRONMENT' if environment_only else 'VILLAGE','style':preset['payload']['environment']['expression'],'missing':missing,'ready':False,'path':str(p),'village_preset':str(p),'hash':binding['sha256'],'thumbnail':thumbnail_jobs.village_path(preset) if not missing else None}
        except (ValueError,KeyError,TypeError,OSError) as exc:result[key]={'key':key,'name':p.name+' · 읽기 오류','type':'VILLAGE','missing':[str(exc)],'ready':False,'path':str(p),'thumbnail':None}
    return result
