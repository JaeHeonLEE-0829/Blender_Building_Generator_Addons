from types import SimpleNamespace
import unittest

from building_creator.application.services.diagnostics import Diagnostics
from building_creator.application.services.transaction import BuildingTransaction,TransactionFailure
from building_creator.core.contracts.generation import GenerationPlan,PlannedComponent,PlanDiffService
from building_creator.core.values import digest,new_id


class DependencyValidation(unittest.TestCase):
    def test_preflight_dependency_failure_leaves_adapter_untouched(self):
        document=SimpleNamespace(building_id=new_id('bldg'),hash=digest('source'))
        part=PlannedComponent.create({'component_id':new_id('cmp'),'state':{'generation':'GENERATED'}},{'kind':'TEST'})
        plan=GenerationPlan(document.building_id,document.hash,(part,));changes=PlanDiffService().diff(None,plan)
        class Adapter:
            begun=False
            def snapshot(self,owner):raise AssertionError('Snapshot must not begin')
            def begin(self,context):self.begun=True
        adapter=Adapter();diagnostics=Diagnostics()
        def check():raise ValueError('missing source')
        steps=BuildingTransaction(adapter,diagnostics).execute_steps(document,None,plan,changes,diagnostics.operation(),validate=check)
        with self.assertRaisesRegex(ValueError,'missing source'):next(steps)
        self.assertFalse(adapter.begun)

    def test_late_dependency_failure_restores_persisted_data_and_scene(self):
        document=SimpleNamespace(building_id=new_id('bldg'),hash=digest('source'))
        part=PlannedComponent.create({'component_id':new_id('cmp'),'state':{'generation':'GENERATED'}},{'kind':'TEST'})
        plan=GenerationPlan(document.building_id,document.hash,(part,));changes=PlanDiffService().diff(None,plan)
        class Adapter:
            def __init__(self):self.scene=[];self.document='original';self.committed=False
            def snapshot(self,owner):return (list(self.scene),self.document)
            def signature(self,snapshot):return snapshot
            def snapshot_signature(self,owner):return (list(self.scene),self.document)
            def begin(self,context):pass
            def apply(self,change,context):self.scene.append(change.component_id)
            def bindings(self,owner):return [{'component_id':part.component_id,'plan_hash':part.hash,'actual_hash':'x','realized_hash':'x'}]
            def persist(self,doc,actual):self.document='changed'
            def commit(self,context):self.committed=True
            def restore(self,snapshot,context):self.scene[:]=snapshot[0];self.document=snapshot[1]
        adapter=Adapter();diagnostics=Diagnostics();calls=[]
        def check():
            calls.append((list(adapter.scene),adapter.document))
            if len(calls)==4:raise ValueError('resource changed before commit')
        steps=BuildingTransaction(adapter,diagnostics).execute_steps(document,None,plan,changes,diagnostics.operation(),validate=check)
        with self.assertRaises(TransactionFailure) as failure:
            for _ in steps:pass
        self.assertEqual('ROLLED_BACK',failure.exception.receipt['outcome'])
        self.assertEqual(([], 'original'),(adapter.scene,adapter.document));self.assertFalse(adapter.committed)
        self.assertEqual('changed',calls[-1][1])
