"""Conservative appearance-only plan refresh; no geometry or placement compilation."""
import math
from building_creator.core.blueprint.model import BuildingBlueprint
from building_creator.core.contracts.generation import GenerationPlan,PlannedComponent,PlanDiffService
from building_creator.core.values import digest


VALUE_KEYS={'material.color','material.roughness','material.metallic'}


def prepare_values(source,previous,values):
    """Return None unless a saved, fully generated builtin plan proves reuse safe.

    Rules, assets and extension providers retain the normal compiler path; they
    may consume color/roughness as geometry inputs. Unknown data is preserved.
    The caller still performs the normal live preflight and transaction checks.
    """
    if source.read_only or previous is None or previous.input_hash!=source.hash:
        return None
    doc=source.project('parameters','rules','distributions','asset_bindings','overrides','stage_graph');old=doc['parameters']
    changed={k:v for k,v in values.items() if k not in old or old[k]!=v}
    if not changed or not set(changed)<=VALUE_KEYS or doc['rules'] or doc['distributions'] or doc['asset_bindings']:
        return None
    if set(changed)&set(doc['overrides']) or source.component_ids!=set(previous.by_id):
        return None
    from building_creator.sdk import runtime_registry,runtime_packs
    if any(runtime_registry.implementations(kind) for kind in ('GENERATOR','PROFILE_PROVIDER','RULE_PROVIDER','VALIDATOR')):
        return None
    if any(runtime_packs.documents(kind) for kind in ('profiles','rules','distributions')):
        return None
    if any(s['state'] not in ('GENERATED','LOCKED') or (s['state']=='GENERATED' and s.get('dirty_domains'))
           for s in doc['stage_graph']['nodes'].values()):
        return None
    if any(not name.startswith('org.buildingcreator.') for name in source.component_generators):
        return None
    for key,value in changed.items():
        numbers=value if key=='material.color' else [value]
        if not isinstance(numbers,(list,tuple)) or (key=='material.color' and len(numbers)!=4) or any(
                type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=1 for v in numbers):
            raise ValueError('Material values must be finite values in [0, 1]')
    parameters={**old,**changed};stage_inputs={}
    for key,stage in doc['stage_graph']['nodes'].items():
        if stage['state']!='LOCKED':
            stage['state']='GENERATED';stage['dirty_domains']=[]
            if any(k==ref or (ref.endswith('.') and k.startswith(ref))
                   for k in changed for ref in stage.get('inputs',[])):
                stage_inputs[key]=digest({k:v for k,v in parameters.items() if any(
                    k==ref or (ref.endswith('.') and k.startswith(ref)) for ref in stage.get('inputs',[]))})
    target=source.with_generated_parameters(changed,stage_inputs)
    locked={s['stage_type'] for s in doc['stage_graph']['nodes'].values() if s['state']=='LOCKED'}
    result=[]
    for entry in previous.components:
        c=entry.component;state=c['state']
        stage=c.get('extensions',{}).get('org.buildingcreator.authoring',{}).get('stage')
        if state['generation']=='DETACHED' or state['lock']=='LOCKED' or state['override']!='NONE' or stage in locked:
            result.append(entry);continue
        result.append(entry.with_appearance(changed))
    plan=GenerationPlan(target.building_id,target.hash,tuple(result))
    return target,plan,PlanDiffService().diff(previous,plan)
