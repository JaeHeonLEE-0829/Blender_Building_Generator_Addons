"""Separate destruction authoring from explicit heavyweight simulation construction."""
from copy import deepcopy
from building_creator.generators.destruction.fracture import fracture_mesh
from building_creator.core.values import stable_id,seed_for


def build_simulation(blueprint,plan,component_id,cuts=(2,2,2)):
    source=plan.by_id[component_id]
    component=source.payload['component']
    if component['state']['generation']=='DETACHED' or component['state']['override']!='NONE':
        raise ValueError('Simulation construction cannot replace detached or overridden components')
    fragments=fracture_mesh(source.payload['geometry'],cuts)
    def edit(doc):
        original=doc['components'][component_id]
        original['state']['lock']='LOCKED'
        original.setdefault('extensions',{})['org.buildingcreator.simulation']={'hidden':True,'source':component_id}
        for i,geometry in enumerate(fragments):
            cid=stable_id('cmp',component_id,'fracture',i)
            fragment=deepcopy(component)
            fragment.update(component_id=cid,component_type='FRACTURE_FRAGMENT',semantic='DESTRUCTION.FRAGMENT',
                            slot_key=f'fracture.{i}',host_id=component_id,seed=seed_for(component.get('seed',0),'fracture',i),
                            anchors=[],ports=[],clearances=[],dependencies=[{'target_component_id':component_id,'type':'PHYSICS','required':True}])
            fragment['state']={'generation':'GENERATED','override':'OVERRIDDEN','lock':'UNLOCKED','health':'VALID'}
            fragment['generator']={'id':'org.buildingcreator.fracture','version':'1.0.0','api_version':1}
            fragment['extensions']={'org.buildingcreator.fracture':{'geometry':geometry}}
            doc['components'][cid]=fragment
    return blueprint.edited(edit)
