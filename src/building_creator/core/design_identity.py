"""An explicit immutable RNG namespace, separate from editable design identity."""
from copy import deepcopy
from building_creator.core.values import stable_id,canonical_json
from building_creator.core.blueprint.model import BuildingBlueprint
from building_creator.core.contracts.generation import GenerationPlan,PlannedComponent

KEY='org.buildingcreator.identity_rng'
VERSION='1.0.0'

def mapping(document,bid):
    result={document['building_id']:bid}
    for sid,node in document['stage_graph']['nodes'].items():result[sid]=stable_id('stg',bid,node['stage_type'])
    for cid,c in document['components'].items():
        result[cid]=stable_id('cmp',bid,c.get('slot_key',cid))
        for field,key,prefix in (('anchors','anchor_id','anc'),('ports','port_id','port'),('clearances','clearance_id','clr')):
            for v in c.get(field,[]):result[v[key]]=stable_id(prefix,result[cid],v[key])
    return result

def visit(value,ids):
    if isinstance(value,dict):return {ids.get(k,k):visit(v,ids) for k,v in value.items()}
    if isinstance(value,list):return [visit(v,ids) for v in value]
    return ids.get(value,value) if isinstance(value,str) else deepcopy(value)

def metadata(component,ids):
    """Rebase declared local IDs; metadata payload strings remain values."""
    result={}
    for field,key in (('anchors','anchor_id'),('ports','port_id'),('clearances','clearance_id')):
        if field not in component:continue
        values=deepcopy(component[field])
        for value in values:value[key]=ids.get(value[key],value[key])
        result[field]=values
    return result


def rebase(blueprint,bid,plan=None,restore=None):
    d=blueprint.to_dict();ids=mapping(d,bid);origin=deepcopy(d.get('extensions',{}).get(KEY))
    if restore:ids.update(restore)
    value=visit(d,ids)
    # Roles, tags, route types and arbitrary port capacity are not implicit
    # references, even if a string happens to equal a known document identity.
    for cid,component in d['components'].items():
        value['components'][ids[cid]].update(metadata(component,ids))
    if origin:value['extensions'][KEY]=origin  # This is a seed namespace, never an owner reference.
    copied=d.get('extensions',{}).get('org.buildingcreator.asset_realizations')
    if copied is not None:value['extensions']['org.buildingcreator.asset_realizations']=deepcopy(copied)
    aliases=d.get('extensions',{}).get('org.buildingcreator.asset_image_aliases')
    if aliases is not None:value['extensions']['org.buildingcreator.asset_image_aliases']=deepcopy(aliases)
    result=BuildingBlueprint(value)
    if plan is None:return result
    components=[]
    for c in plan.components:
        original=c.payload;p=visit(original,ids)
        p['component'].update(metadata(original['component'],ids))
        if copied is not None and c.component_id in d['asset_bindings']:
            p['geometry']=deepcopy(c.payload['geometry'])
        components.append(PlannedComponent(p['component']['component_id'],canonical_json(p)))
    return result,GenerationPlan(bid,result.hash,tuple(components))

def imported(blueprint,bid):
    d=blueprint.to_dict();origin=d.get('extensions',{}).get(KEY,{'version':VERSION,'building_id':blueprint.building_id})
    copied=d.get('extensions',{}).get('org.buildingcreator.asset_realizations')
    d['generator']['generator_api_version']=5 if d.get('extensions',{}).get('org.buildingcreator.asset_image_aliases') else (4 if copied.get('version')=='2.0.0' else 3) if copied is not None else 2
    d['extensions'][KEY]=deepcopy(origin)
    return rebase(BuildingBlueprint(d),bid)
