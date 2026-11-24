import unittest
from dataclasses import replace
from building_creator.application.services.prepared_environment import PreparedEnvironment
from building_creator.generators.environment import hillside,EnvironmentGenerator
from building_creator.core.contracts.generation import PlannedComponent


class PreparedEnvironmentTests(unittest.TestCase):
    def fixture(self):
        before=hillside(size=16,road=False)
        before=before.edited(lambda d:d['extensions'].update(future={'typed':[1,False,{'preserve':'literal'}]}))
        after=before.edited(lambda d:d.update(seed=43));planner=EnvironmentGenerator();old=planner.generate(before)
        planner.seed(before,old);plan=planner.generate(after)
        return before,after,old,plan,planner

    def test_reuse_keeps_exact_plan_transport_and_authority_unchanged(self):
        before,after,old,plan,planner=self.fixture();raw=(before.dumps(),after.dumps());entries=tuple((e.component_id,e.payload_json) for e in plan.components)
        receipt=PreparedEnvironment.capture(before,after,old,plan,planner)
        reused,reused_planner=receipt.resolve(before,after,old)
        self.assertIs(plan,reused);self.assertIs(planner,reused_planner)
        self.assertEqual(entries,tuple((e.component_id,e.payload_json) for e in reused.components));self.assertEqual(raw,(before.dumps(),after.dumps()))

    def test_opaque_scalar_type_change_cannot_hide_behind_canonical_hash(self):
        before,after,old,plan,planner=self.fixture();receipt=PreparedEnvironment.capture(before,after,old,plan,planner);canonical=after.hash
        after.data['extensions']['future']['typed'][0]=1.0
        self.assertEqual(canonical,after.hash)
        with self.assertRaisesRegex(ValueError,'변경'):receipt.resolve(before,after,old)

    def test_changed_transport_with_same_owner_and_input_hash_is_rejected(self):
        before,after,old,plan,planner=self.fixture();receipt=PreparedEnvironment.capture(before,after,old,plan,planner)
        entry=plan.components[0];payload=entry.payload;payload['geometry']['future_scalar']=.125
        changed=PlannedComponent.create(payload['component'],payload['geometry'])
        object.__setattr__(plan,'components',(changed,*plan.components[1:]))
        with self.assertRaisesRegex(ValueError,'변경'):receipt.resolve(before,after,old)

    def test_other_source_or_plan_cannot_be_silently_substituted(self):
        before,after,old,plan,planner=self.fixture();receipt=PreparedEnvironment.capture(before,after,old,plan,planner)
        other=before.edited(lambda d:d['extensions'].update(other=[True]))
        with self.assertRaisesRegex(ValueError,'변경'):receipt.resolve(other,after,old)
        with self.assertRaisesRegex(ValueError,'변경'):receipt.resolve(before,after,replace(old,input_hash='different'))
        with self.assertRaisesRegex(ValueError,'원본'):PreparedEnvironment.capture(before,after,None,plan,planner)
