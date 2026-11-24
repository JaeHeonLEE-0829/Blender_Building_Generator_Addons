"""Every relevant cross-village wire publication failure restores actual state."""
from unittest.mock import patch
from test_intervillage_utility_native import InterVillageUtilityNative,inventory
from building_creator.blender.adapters.environment import EnvironmentAdapter
from building_creator.blender.utility_runtime import proposal

class InterVillageFailurePhases(InterVillageUtilityNative):
    def test_wire_publication_before_precommit_apply_and_persist(self):
        before=self.state();native=self.physical();resources=inventory();q=proposal(self.scene)
        self.assertFalse(q['blocked'],q['report'])
        original_apply=EnvironmentAdapter.apply;original_persist=EnvironmentAdapter.persist
        for phase in ('BEFORE','PRECOMMIT','APPLY','PERSIST'):
            seen=[]
            def fault(at):
                if phase==at:seen.append(at);raise RuntimeError('injected '+at)
            def apply(adapter,change,context):
                result=original_apply(adapter,change,context)
                if phase=='APPLY' and change.after and change.after.geometry_value('kind')=='ENV_CURVE':
                    seen.append('APPLY');raise RuntimeError('injected APPLY')
                return result
            def persist(adapter,*args,**kwargs):
                result=original_persist(adapter,*args,**kwargs)
                if phase=='PERSIST':seen.append('PERSIST');raise RuntimeError('injected PERSIST')
                return result
            with self.subTest(phase=phase),patch.object(EnvironmentAdapter,'apply',apply),patch.object(EnvironmentAdapter,'persist',persist),self.assertRaises(Exception):
                self.publish(q,fault=fault)
            self.assertEqual(seen,[phase],phase)
            self.assertEqual(before,self.state(),phase);self.assertEqual(native,self.physical(),phase);self.assertEqual(resources,inventory(),phase)
