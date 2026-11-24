import unittest
from building_creator.core.contracts.generation import GenerationPlan,PlannedComponent
from building_creator.validation.reconciliation import reconcile,reconcile_steps


class ReconciliationStepsTests(unittest.TestCase):
    def test_pauses_preserve_evidence_order_and_plan(self):
        parts=tuple(PlannedComponent.create({'component_id':key,'state':{'generation':state}},
            {'vertices':[[0,0,0]]}) for key,state in (
                ('missing','GENERATED'),('duplicate','GENERATED'),('detached','DETACHED')))
        plan=GenerationPlan('building','input',parts);before=plan.hash
        bindings=[{'component_id':'duplicate','plan_hash':'old','realized_hash':'a','actual_hash':'b'},
                  {'component_id':'duplicate','plan_hash':parts[1].hash,'actual_hash':'a','realized_hash':'a'},
                  {'component_id':'detached'}, {'component_id':'orphan'},
                  {'component_id':'independent','detached':True}]
        expected=[('BC.BINDING.DUPLICATE','duplicate',1,2),('BC.BINDING.MISSING','missing',1,0),
            ('BC.BINDING.STALE','duplicate',parts[1].hash,'old'),
            ('BC.EXTERNAL_EDIT.CONFLICT','duplicate','a','b'),('BC.BINDING.ORPHAN','orphan',0,1)]
        steps=reconcile_steps(plan,bindings,time_budget=0);pauses=0
        while True:
            try:next(steps);pauses+=1
            except StopIteration as done:actual=done.value;break
        self.assertGreater(pauses,3);self.assertEqual(expected,actual)
        self.assertEqual(actual,reconcile(plan,bindings));self.assertEqual(before,plan.hash)


if __name__=='__main__':unittest.main()
