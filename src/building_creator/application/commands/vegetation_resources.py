"""Copied immutable Assets calibrate existing scatter variants, not placements."""
from copy import deepcopy
import math
import json
import base64,hashlib,zlib
from collections import OrderedDict
from threading import RLock
from building_creator.core.values import canonical_json,digest
from building_creator.core.vegetation_catalog import KINDS,variants,resource_key
from building_creator.application.commands import village_assets

KEY='org.buildingcreator.vegetation_asset_resources'
VERSION='1.0.0'
COMPACT_VERSION='2.0.0'
TYPED_VERSION='3.0.0'
COMPORTED=(COMPACT_VERSION,TYPED_VERSION)
SUPPORTED=(VERSION,*COMPORTED)
RECORD_ENCODING='typed-json-zlib-1'
MAX_RECORD_BYTES=256*1024**2
_RECORD_FIELDS={'records_encoding','records_size','records_sha256','records_zlib','native_metadata_json'}
_NATIVE_FIELDS={'collection_custom','graph_custom','node_custom'}
PROTOTYPE='org.buildingcreator.vegetation_prototype'
CAPABILITY='STATIC_VEGETATION_PROTOTYPE_V1'
ENVIRONMENT_VERSION='1.30.0'
NORMAL_ENCODING='blender-5.2-int16x2-le'
MAX_NORMAL_BYTES=32*1024**2
_receipts=OrderedDict()
_receipt_lock=RLock()
_receipt_bytes=0
_MAX_RECEIPT_BYTES=64*1024**2
_MAX_PROOF_BYTES=512*1024**2


def _receipt_key(raw):return hashlib.sha256(raw).digest()


def _proof_bytes(encoded,size):
    if type(size) is not int or not 0<size<=_MAX_PROOF_BYTES:return None
    try:
        decoder=zlib.decompressobj();raw=decoder.decompress(encoded,size+1)
        return raw if len(raw)==size and decoder.eof and not decoder.unused_data and not decoder.unconsumed_tail else None
    except (TypeError,ValueError,zlib.error):return None


def _plain_json(value):
    kind=type(value)
    if kind in (str,int,float,bool,type(None)):return True
    if kind is list:return all(_plain_json(v) for v in value)
    if kind is dict:return all(type(k) is str and _plain_json(v) for k,v in value.items())
    return False


def _checked(value,need_inputs=False):
    """Exact typed JSON proof only; no Blender observations or SHA-only trust."""
    global _receipt_bytes
    raw=json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False) if _plain_json(value) else None
    raw_bytes=raw.encode('utf8') if raw is not None else None;key=_receipt_key(raw_bytes) if raw_bytes is not None else None
    with _receipt_lock:
        receipt=_receipts.get(key) if key is not None else None
    if receipt:
        witness,witness_size,prepared,prepared_size,prepared_sha,_=receipt
        # The hash only locates a bounded compressed witness. Exact original
        # typed bytes must match; neither collisions nor cache damage confer
        # validation authority. No RNA/native observations are stored here.
        if _proof_bytes(witness,witness_size)==raw_bytes:
            decoded=_proof_bytes(prepared,prepared_size) if need_inputs else None
            if not need_inputs or (decoded is not None and hashlib.sha256(decoded).digest()==prepared_sha):
                with _receipt_lock:
                    if _receipts.get(key) is receipt:_receipts.move_to_end(key)
                return json.loads(decoded) if need_inputs else None
    # Validate the detached exact type/value tree, not a concurrently mutable
    # caller object. json.dumps retains float1.0/int1 and rejects non-finite data.
    prepared=_validate(json.loads(raw) if raw is not None else deepcopy(value))
    encoded=json.dumps(prepared,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
    if raw is not None:
        if raw!=json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False):raise ValueError('식생 복사 입력이 검증 도중 변경됐습니다.')
        prepared_bytes=encoded.encode('utf8')
        if len(raw_bytes)<=_MAX_PROOF_BYTES and len(prepared_bytes)<=_MAX_PROOF_BYTES:
            witness=zlib.compress(raw_bytes);prepared=zlib.compress(prepared_bytes);prepared_sha=hashlib.sha256(prepared_bytes).digest();size=len(witness)+len(prepared)+len(prepared_sha)
        else:size=_MAX_RECEIPT_BYTES+1
        if size<=_MAX_RECEIPT_BYTES:
            with _receipt_lock:
                previous=_receipts.pop(key,None)
                if previous:_receipt_bytes-=previous[-1]
                _receipts[key]=(witness,len(raw_bytes),prepared,len(prepared_bytes),prepared_sha,size);_receipt_bytes+=size
                while len(_receipts)>4 or _receipt_bytes>_MAX_RECEIPT_BYTES:
                    _,removed=_receipts.popitem(last=False);_receipt_bytes-=removed[-1]
    return json.loads(encoded) if need_inputs else None


def slots(version):
    return tuple((kind,index) for kind in (('GRASS','SHRUB','TREE') if version==1 else KINDS) for index in range(variants(kind,version)))


def token(kind,index):return kind+':'+str(index)


def normal_encoding(raw,count):
    value={'encoding':NORMAL_ENCODING,'count':count,'sha256':hashlib.sha256(raw).hexdigest(),'payload':base64.b64encode(zlib.compress(raw)).decode('ascii')}
    normal_bytes(value,count);return value


def normal_bytes(value,count):
    if not isinstance(value,dict) or not {'encoding','count','sha256','payload'}<=set(value) or value.get('encoding')!=NORMAL_ENCODING or type(value.get('count')) is not int or value['count']!=count or count<=0 or count*4>MAX_NORMAL_BYTES:raise ValueError('지원하지 않는 정확한 식생 법선 저장 형식입니다.')
    if not isinstance(value['payload'],str) or len(value['payload'])>4*((MAX_NORMAL_BYTES+MAX_NORMAL_BYTES//1000+64)//3+1):raise ValueError('식생 법선 저장 크기가 잘못됐습니다.')
    try:
        decoder=zlib.decompressobj();raw=decoder.decompress(base64.b64decode(value['payload'],validate=True),count*4+1)
    except (ValueError,zlib.error) as exc:raise ValueError('식생 법선 저장 바이트가 손상됐습니다.') from exc
    if len(raw)!=count*4 or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail or hashlib.sha256(raw).hexdigest()!=value['sha256']:raise ValueError('식생 법선 저장 해시·범위가 다릅니다.')
    return raw


def validate(value):
    _checked(value);return value


def _decoded_records(value):
    """Bounded lossless transport; decode types before existing Asset checks."""
    size=value.get('records_size');encoded=value.get('records_zlib')
    if value.get('records_encoding')!=RECORD_ENCODING or type(size) is not int or not 0<size<=MAX_RECORD_BYTES or not isinstance(encoded,str) or len(encoded)>4*((MAX_RECORD_BYTES+MAX_RECORD_BYTES//1000+64)//3+1):raise ValueError('식생 원본의 압축 전송 형식·크기 범위가 다릅니다.')
    try:
        decoder=zlib.decompressobj();raw=decoder.decompress(base64.b64decode(encoded,validate=True),size+1)
    except (ValueError,zlib.error) as exc:raise ValueError('식생 원본의 압축 전송 바이트가 손상됐습니다.') from exc
    if len(raw)!=size or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail or hashlib.sha256(raw).hexdigest()!=value.get('records_sha256'):raise ValueError('식생 원본의 압축 전송 내용·해시가 다릅니다.')
    def unique(items):
        result={}
        for key,item in items:
            if key in result:raise ValueError('식생 원본 전송의 중복 JSON 키: '+key)
            result[key]=item
        return result
    def invalid(token):raise ValueError('식생 원본 전송의 비정상 숫자: '+token)
    try:return json.loads(raw.decode('utf8'),object_pairs_hook=unique,parse_constant=invalid)
    except (UnicodeDecodeError,json.JSONDecodeError) as exc:raise ValueError('식생 원본의 압축 JSON 형식이 다릅니다.') from exc


def _native_metadata(value):
    if value.get('version') in COMPORTED:
        raw=value.get('native_metadata_json')
        if not isinstance(raw,str) or len(raw.encode('utf8'))>MAX_RECORD_BYTES:raise ValueError('식생 원본의 정적 속성 전송 크기가 다릅니다.')
        def unique(items):
            result={}
            for key,item in items:
                if key in result:raise ValueError('식생 원본 정적 속성의 중복 JSON 키: '+key)
                result[key]=item
            return result
        def invalid(token):raise ValueError('식생 원본 정적 속성의 비정상 숫자: '+token)
        try:result=json.loads(raw,object_pairs_hook=unique,parse_constant=invalid)
        except json.JSONDecodeError as exc:raise ValueError('식생 원본 정적 속성의 JSON 형식이 다릅니다.') from exc
        if not isinstance(result,dict) or set(result)-_NATIVE_FIELDS:raise ValueError('정적 식생 속성 전송 필드가 다릅니다.')
    else:result={key:value[key] for key in _NATIVE_FIELDS if key in value}
    for key in ('collection_custom','graph_custom'):
        if key in result and not isinstance(result[key],dict):raise ValueError('정적 식생 컬렉션·노드 속성은 명시적인 사전이어야 합니다.')
    if 'node_custom' in result and (not isinstance(result['node_custom'],list) or len(result['node_custom'])!=7 or any(not isinstance(item,dict) for item in result['node_custom'])):raise ValueError('정적 식생 노드7개의 사용자 속성이 모두 필요합니다.')
    canonical_json(result);return result


def native_metadata(value):
    validate(value);return deepcopy(_native_metadata(value))


def native_custom(native):
    """Recover exact Blender custom-property scalar types from a v2 prototype."""
    fields=('object_custom','mesh_custom')
    if native.get('version')==VERSION:return {k:deepcopy(native[k]) for k in fields}
    if native.get('version')!=COMPACT_VERSION:raise ValueError('지원하지 않는 식생 원본 속성 버전입니다.')
    raw=native.get('custom_typed_json')
    if not isinstance(raw,str) or len(raw.encode('utf8'))>MAX_RECORD_BYTES:raise ValueError('식생 원본 사용자 속성 전송 크기가 다릅니다.')
    def unique(items):
        result={}
        for key,item in items:
            if key in result:raise ValueError('식생 사용자 속성의 중복 JSON 키: '+key)
            result[key]=item
        return result
    def invalid(token):raise ValueError('식생 사용자 속성의 비정상 숫자: '+token)
    try:result=json.loads(raw,object_pairs_hook=unique,parse_constant=invalid)
    except json.JSONDecodeError as exc:raise ValueError('식생 사용자 속성 JSON 형식이 다릅니다.') from exc
    if not isinstance(result,dict) or set(result)!=set(fields) or any(not isinstance(result[k],dict) for k in fields):raise ValueError('식생 사용자 속성 항목이 다릅니다.')
    if any(canonical_json(result[k])!=canonical_json(native[k]) for k in fields):raise ValueError('식생 사용자 속성의 전송 값과 자산 내용이 다릅니다.')
    return result


def _validate(value):
    if isinstance(value,dict) and value.get('version') in COMPORTED:
        if not _RECORD_FIELDS<=set(value) or 'records' in value or set(value)&_NATIVE_FIELDS:raise ValueError('식생 원본의 압축/일반 전송 필드를 혼합하지 않습니다.')
        canonical_json(value)
        if value.get('sha256')!=digest({k:v for k,v in value.items() if k!='sha256'}):raise ValueError('식생 복사 자원 해시가 다릅니다.')
        expanded={k:v for k,v in value.items() if k not in _RECORD_FIELDS}
        expanded.update(_native_metadata(value));expanded.update(version=VERSION,records=_decoded_records(value))
        expanded['sha256']=digest({k:v for k,v in expanded.items() if k!='sha256'})
        return _validate_legacy(expanded,allow_typed=value['version']==TYPED_VERSION)
    return _validate_legacy(value)


def _validate_legacy(value,allow_typed=False):
    if not isinstance(value,dict) or not {'version','source_version','source_base','expression','bindings','records','sha256'}<=set(value) or value.get('version')!=VERSION:raise ValueError('지원하지 않는 식생 원본 복사 버전입니다. 원본을 유지하세요.')
    canonical_json(value)
    _native_metadata(value)
    if value['expression'] not in ('ANIME','REALISTIC') or type(value['source_version']) is not int or value['source_version'] not in (1,2,3,4,5,6) or type(value['source_base']) is not int or value['source_base'] not in (2,3,4):raise ValueError('식생 원본의 표현·자원 버전이 명시되어야 합니다.')
    if value['sha256']!=digest({k:v for k,v in value.items() if k!='sha256'}):raise ValueError('식생 복사 자원 해시가 다릅니다.')
    expected={token(k,i) for k,i in slots(value['source_version'])}
    if not isinstance(value['bindings'],dict) or set(value['bindings'])!=expected:raise ValueError('식생 원본 변형의 자산 참조가 누락·추가됐습니다.')
    registry,realizations=village_assets.inputs(value['records']);used=set();prepared={};material_refs={};records={(r['asset']['asset_id'],r['asset']['version']):r for r in value['records']}
    for key,binding in value['bindings'].items():
        if not isinstance(binding,dict) or set(binding)!={'asset_id','asset_version','content_hash','binding_mode'} or binding['binding_mode']!='EXACT':raise ValueError('식생 원본은 명시적으로 고정된 Asset 참조를 사용하세요.')
        asset=registry.get(binding['asset_id'],binding['asset_version']).to_dict();pair=(binding['asset_id'],binding['asset_version']);used.add(pair)
        if binding['content_hash']!=asset['content_hash'] or realizations[pair].get('kind')!='MESH' or asset['semantic']!='ENVIRONMENT.VEGETATION.'+key.split(':')[0] or CAPABILITY not in asset.get('compatibility',{}).get('required_capabilities',[]):raise ValueError('식생 원본 Asset의 종류·내용·기능 참조가 다릅니다: '+key)
        if set(realizations[pair].get('material_resources',{}))!=set(realizations[pair].get('materials',[])):raise ValueError('식생 원본의 모든 재질·이미지를 명시적으로 복사하세요: '+key)
        native=asset.get('extensions',{}).get(PROTOTYPE,{})
        if native.get('version') not in ((VERSION,COMPACT_VERSION) if allow_typed else (VERSION,)) or not {'matrix','object_custom','mesh_custom','object_properties'}<=set(native):raise ValueError('식생 원본의 정적 캘리브레이션과 사용자 속성이 필요합니다: '+key)
        matrix=native['matrix']
        if not isinstance(matrix,list) or len(matrix)!=4 or any(not isinstance(row,list) or len(row)!=4 or any(type(v) not in (int,float) or not math.isfinite(v) for v in row) for row in matrix) or matrix[3]!=[0,0,0,1]:raise ValueError('식생 원본 행렬이 유효하지 않습니다: '+key)
        a,b,c=[row[:3] for row in matrix[:3]];det=a[0]*(b[1]*c[2]-b[2]*c[1])-a[1]*(b[0]*c[2]-b[2]*c[0])+a[2]*(b[0]*c[1]-b[1]*c[0])
        if det==0:raise ValueError('퇴화한 식생 원본 행렬은 복사하지 않습니다: '+key)
        if any(not isinstance(native[k],dict) for k in ('object_custom','mesh_custom','object_properties')):raise ValueError('식생 원본 속성은 명시적인 정적 데이터여야 합니다: '+key)
        if native['version']==COMPACT_VERSION:native_custom(native)
        if 'normal_encoding' in native:
            geometry=realizations[pair]
            if 'corner_normals' not in geometry:raise ValueError('정확한 식생 법선 저장에는 의미 법선도 필요합니다: '+key)
            normal_bytes(native['normal_encoding'],sum(map(len,geometry['faces'])))
        from building_creator.application.commands.material_resources import geometry_resources
        geometry,pool,_=geometry_resources(asset,realizations[pair],records[pair].get('resources'));prepared[key]={'binding':deepcopy(binding),'asset':asset,'geometry':geometry,'materials':pool}
        for role,ref in geometry['material_resources'].items():
            if role in material_refs and material_refs[role]!=ref:raise ValueError('식생 로컬 재질 참조가 서로 다른 원본을 가리킵니다: '+role)
            material_refs[role]=ref
    if used!=set(realizations):raise ValueError('참조하지 않는 식생 Asset이 복사 목록에 있습니다.')
    return prepared


def make(version,base,expression,bindings,records,previous=None,*,metadata=None,compact=None):
    if previous is not None:validate(previous)
    if compact is None:compact=bool(previous and previous.get('version') in COMPORTED)
    if compact and previous and previous.get('version')==VERSION and set(previous)&_RECORD_FIELDS:raise ValueError('이전 식생 원본의 미지 전송 필드와 충돌합니다. 원본을 조용히 덮어쓰지 않습니다.')
    excluded=_RECORD_FIELDS if previous and previous.get('version') in COMPORTED else set()
    value=deepcopy({k:v for k,v in previous.items() if k not in excluded and k!='records'}) if previous else {}
    if previous and previous.get('version') in COMPORTED:value.update(deepcopy(_native_metadata(previous)))
    value.update(version=VERSION,source_version=version,source_base=base,expression=expression,bindings=deepcopy(bindings),records=deepcopy(records))
    if metadata:
        if set(metadata)&({'version','source_version','source_base','expression','bindings','records','sha256'}|_RECORD_FIELDS):raise ValueError('정적 식생 메타데이터는 권위 필드를 덮어쓸 수 없습니다.')
        value.update(deepcopy(metadata))
    if compact:
        # Native JSON retains float1.0/int1, negative zero and opaque fields.
        # No mesh, variant, layer or shader is simplified or omitted.
        native=_native_metadata(value)
        for key in _NATIVE_FIELDS:value.pop(key,None)
        raw=json.dumps(value.pop('records'),ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf8')
        if not 0<len(raw)<=MAX_RECORD_BYTES:raise ValueError('식생 원본의 풀린 전송 크기는256MiB 이하만 지원합니다.')
        typed=bool(previous and previous.get('version')==TYPED_VERSION) or any(r.get('asset',{}).get('extensions',{}).get(PROTOTYPE,{}).get('version')==COMPACT_VERSION for r in records)
        value.update(version=TYPED_VERSION if typed else COMPACT_VERSION,records_encoding=RECORD_ENCODING,records_size=len(raw),records_sha256=hashlib.sha256(raw).hexdigest(),records_zlib=base64.b64encode(zlib.compress(raw)).decode('ascii'),native_metadata_json=json.dumps(native,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False))
    value['sha256']=digest({k:v for k,v in value.items() if k!='sha256'});validate(value);return value


def inputs(value):
    return _checked(value,True)


def canonical(value):
    """Same canonical bytes; typed validation proof is still checked afresh."""
    validate(value)
    if not _plain_json(value):return canonical_json(value)
    raw=json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
    def number(token):
        v=float(token)
        return int(v) if v.is_integer() else v
    # The native JSON parser performs exactly the existing finite integral-float
    # normalization, without repeatedly walking every scalar leaf in Python.
    return json.dumps(json.loads(raw,parse_float=number),ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)


def environment_json(document):
    """Splice verified resource bytes; all other authority keeps canonical_json."""
    def obj(values):return '{'+','.join(canonical_json(k)+':'+v for k,v in sorted(values))+'}'
    roots=[]
    for key,value in document.items():
        if key!='vegetation':roots.append((key,canonical_json(value)));continue
        grounds=[]
        for gid,settings in value.items():
            if not isinstance(settings,dict) or KEY not in settings.get('extensions',{}):grounds.append((gid,canonical_json(settings)));continue
            fields=[]
            for name,item in settings.items():
                if name!='extensions':fields.append((name,canonical_json(item)));continue
                fields.append((name,obj([(k,canonical(v) if k==KEY else canonical_json(v)) for k,v in item.items()])))
            grounds.append((gid,obj(fields)))
        roots.append((key,obj(grounds)))
    return obj(roots)


def reference(settings,gid,expression):
    package=settings.get('extensions',{}).get(KEY)
    if package is None:return {}
    validate(package)
    if package['expression']!=expression:raise ValueError('복사한 식생 자원의 표현을 자동 교체하지 않습니다. 원본 표현의 명시적 자원을 선택하세요: '+gid)
    if not set(package['bindings'])<={token(k,i) for k,i in slots(settings.get('resource_version',1))}:raise ValueError('식생 원본의 변형 참조를 현재 자원으로 보존할 수 없습니다: '+gid)
    return {'vegetation_resources':{'ground_id':gid,'sha256':package['sha256']}}


def scoped_key(expression,version,base,reference=None):
    key=resource_key(expression,version,base)
    return key if reference is None else key+':copy:'+reference['ground_id']+':'+reference['sha256']


def attach(environment,packages):
    from building_creator.core.environment import EnvironmentDocument,latest_version
    if environment.read_only or not packages or set(packages)-set(environment.data['vegetation']):raise ValueError('복사할 식생 지면을 명시적으로 선택하세요.')
    d=environment.to_dict();d['version']=latest_version(d['version'],ENVIRONMENT_VERSION)
    for gid,package in packages.items():
        validate(package);d['vegetation'][gid].setdefault('extensions',{})[KEY]=deepcopy(package);reference(d['vegetation'][gid],gid,d.get('villages',{}).get(d['vegetation'][gid].get('owner_id'),{}).get('expression',d['expression']))
    return EnvironmentDocument(d)
