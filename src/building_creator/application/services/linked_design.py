"""Propose every affected plot before a shared design is realized."""
from building_creator.core.city import footprint, collisions
from building_creator.core.contracts.generation import GenerationPlan, PlanDiffService
from building_creator.core.values import digest
from building_creator.application.commands.environment import connect_placement
from building_creator.application.services.environment_city import EnvironmentCityDocument, combined_plan
from building_creator.generators.environment import EnvironmentGenerator


class LinkedDesignDocument:
    def __init__(self, blueprint, environments):
        self.blueprint = blueprint
        self.environments = tuple(environments)
        self.building_id = blueprint.building_id
        self.hash = digest([blueprint.hash, [d.hash for d in self.environments]])


def prepare(blueprint, previous, plan, inputs):
    """inputs: (old environment, city, saved plan, design footprints) per scene.

    All inputs are pure values. No building or placement is moved on conflict.
    A source shared by several cities updates all linked plots atomically.
    """
    documents, old_plans, plans, planners = [], [previous], [plan], []
    shape = footprint(blueprint.to_dict()['parameters'])
    for old, city, old_plan, shapes in inputs:
        info = {**shapes, blueprint.building_id: shape}
        env = old
        for pid, p in city.data['placements'].items():
            if p['design_id'] != blueprint.building_id:
                continue
            world=city.world_placements(old.data.get('frames'))
            hits = collisions(world[pid], shape, world, info, exclude=pid)
            if hits:
                raise ValueError('설계 변경이 다른 건물과 겹칩니다: '+pid+' / '+', '.join(hits))
            if p.get('environment_id') == old.building_id:
                site = env.data['sites'].get(p.get('site_id'))
                if site is None:
                    raise ValueError('대지 연결이 끊어졌습니다: '+pid)
                env, _ = connect_placement(env, city, pid, shape, site['ground_id'],
                                          margin=site.get('margin', 3.), follow=False)
        planner = EnvironmentGenerator(); planner.seed(old, old_plan)
        generated = planner.generate(env)
        doc = EnvironmentCityDocument(env, city)
        documents.append(doc); planners.append(planner)
        old_plans.append(combined_plan(EnvironmentCityDocument(old, city), old_plan, city.plan(old.data.get('frames'))))
        plans.append(combined_plan(doc, generated, city.plan(env.data.get('frames'))))
    document = LinkedDesignDocument(blueprint, documents)
    before = GenerationPlan(blueprint.building_id, '', tuple(c for p in old_plans for c in p.components))
    after = GenerationPlan(blueprint.building_id, document.hash, tuple(c for p in plans for c in p.components))
    return document, before, after, PlanDiffService().diff(before, after), plans, old_plans, planners
