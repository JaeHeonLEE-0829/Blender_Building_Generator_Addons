"""Versioned whole-building presets and identity-preserving profile transitions."""
from copy import deepcopy
from datetime import datetime, timezone
from building_creator.core.blueprint.model import BuildingBlueprint
from building_creator.core.values import stable_id, digest
from building_creator.profiles.authoring import create_blueprint, compile_blueprint, PROFILES

PRESET_FORMAT='org.buildingcreator.building_preset'
PRESET_VERSION='1.0.0'


def capture_preset(blueprint,name):
    if blueprint.read_only:
        raise ValueError('Future Blueprint cannot be saved as an editable preset')
    name=name.strip()
    if not name or len(name)>120:
        raise ValueError('Preset name must contain 1–120 characters')
    document=blueprint.to_dict()
    document.pop('snapshots',None)
    return {'format':PRESET_FORMAT,'version':PRESET_VERSION,'name':name,
            'created_at':datetime.now(timezone.utc).isoformat(),'blueprint':document,
            'blueprint_hash':digest(document)}


def validate_preset(preset):
    if preset.get('format')!=PRESET_FORMAT or preset.get('version')!=PRESET_VERSION:
        raise ValueError('Unsupported preset format/version; file left unchanged')
    if not isinstance(preset.get('name'),str) or not 1<=len(preset['name'].strip())<=120:
        raise ValueError('Invalid preset name')
    if digest(preset.get('blueprint'))!=preset.get('blueprint_hash'):
        raise ValueError('Preset checksum mismatch')
    blueprint=BuildingBlueprint(preset['blueprint'])
    if blueprint.read_only:
        raise ValueError('Preset requires a newer generator')
    return blueprint


def _protected(component,document):
    state=component['state']
    stage=component.get('extensions',{}).get('org.buildingcreator.authoring',{}).get('stage')
    return (state['generation']=='DETACHED' or state['override']!='NONE' or state['lock']=='LOCKED'
            or document['asset_bindings'].get(component['component_id'],{}).get('binding_mode')=='EXACT'
            or any(n['stage_type']==stage and n['state']=='LOCKED'
                   for n in document['stage_graph']['nodes'].values()))


def switch_profile(blueprint,profile):
    """Replace the built-in base, retaining authored custom values and protections."""
    if profile not in PROFILES:
        raise ValueError('Unknown building profile')
    old=blueprint.to_dict()
    if old['parameters'].get('authoring.mode','AUTO')!='AUTO':
        raise ValueError('Switch to Auto editing mode before changing building type / 자동 제작 모드에서 전환하세요')
    source=old['parameters']['building.type']
    if source==profile:
        return blueprint
    fresh=create_blueprint(profile,building_id=blueprint.building_id,
                           seed=old['parameters']['building.seed']).to_dict()
    documents=old['extensions'].get('org.buildingcreator.profiles',{}).get('documents',[])
    base_id=stable_id('prof','builtin',source)
    prior=next((d['parameters'] for d in documents if d['profile_id']==base_id),
               create_blueprint(source).to_dict()['parameters'])
    base=fresh['extensions']['org.buildingcreator.profiles']['documents'][0]
    def change(d):
        params=d['parameters']
        for key,value in prior.items():
            if key not in base['parameters'] and params.get(key)==value:
                params.pop(key,None)
        for key,value in base['parameters'].items():
            if key not in params or params[key]==prior.get(key):
                params[key]=deepcopy(value)
        if 'building.type' in d['overrides']:
            raise ValueError('Building type has an explicit override; release it before switching')
        params['building.type']=profile
        d['extensions']['org.buildingcreator.authoring']['profile']=profile
        d['extensions'].setdefault('org.buildingcreator.profiles',{})['documents']=[
            base,*[v for v in documents if v['profile_id']!=base_id]]
        d['profile_stack']=[fresh['profile_stack'][0],*[v for v in d['profile_stack'] if v['profile_id']!=base_id]]
        for sid,node in d['stage_graph']['nodes'].items():
            template=fresh['stage_graph']['nodes'].get(sid)
            if template:
                for key in ('depends_on','dependents','inputs'):
                    node[key]=deepcopy(template[key])
        if d['metadata'].get('display_name')==source.title():
            d['metadata']['display_name']=profile.title()
    return compile_blueprint(blueprint.edited(change))


def _rebase(document,bid):
    """Remap local identities and every reference; external asset/plugin IDs stay exact."""
    source=deepcopy(document)
    mapping={source['building_id']:bid}
    for sid,node in source['stage_graph']['nodes'].items():
        mapping[sid]=stable_id('stg',bid,node['stage_type'])
    for cid,component in source['components'].items():
        mapping[cid]=stable_id('cmp',bid,component.get('slot_key',cid))
        for field,key,prefix in (('anchors','anchor_id','anc'),('ports','port_id','port'),
                                 ('clearances','clearance_id','clr')):
            for value in component.get(field,[]):
                mapping[value[key]]=stable_id(prefix,mapping[cid],value[key])
    def visit(value):
        if isinstance(value,dict):
            return {mapping.get(k,k):visit(v) for k,v in value.items()}
        if isinstance(value,list):
            return [visit(v) for v in value]
        return mapping.get(value,value) if isinstance(value,str) else value
    return visit(source)


def apply_preset(target,preset):
    """Reuse a whole design on an existing identity without overwriting protected work."""
    source=validate_preset(preset)
    old=target.to_dict()
    incoming=_rebase(source.to_dict(),target.building_id)
    incoming['revision']=old['revision']
    incoming['metadata']['created_at']=old['metadata']['created_at']
    incoming['metadata']['modified_at']=datetime.now(timezone.utc).isoformat()
    incoming['metadata']['display_name']=preset['name']
    incoming['snapshots']=old.get('snapshots',[])
    # Never discard unknown top-level or extension data belonging to the target.
    for key,value in old.items():
        if key not in incoming:
            incoming[key]=value
    for key,value in old.get('extensions',{}).items():
        if not key.startswith('org.buildingcreator.'):
            incoming['extensions'][key]=value
    incoming['overrides'].update(old['overrides'])
    for sid,node in old['stage_graph']['nodes'].items():
        if node['state']=='LOCKED':
            incoming['stage_graph']['nodes'][sid]=node
        elif sid in incoming['stage_graph']['nodes']:
            merged=incoming['stage_graph']['nodes'][sid]
            for key,value in node.items():
                if key not in merged:
                    merged[key]=value
            for key,value in node.get('extensions',{}).items():
                if not key.startswith('org.buildingcreator.'):
                    merged.setdefault('extensions',{})[key]=value
    protected={cid for cid,c in old['components'].items() if _protected(c,old)}
    # Required hosts survive with protected dependents even when a preset lacks them.
    pending=list(protected)
    while pending:
        c=old['components'][pending.pop()]
        for ref in [c.get('host_id')]+[v['target_component_id'] for v in c['dependencies'] if v.get('required',True)]:
            if ref and ref not in incoming['components'] and ref not in protected:
                protected.add(ref); pending.append(ref)
    for cid in protected:
        incoming['components'][cid]=old['components'][cid]
        if cid in old['asset_bindings']:
            incoming['asset_bindings'][cid]=old['asset_bindings'][cid]
    for cid,c in incoming['components'].items():
        previous=old['components'].get(cid,{})
        for key,value in previous.items():
            if key not in c:
                c[key]=value
        for key,value in previous.get('extensions',{}).items():
            if not key.startswith('org.buildingcreator.'):
                c.setdefault('extensions',{})[key]=value
    candidate=target.edited(lambda d:(d.clear(),d.update(incoming)))
    return compile_blueprint(candidate)
