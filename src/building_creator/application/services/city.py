"""City mutations use the same diff, transaction, reconciliation and receipts."""
from building_creator.core.contracts.generation import PlanDiffService,ChangeSet
from building_creator.application.services.transaction import BuildingTransaction
from building_creator.validation.reconciliation import reconcile
from building_creator.core.values import stable_id


class CityGenerationInput:
    """Transaction input includes the authoritative environment frame context."""
    def __init__(self,city,plan):
        self.city=city;self.building_id=city.building_id;self.hash=plan.input_hash
    def dumps(self):return self.city.dumps()


class CityService:
    def __init__(self,adapter,diagnostics):
        self.adapter=adapter; self.diagnostics=diagnostics

    def execute(self,previous,desired,cancelled=lambda:False,progress=None,accepted_placements=()):
        steps=self.execute_steps(previous,desired,cancelled,progress,accepted_placements)
        while True:
            try:next(steps)
            except StopIteration as done:return done.value

    def execute_steps(self,previous,desired,cancelled=lambda:False,progress=None,accepted_placements=()):
        frames=self.adapter.frames() if hasattr(self.adapter,'frames') else None
        old=previous.plan(frames) if previous else None
        if old:
            issues=reconcile(old,self.adapter.bindings(previous.building_id))
            accepted={stable_id('cmp',previous.building_id,'placement',pid) for pid in accepted_placements}
            issues=[issue for issue in issues if not (issue[0]=='BC.EXTERNAL_EDIT.CONFLICT' and issue[1] in accepted)]
            if issues:
                raise ValueError('City needs reconciliation / 도시 배치 상태를 확인하세요: '+str(issues[:3]))
        plan=desired.plan(frames); changes=PlanDiffService().diff(old,plan)
        changes=ChangeSet(changes.building_id,changes.before_hash,changes.after_hash,tuple(sorted(
            changes.changes,key=lambda c:0 if (c.after or c.before).payload['geometry']['kind']=='CITY_DESIGN' else 1)))
        if hasattr(self.adapter,'configure_changes'):self.adapter.configure_changes(changes)
        self.adapter.accepted_transforms=frozenset(accepted_placements)
        context=self.diagnostics.operation()
        self.diagnostics.trace('CITY.BEGIN',context,{'city_id':desired.building_id})
        authority=CityGenerationInput(desired,plan) if plan.input_hash!=desired.hash else desired
        return (yield from BuildingTransaction(self.adapter,self.diagnostics).execute_steps(
            authority,old,plan,changes,context,cancelled,progress=progress))

    def health(self,document):
        frames=self.adapter.frames() if hasattr(self.adapter,'frames') else None
        return reconcile(document.plan(frames),self.adapter.bindings(document.building_id))
