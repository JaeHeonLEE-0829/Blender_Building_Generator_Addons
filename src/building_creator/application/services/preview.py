"""Isolated preview plans derived from the same prepared source as an apply."""
from building_creator.core.blueprint.model import BuildingBlueprint
from building_creator.core.contracts.generation import GenerationPlan,PlanDiffService
from building_creator.core.values import new_id


def isolate_plan(blueprint,plan):
    """Copy verified geometry without recompiling IDs, assets or overrides."""
    document=blueprint.to_dict()
    document['building_id']=new_id('bldg')
    document['parameters']['authoring.mode']='EXACT'
    preview=BuildingBlueprint(document)
    isolated=GenerationPlan(preview.building_id,preview.hash,plan.components)
    return preview,isolated,PlanDiffService().diff(None,isolated)
