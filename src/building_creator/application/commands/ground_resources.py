"""Copied material inputs inside an existing ground's extension, not authority.

Bindings retain editable local material identity. Content deduplication applies
to storage only; adapters must instantiate independent materials for distinct
local reference IDs, even when their immutable shader hashes are equal.
"""
from copy import deepcopy
from building_creator.application.commands import material_resources
from building_creator.core.values import canonical_json

KEY='org.buildingcreator.ground.material_resources'
VERSION='1.0.0'
ANCHORED_VERSION='1.1.0'
SUPPORTED=(VERSION,ANCHORED_VERSION)


def _refs(material_refs):
    if not isinstance(material_refs,(list,tuple)) or any(v not in ('',None) and (not isinstance(v,str) or not v) for v in material_refs):
        raise ValueError('Ground material slots need explicit reference IDs or empty slots')
    return {v for v in material_refs if v}


def validate(value,material_refs):
    expected=_refs(material_refs)
    if not isinstance(value,dict) or not {'version','bindings','records'}<=set(value) or value.get('version') not in SUPPORTED:
        raise ValueError('Unsupported ground material resource version; retain original input')
    canonical_json(value)
    if value['version']==ANCHORED_VERSION:
        anchor=value.get('deformation_anchor')
        if not isinstance(anchor,dict) or set(anchor)!={'version','sites','roads','strokes','vegetation'} or anchor.get('version')!='1.0.0' or not isinstance(anchor.get('vegetation'),dict) or any(not isinstance(anchor.get(k),list) or any(not isinstance(x,dict) for x in anchor[k]) for k in ('sites','roads','strokes')):raise ValueError('복사 지면의 편집 기준이 잘못됐습니다.')
    elif 'deformation_anchor' in value:raise ValueError('복사 지면의 편집 기준에는 명시적인 자원 버전이 필요합니다.')
    bindings=value['bindings'];records=value['records']
    if not isinstance(bindings,dict) or not isinstance(records,dict) or set(bindings)!=expected:
        raise ValueError('Ground material resource bindings do not exactly cover the selected slots')
    for key,record in records.items():
        material_resources.validate(record)
        if key!=record['sha256']:raise ValueError('Ground shader resource identity mismatch')
    if any(not isinstance(key,str) or key not in records for key in bindings.values()):
        raise ValueError('Ground shader resource is missing; do not replace it with a default material')
    # Retained immutable records may be needed by explicit edit history. They
    # are validated but never treated as active material identities.
    return value


def make(material_refs,records_by_ref,previous=None):
    expected=_refs(material_refs)
    if not isinstance(records_by_ref,dict) or set(records_by_ref)!=expected:
        raise ValueError('Capture every explicit ground material reference before publication')
    if previous is None:value={'version':VERSION,'bindings':{},'records':{}}
    else:
        if not isinstance(previous,dict):raise ValueError('Ground material resource container must be an explicit object')
        validate(previous,list(previous.get('bindings',{})));value=deepcopy(previous)
    value['bindings']={}
    for ref,record in records_by_ref.items():
        material_resources.validate(record);key=record['sha256']
        if key in value['records'] and value['records'][key]!=record:raise ValueError('Conflicting immutable ground shader content')
        value['records'][key]=deepcopy(record);value['bindings'][ref]=key
    validate(value,material_refs);return value


def inputs(value,material_refs):
    validate(value,material_refs);copy=deepcopy(value)
    return {ref:copy['records'][key] for ref,key in copy['bindings'].items()}


def remap(value,mapping):
    """Only explicit local reference keys change; shader/opaque bytes do not."""
    if not isinstance(value,dict):raise ValueError('Ground material resource container must be an explicit object')
    validate(value,list(value.get('bindings',{})))
    if not isinstance(mapping,dict) or set(mapping)!=set(value['bindings']) or any(not isinstance(v,str) or not v for v in mapping.values()) or len(set(mapping.values()))!=len(mapping):
        raise ValueError('Ground material import requires a complete collision-free local ID mapping')
    result=deepcopy(value);result['bindings']={mapping[ref]:key for ref,key in value['bindings'].items()}
    validate(result,list(mapping.values()));return result
