"""Reuse actual prepared plans without skipping native observation or rollback."""
from unittest.mock import patch
import bpy
from test_fence_topology_native import FenceTopologyNative
from test_ground_modes import inventory
from building_creator.blender import runtime,environment_runtime,village_runtime
from building_creator.blender.parcel_runtime import proposal,preview
from building_creator.blender.adapters.environment import load_environment_plan,EnvironmentAdapter,facts
from building_creator.operators.parcels import cancel_all


class PreparedParcelNative(FenceTopologyNative):
    def publish_prepared(self,p,**kwargs):
        with runtime.MutationGuard():
            for _ in village_runtime.commit_steps(self.scene,p['source_environment'],p['environment'],p['source_city'],p['city'],input_validator=p['validate'],prepared_environment=p['preparation'],**kwargs):pass

    def test_actual_proposal_preview_commit_generate_once_and_keep_native_checks(self):
        self.prepare()
        from building_creator.generators.environment import EnvironmentGenerator
        counter=patch.object(EnvironmentGenerator,'generate',autospec=True,side_effect=EnvironmentGenerator.generate)
        full_generated=counter.start()
        try:
            with patch.object(environment_runtime,'prepare_environment',wraps=environment_runtime.prepare_environment) as generated:
                p=proposal(self.scene)
                self.assertEqual(1,generated.call_count)
                with patch.object(environment_runtime,'prepare_environment',side_effect=AssertionError('Preview rebuilt prepared environment')):
                    preview(self.scene,p)
            checked={'before':0,'after':0};original=p['validate']
            def before():checked['before']+=1;return original()
            def after(adapter):checked['after']+=1;return original.after_apply(adapter)
            before.after_apply=after;p['validate']=before
            with patch.object(village_runtime,'prepare_environment',side_effect=AssertionError('Commit rebuilt prepared environment')):
                self.publish_prepared(p)
            self.assertGreaterEqual(checked['before'],2);self.assertGreaterEqual(checked['after'],1)
            # The single village also has one legitimate internal local-frame
            # projection. Count whole-authority preparation separately rather
            # than mistaking that recursion for a second preview/commit plan.
            top=[call for call in full_generated.call_args_list if not call.args[1]._local]
            local=[call for call in full_generated.call_args_list if call.args[1]._local]
            self.assertEqual(1,len(top));self.assertEqual(1,len(local))
            actual=load_environment_plan(self.scene)
            self.assertEqual([(e.component_id,e.payload_json) for e in p['plan'].components],[(e.component_id,e.payload_json) for e in actual.components]);self.health()
        finally:counter.stop();cancel_all()

    def test_prepared_fault_cancel_and_mutated_target_restore_exact_resources(self):
        self.prepare();p=proposal(self.scene);before=self.state();ids=inventory();native={o.as_pointer():facts(o) for o in self.scene.objects}
        apply=EnvironmentAdapter.apply
        def broken(adapter,change,context):apply(adapter,change,context);raise RuntimeError('Prepared actual mutation fault')
        with patch.object(EnvironmentAdapter,'apply',broken),self.assertRaisesRegex(RuntimeError,'Prepared'):
            self.publish_prepared(p)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(native,{o.as_pointer():facts(o) for o in self.scene.objects})
        from threading import Event
        stop=Event()
        def cancelled(adapter,change,context):result=apply(adapter,change,context);stop.set();return result
        with patch.object(EnvironmentAdapter,'apply',cancelled),self.assertRaises(Exception):self.publish_prepared(p,cancelled=stop.is_set)
        self.assertTrue(stop.is_set());self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        p['environment'].data['extensions']['unexpected_target']={'value':[1]}
        with self.assertRaisesRegex(ValueError,'준비 이후'):self.publish_prepared(p)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.health()
