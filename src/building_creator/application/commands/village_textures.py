"""Typed surface-image transport; existing Blueprint parameters stay authoritative."""
from copy import deepcopy
import base64,hashlib,re
from building_creator.core.values import digest
from building_creator.generators.surfaces import IMAGE_KEYS

VERSION='1.4.0'
PREFIX='bcvillage-image://'
LIMIT=16*1024**2
TOTAL=64*1024**2
NAME=re.compile(r'[0-9a-f]{24}\.(png|jpg|exr|hdr|tif)\Z')
from building_creator.core.asset_image_aliases import KEY as ASSET_IMAGE_KEY,slots as asset_slots,aliases


def slots(document):
    """Only declared surface fields. Never rewrite opaque extension strings."""
    values=[document['parameters'],document.get('overrides',{})]
    for c in document['components'].values():
        values.append(c['parameters'])
        override=c.get('extensions',{}).get('org.buildingcreator.override',{})
        if isinstance(override,dict):values.append(override.get('geometry',{}).get('appearance',{}))
    for profile in document.get('extensions',{}).get('org.buildingcreator.profiles',{}).get('documents',[]):values.append(profile.get('parameters',{}))
    for parameters in values:
        for key in IMAGE_KEYS:
            if isinstance(parameters.get(key),str) and parameters[key]:yield parameters,key


def references(document):
    """Actual sources to read, including explicitly resolved asset aliases."""
    for parameters,key in slots(document):yield parameters[key]
    paths=aliases(document)
    for appearance,key in asset_slots(document):yield paths.get(appearance[key],appearance[key])


def image(raw,suffix):
    suffix={'.jpeg':'.jpg','.tiff':'.tif'}.get(suffix.lower(),suffix.lower())
    h=hashlib.sha256(raw).hexdigest()
    result={'name':h[:24]+suffix,'size':len(raw),'sha256':h,'base64':base64.b64encode(raw).decode('ascii')}
    decode(result);return result


def decode(item):
    if not isinstance(item,dict) or set(item)!={'name','size','sha256','base64'} or not isinstance(item['name'],str) or not NAME.fullmatch(item['name']):raise ValueError('묶음 텍스처의 내용 키·파일 형식이 잘못됐습니다.')
    size=item['size'];encoded=item['base64']
    if type(size) is not int or not 0<size<=LIMIT or not isinstance(encoded,str) or len(encoded)>4*((LIMIT+2)//3):raise ValueError('묶음 텍스처 한 장은16MiB 이하만 지원합니다.')
    try:raw=base64.b64decode(encoded,validate=True)
    except (ValueError,TypeError) as exc:raise ValueError('묶음 텍스처 전송 바이트가 잘못됐습니다.') from exc
    h=hashlib.sha256(raw).hexdigest()
    if len(raw)!=size or h!=item['sha256'] or not item['name'].startswith(h[:24]+'.'):raise ValueError('묶음 텍스처의 실제 크기·내용 해시가 다릅니다.')
    suffix=item['name'].rsplit('.',1)[1]
    valid={'png':raw.startswith(b'\x89PNG\r\n\x1a\n'),'jpg':raw.startswith(b'\xff\xd8\xff'),'exr':raw.startswith(b'v/1\x01'),'hdr':raw.startswith((b'#?RADIANCE',b'#?RGBE')),'tif':raw.startswith((b'II*\x00',b'MM\x00*'))}
    if not valid[suffix]:raise ValueError('묶음 텍스처 확장자와 실제 파일 헤더가 다릅니다.')
    return raw


def validate(resource,blueprints,*,allow_unused=False):
    if not isinstance(resource,dict) or set(resource)!={'version','images'} or resource['version']!='1.0.0' or not isinstance(resource['images'],list):raise ValueError('지원하지 않는 마을 텍스처 자원 형식입니다.')
    images={};total=0
    for item in resource['images']:
        raw=decode(item);total+=len(raw)
        if item['name'] in images:raise ValueError('중복 묶음 텍스처입니다.')
        images[item['name']]=raw
    if total>TOTAL:raise ValueError('마을 텍스처의 총 원본은64MiB 이하만 지원합니다.')
    used=set()
    for value in blueprints.values():
        d=value.to_dict() if hasattr(value,'to_dict') else value
        for parameters,key in slots(d):
            path=parameters[key]
            if not path.startswith(PREFIX) or path[len(PREFIX):] not in images:raise ValueError('묶음의 모든 표면 이미지에 명시적인 독립 원본이 필요합니다: '+key)
            used.add(path[len(PREFIX):])
        assets=aliases(d)
        if list(asset_slots(d)) and not assets:raise ValueError('사용자 Asset 이미지의 명시적 독립 원본 참조가 필요합니다.')
        for path in assets.values():
            if not path.startswith(PREFIX) or path[len(PREFIX):] not in images:raise ValueError('사용자 Asset 이미지의 독립 원본이 누락됐습니다.')
            used.add(path[len(PREFIX):])
    if not allow_unused and used!=set(images):raise ValueError('묶음 텍스처의 누락·미사용 참조가 있습니다.')
    return images


def export(preset,captured,*,include_retained=False):
    result=deepcopy(preset);images={};asset_images=False
    def include(original):
        if original not in captured:raise ValueError('이미지 원본의 명시적 포함을 선택하세요: '+original)
        item=captured[original];decode(item);prior=images.get(item['name'])
        if prior is not None and prior!=item:raise ValueError('동일 내용 키의 텍스처 충돌입니다.')
        images[item['name']]=deepcopy(item);return PREFIX+item['name']
    blueprints=result['payload']['blueprints']
    designs=result['payload']['city']['designs'] if 'city' in result['payload'] else blueprints
    if not set(designs)<=set(blueprints):raise ValueError('마을 건물 설계가 누락됐습니다.')
    for bid in designs:
        d=blueprints[bid]
        for parameters,key in slots(d):
            parameters[key]=include(parameters[key])
        old=aliases(d);originals={appearance[key] for appearance,key in asset_slots(d)}
        if originals:
            if not d.get('extensions',{}).get('org.buildingcreator.asset_realizations'):raise ValueError('사용자 Asset의 독립 복사본을 먼저 명시적으로 포함하세요.')
            paths={original:include(old.get(original,original)) for original in sorted(originals)}
            d['extensions'][ASSET_IMAGE_KEY]={'version':'1.0.0','paths':paths}
            d['generator']['generator_api_version']=5;asset_images=True
    guard=None
    if set(blueprints)-set(designs):
        from building_creator.application.commands.village import SOURCE_RECORD
        villages=result['payload']['environment']['villages'];records=[v.get('extensions',{}).get(SOURCE_RECORD,{}) for v in villages.values()]
        if len(records)!=1 or not isinstance(records[0],dict):raise ValueError('미지 설계 항목의 이미지 보존 기록을 확인하세요.')
        guard=records[0].get('texture_guard')
        if images or guard is not None:
            if not isinstance(guard,dict) or set(guard)!={'version','resource'} or guard['version']!='1.0.0':raise ValueError('미지 설계 항목의 이미지 보존 기록이 필요합니다.')
            if not include_retained:raise ValueError('미지 설계의 보존 이미지 포함을 명시적으로 선택하세요.')
    if images or guard is not None:
        resource={'version':'1.0.0','images':[images[k] for k in sorted(images)]}
        if guard is not None:
            old=guard['resource'];validate(old,{bid:blueprints[bid] for bid in designs},allow_unused=True)
            retained={v['name']:v for v in old['images']}
            if any(retained.get(name)!=item for name,item in images.items()):raise ValueError('미지 설계가 참조할 수 있는 이미지가 변경됐습니다. 원본을 유지합니다.')
            resource=deepcopy(old)
        validate(resource,{bid:blueprints[bid] for bid in designs},allow_unused=guard is not None)
        from building_creator.core.environment import latest_version
        result['payload']['texture_resources']=resource;result['version']=latest_version(result['version'],'1.6.0' if asset_images else VERSION)
    result['sha256']=digest(result['payload']);return result


def resolve(blueprints,resource,directory,*,allow_unused=False):
    from building_creator.core.blueprint.model import BuildingBlueprint
    validate(resource,blueprints,allow_unused=allow_unused);result={}
    for bid,bp in blueprints.items():
        d=bp.to_dict()
        for parameters,key in slots(d):parameters[key]=str(directory/parameters[key][len(PREFIX):])
        if ASSET_IMAGE_KEY in d.get('extensions',{}):
            paths=aliases(d)
            d['extensions'][ASSET_IMAGE_KEY]['paths']={k:str(directory/v[len(PREFIX):]) for k,v in paths.items()}
        result[bid]=BuildingBlueprint(d)
    return result
