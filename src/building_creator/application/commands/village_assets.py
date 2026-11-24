"""Immutable Asset documents plus copied realization inputs, no Blender objects.

These are transport records for the existing AssetRegistry/BuildingService,
never another Blueprint or scene authority. Publication is a boundary concern.
"""
from copy import deepcopy
from building_creator.assets import Asset,AssetRegistry
from building_creator.core.values import digest,canonical_json
from building_creator.validation.plans import validate_geometry

FORMAT='org.buildingcreator.asset_realization'
VERSION='1.0.0'
MATERIAL_VERSION='2.0.0'
SUPPORTED=(VERSION,MATERIAL_VERSION)
KEY='org.buildingcreator.asset_realizations'


def merge_records(*groups):
    """Keep immutable owned inputs, deduplicating only byte-equivalent data."""
    result=[];known={}
    for records in groups:
        for value in records:
            asset=validate(value).to_dict();key=(asset['asset_id'],asset['version'])
            if key in known:
                if canonical_json(known[key])!=canonical_json(value):raise ValueError('보호된 에셋의 불변 ID·버전 자원이 충돌합니다: '+'@'.join(key))
                continue
            copied=deepcopy(value);known[key]=copied;result.append(copied)
    return result


def record(asset,geometry):
    document=Asset.from_dict(asset.to_dict() if isinstance(asset,Asset) else asset).to_dict()
    from building_creator.application.commands.material_resources import geometry_resources,ASSET_KEY
    copied,pool,used=geometry_resources(document,geometry)
    extended=bool(used)
    value={'format':FORMAT,'version':MATERIAL_VERSION if extended else VERSION,'asset':document,'document_sha256':digest(document),
           'realization':copied,'realization_sha256':digest(copied)}
    if extended:value['resources']={k:deepcopy(v) for k,v in pool.items() if k not in document.get('extensions',{}).get(ASSET_KEY,{})}
    validate(value);return value


def validate(value):
    fields={'format','version','asset','document_sha256','realization','realization_sha256'}
    if isinstance(value,dict) and value.get('version')==MATERIAL_VERSION:fields.add('resources')
    if not isinstance(value,dict) or set(value)!=fields or value['format']!=FORMAT or value['version'] not in SUPPORTED:raise ValueError('지원하지 않는 사용자 에셋 실현 자원 형식입니다. 원본을 유지합니다.')
    asset=Asset.from_dict(value['asset']);document=asset.to_dict();geometry=value['realization'];canonical_json(geometry)
    if digest(document)!=value['document_sha256'] or digest(geometry)!=value['realization_sha256']:raise ValueError('사용자 에셋 문서 또는 실현 자원 해시가 다릅니다.')
    if not isinstance(geometry,dict) or geometry.get('kind') not in ('MESH','MATERIAL'):raise ValueError('휴대 가능한 사용자 에셋은 메시 또는 정적 재질 스냅샷이어야 합니다.')
    if geometry['kind']=='MESH':validate_geometry(geometry)
    elif not isinstance(geometry.get('appearance'),dict) or geometry['appearance'].get('material.style')!='PBR':raise ValueError('정적 사용자 재질은 기존 PBR 실현 계약을 사용해야 합니다.')
    from building_creator.application.commands.material_resources import geometry_resources,required_capabilities
    normalized,pool,used=geometry_resources(document,geometry,value.get('resources'))
    if normalized!=geometry or (used and value['version']!=MATERIAL_VERSION):raise ValueError('정적 셰이더에는 명시적인 내용 참조와2.0 실현 형식이 필요합니다.')
    if used and not required_capabilities(pool.values())<=set(document['compatibility']['required_capabilities']):raise ValueError('정적 셰이더 에셋은 명시적인 리더 기능 버전을 요구해야 합니다.')
    inline=document.get('extensions',{}).get('org.buildingcreator.geometry')
    if inline is not None and geometry_resources(document,inline,value.get('resources'))[0]!=geometry:raise ValueError('불변 에셋 버전의 선언 형상과 복사 실현이 다릅니다.')
    return asset


def inputs(records,existing=None):
    """A new planning registry; never modify the live provider registry.

    Caller must compare an already-present provider's actual realization with
    these bytes before publication. Asset ID/version equality alone is not it.
    """
    if not isinstance(records,list):raise ValueError('사용자 에셋 자원을 명시적인 목록으로 지정하세요.')
    registry=AssetRegistry();known={};realizations={}
    if existing:
        for asset in existing.all():
            data=asset.to_dict();key=(data['asset_id'],data['version']);known[key]=data;registry.register(asset,owner='existing')
    seen=set()
    for value in records:
        asset=validate(value);data=asset.to_dict();key=(data['asset_id'],data['version'])
        if key in seen:raise ValueError('중복 사용자 에셋 ID·버전입니다: '+'@'.join(key))
        seen.add(key)
        if key in known:
            if known[key]!=data:raise ValueError('기존 사용자 에셋의 불변 버전 충돌입니다: '+'@'.join(key))
        else:registry.register(asset,owner='portable')
        realizations[key]=deepcopy(value['realization'])
    return registry,realizations


def attach(blueprint,records,bindings):
    """Explicitly freeze the chosen source versions in a copied Blueprint."""
    from building_creator.core.blueprint.model import BuildingBlueprint
    from building_creator.core.design_identity import KEY as RNG_KEY
    registry,_=inputs(records);d=blueprint.to_dict()
    if blueprint.read_only:raise ValueError('새 버전 설계의 자원을 추측해 변환하지 않습니다.')
    if set(bindings)!=set(d['asset_bindings']):raise ValueError('건물 에셋 부품 참조가 누락되거나 추가됐습니다.')
    for cid,binding in bindings.items():
        asset=registry.get(binding['asset_id'],binding['asset_version']).to_dict()
        if binding.get('content_hash')!=asset['content_hash']:raise ValueError('선택 에셋 버전의 내용 해시가 다릅니다: '+cid)
    if KEY in d['extensions']:raise ValueError('이미 복사된 에셋 자원을 조용히 덮어쓰지 않습니다.')
    d['asset_bindings']={cid:{**deepcopy(v),'binding_mode':'EXACT'} for cid,v in bindings.items()}
    extended=any(r['version']==MATERIAL_VERSION for r in records)
    d['extensions'][KEY]={'version':MATERIAL_VERSION if extended else VERSION,'records':deepcopy(records)}
    d['extensions'].setdefault(RNG_KEY,{'version':'1.0.0','building_id':blueprint.building_id})
    d['generator']['generator_api_version']=4 if extended else 3
    return BuildingBlueprint(d)


def assignment(blueprint,component_id,asset,geometry):
    """Explicit asset selection copies its dependency in the same edit."""
    if blueprint.read_only:raise ValueError('읽기 전용 건물의 에셋을 교체하지 않습니다.')
    original=blueprint.to_dict();copied=original.get('extensions',{}).get(KEY)
    if not copied or copied.get('version') not in SUPPORTED:raise ValueError('독립 에셋 복사 계약이 없는 건물입니다.')
    if component_id not in original['components']:raise ValueError('교체할 건물 부품이 없습니다: '+component_id)
    fresh=record(asset,geometry);data=fresh['asset'];key=(data['asset_id'],data['version']);records=deepcopy(copied['records']);inputs(records)
    matches=[v for v in records if (v['asset']['asset_id'],v['asset']['version'])==key]
    if matches and matches[0]!=fresh:raise ValueError('같은 에셋 ID·버전의 복사 원본이 다릅니다. 새 버전을 등록하세요.')
    if not matches:records.append(fresh)
    def change(d):
        d['asset_bindings'][component_id]={'asset_id':key[0],'asset_version':key[1],'content_hash':data['content_hash'],'binding_mode':'EXACT'}
        d['extensions'][KEY]['records']=records
        if d['generator'].get('generator_api_version')==5:
            from building_creator.core.asset_image_aliases import KEY as IMAGE_KEY,slots
            paths=d['extensions'][IMAGE_KEY]['paths']
            for appearance,field in slots(d):paths.setdefault(appearance[field],appearance[field])
        if any(r['version']==MATERIAL_VERSION for r in records):
            d['extensions'][KEY]['version']=MATERIAL_VERSION
            if d['generator'].get('generator_api_version')!=5:d['generator']['generator_api_version']=4
    return blueprint.edited(change)


def material_pool(records):
    from building_creator.application.commands.material_resources import geometry_resources
    result={}
    for record in records:
        validate(record)
        _,pool,_=geometry_resources(record['asset'],record['realization'],record.get('resources'))
        for key,value in pool.items():
            if key in result and result[key]!=value:raise ValueError('Conflicting static material resource across immutable Assets')
            result[key]=value
    return result
