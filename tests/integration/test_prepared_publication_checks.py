"""Fresh native checks around empty preparation stages, never cached at yields."""
from unittest.mock import patch
import bpy
from test_road_proposal_worker_native import RoadProposalWorkerNative
from test_ground_modes import inventory
from building_creator.blender import road_runtime,runtime,village_runtime
from building_creator.blender.adapters.environment import EnvironmentAdapter,facts
from building_creator.blender.adapters.environment_city import EnvironmentCityAdapter
from building_creator.operators import roads


class PreparedPublicationChecks(RoadProposalWorkerNative):
    def capture(self):
        self.setup_road();p=road_runtime.proposal(self.scene);self.assertFalse(p['blocked'],p['report'])
        calls=[];original=p['validate']
        def validate():calls.append('fresh');return original()
        for key in ('after_apply','after_apply_steps'):setattr(validate,key,getattr(original,key))
        p['validate']=validate
        return p,calls

    def test_prepared_no_staging_checks_freshly_before_snapshot_and_after_yields(self):
        p,calls=self.capture();events=[];snapshot=EnvironmentCityAdapter.snapshot_steps;begin=EnvironmentCityAdapter.begin
        def captured(adapter,*args,**kw):
            self.assertEqual(1,len(calls));events.append('snapshot');return (yield from snapshot(adapter,*args,**kw))
        def checked(adapter,*args,**kw):
            self.assertEqual(1,len(calls));result=begin(adapter,*args,**kw);self.assertEqual(2,len(calls));events.append('begin');return result
        with patch.object(EnvironmentCityAdapter,'snapshot_steps',captured),patch.object(EnvironmentCityAdapter,'begin',checked):self.publish_prepared(p)
        self.assertEqual(['snapshot','begin'],events);self.assertEqual(2,len(calls));self.health()

    def test_native_edits_at_each_read_only_checkpoint_block_before_snapshot_and_are_preserved(self):
        p,calls=self.capture();raw=self.state();ids=inventory();obj=next(o for o in self.scene.objects if o.get('bc_environment_component') in p['report']['changed_components']);z=obj.data.vertices[0].co.z
        for phase in ('BEFORE','PRECOMMIT'):
            def fault(at):
                if at==phase:obj.data.vertices[0].co.z=z+.00001;obj.data.update();bpy.context.view_layer.update()
            with patch.object(EnvironmentCityAdapter,'snapshot_steps',side_effect=AssertionError('Snapshot before stale native input rejected')):
                with self.assertRaises(ValueError):self.publish_prepared(p,fault=fault)
            self.assertEqual(raw,self.state());self.assertEqual(ids,inventory());self.assertNotEqual(z,obj.data.vertices[0].co.z)
            obj.data.vertices[0].co.z=z;obj.data.update();bpy.context.view_layer.update()
        self.health()

    def test_lock_after_empty_staging_is_not_cached_and_pre_requested_cancel_does_no_native_work(self):
        p,calls=self.capture();before=self.state();ids=inventory();obj=next(o for o in self.scene.objects if o.get('bc_environment_component') in p['report']['changed_components'])
        def fault(at):
            if at=='PRECOMMIT':obj['bc_locked']=True
        try:
            with self.assertRaises(ValueError):self.publish_prepared(p,fault=fault)
            self.assertTrue(obj['bc_locked']);self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        finally:del obj['bc_locked']
        calls.clear()
        with self.assertRaises(Exception):self.publish_prepared(p,cancelled=lambda:True)
        self.assertFalse(calls);self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.health()

    def test_resource_staging_keeps_original_checks_before_and_after_publication(self):
        p,calls=self.capture();events=[]
        class Publication:
            def __init__(self,package):pass
            def publish(s):self.assertEqual(1,len(calls));events.append('publish')
            def verify(s):events.append('verify')
            def rollback(s):events.append('rollback')
        with patch('building_creator.blender.persistence.village_resources.Publication',Publication):self.publish_prepared(p,resource_package=object())
        self.assertEqual(4,len(calls));self.assertEqual('publish',events[0]);self.assertNotIn('rollback',events);self.health()

    def test_unprepared_publication_retains_original_native_checkpoints(self):
        p,calls=self.capture()
        with runtime.MutationGuard():
            for _ in village_runtime.commit_steps(self.scene,p['source_environment'],p['environment'],p['source_city'],p['city'],input_validator=p['validate']):pass
        self.assertEqual(4,len(calls));self.health()

    def test_operator_enters_monitored_guard_before_fresh_validation_and_rejects_stale_input(self):
        p,calls=self.capture();original=p['validate'];seen=[]
        def checked():
            self.assertTrue(self.scene.bc_environment.busy);self.assertTrue(roads._active);seen.append(True);return original()
        checked.after_apply=original.after_apply;checked.after_apply_steps=original.after_apply_steps;p['validate']=checked
        roads._drafts[self.scene.as_pointer()]=p
        self.scene.bc_environment.road_edit_width+=.1;before=self.state();ids=inventory()
        self.assertEqual({'CANCELLED'},bpy.ops.building_creator.road_edit(action='APPLY'))
        self.assertEqual(1,len(seen));self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertFalse(self.scene.bc_environment.busy);self.assertFalse(roads._active)
