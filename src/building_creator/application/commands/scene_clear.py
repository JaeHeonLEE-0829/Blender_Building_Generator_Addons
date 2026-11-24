"""Transient scene-membership command; authoritative building designs stay intact."""
from dataclasses import dataclass
from building_creator.core.contracts.generation import GenerationPlan,PlannedComponent,PlanDiffService
from building_creator.core.values import digest

@dataclass(frozen=True)
class SceneMembership:
    building_id: str
    members: tuple

    @property
    def hash(self):return digest([self.building_id,self.members])

    def plan(self):
        return GenerationPlan(self.building_id,self.hash,tuple(PlannedComponent.create(
            {'component_id':cid,'state':{'generation':'GENERATED'}},
            {'kind':'SCENE_MEMBER'}) for cid in self.members))

def clear_plans(owner,members):
    before=SceneMembership(owner,tuple(members)).plan()
    desired=SceneMembership(owner,())
    after=desired.plan()
    return desired,before,after,PlanDiffService().diff(before,after)
