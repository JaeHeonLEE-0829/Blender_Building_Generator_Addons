"""Explicit cross-village wire disconnection in an isolated scene."""
from unittest.mock import patch
import bpy
from test_intervillage_utility_native import InterVillageUtilityNative
from test_ground_modes import inventory
from building_creator.application.commands.facilities import propose as facility_proposal
from building_creator.application.commands.village import remove
from building_creator.application.services.transaction import TransactionFailure
from building_creator.blender.adapters.environment import EnvironmentAdapter,load_environment,load_environment_plan,facts
from building_creator.blender.utility_runtime import proposal as wire_proposal


class VillageCrossUtilityDeleteNative(InterVillageUtilityNative):
    def test_cross_wire_bundle_save_delete_and_exact_recovery(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from building_creator.blender.ground_sources import target_objects
        from building_creator.blender.persistence.villages import read
        from building_creator.blender.adapters.city import load_city
        from building_creator.operators.village import _drafts,cancel_all
        linked=wire_proposal(self.scene);self.assertFalse(linked['blocked'],linked['report']);self.publish(linked)
        env=load_environment(self.scene);city=load_city(self.scene);vid=self.villages[0];sid=linked['report']['span_id'];span=env.data['utility_spans'][sid]
        extra=next(fid for fid,f in env.data['facilities'].items() if f['owner_id']==vid and fid!=self.source)
        q=facility_proposal(env,city,env.data['facilities'][extra]['region_id'],'REMOVE',facility_id=extra);self.assertFalse(q['blocked'],q['report']);self.publish(q)
        env=load_environment(self.scene);city=load_city(self.scene);gid=next(k for k,g in env.data['grounds'].items() if g.get('owner_id')==vid);target=env.data['grounds'][gid]['target_ground_id']
        ground=target_objects(self.scene,env,target)[0];other=env.data['facilities'][self.target]
        with TemporaryDirectory() as tmp,patch('building_creator.blender.thumbnail_jobs.village'):
            path=Path(tmp)/'cross.bcvillage.json'
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='SAVE',village_id=vid,filepath=str(path),include_connections=True,include_cross_utility=True,include_linked_ground=True))
            bundle,_=read(path);self.assertEqual('1.7.0',bundle['version']);self.assertEqual(span,bundle['payload']['cross_utility_backup']['spans'][sid])
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='DELETE',village_id=vid,remove_terrain=True,remove_internal_utility=True,disconnect_cross_utility=True,retain_utility=True))
            before=self.state();ids=inventory();self.scene.bc_environment.ground=ground
            try:
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(path),recover_link=True,recover_cross_utility=True))
                self.assertEqual([sid],_drafts[self.scene.as_pointer()]['recovery_cross_ids'])
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='CANCEL'));self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
                from building_creator.application.commands.village_exact_recovery import prepare
                recovered=prepare(load_environment(self.scene),load_city(self.scene),bundle,restore_link=True,restore_cross=True)
                def fail(stage):
                    if stage=='PRECOMMIT':raise RuntimeError('cross recovery injected failure')
                with self.assertRaisesRegex(Exception,'cross recovery injected failure'):self.publish(recovered,fault=fail)
                self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(path),recover_link=True,recover_cross_utility=True))
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='APPLY'))
                restored=load_environment(self.scene);self.assertEqual(span,restored.data['utility_spans'][sid]);self.assertEqual(other,restored.data['facilities'][self.target])
            finally:cancel_all()

    def test_delete_with_explicit_wire_archive_keeps_foreign_pole_and_rolls_back(self):
        from building_creator.application.commands.utility_connections import HISTORY
        linked=wire_proposal(self.scene);self.assertFalse(linked['blocked'],linked['report']);self.publish(linked)
        env=load_environment(self.scene);vid=self.villages[0];sid=linked['report']['span_id'];span=env.data['utility_spans'][sid]
        extra=next(fid for fid,f in env.data['facilities'].items() if f['owner_id']==vid and fid!=self.source)
        q=facility_proposal(env,self.city,env.data['facilities'][extra]['region_id'],'REMOVE',facility_id=extra)
        self.assertFalse(q['blocked'],q['report']);self.publish(q);env=load_environment(self.scene)
        desired,town,_=remove(env,self.city,vid,True,remove_internal_utility=True,disconnect_cross_utility=True,retain_utility=True)
        before=self.state();resources=inventory();native=self.physical();foreign=env.data['facilities'][self.target]
        persist=EnvironmentAdapter.persist
        def fail(adapter,*args):persist(adapter,*args);raise RuntimeError('archive cross delete failure')
        with patch.object(EnvironmentAdapter,'persist',fail),self.assertRaisesRegex(TransactionFailure,'archive cross delete failure'):
            self.publish({'environment':desired,'city':town})
        self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(native,self.physical())
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='DELETE',village_id=vid,remove_terrain=True,remove_internal_utility=True,disconnect_cross_utility=True,retain_utility=True))
        actual=load_environment(self.scene);self.assertEqual(span,actual.data['extensions'][HISTORY]['retired'][sid]);self.assertEqual(foreign,actual.data['facilities'][self.target]);self.assertNotIn(vid,actual.data['villages'])

    def test_explicit_cross_disconnection_preserves_other_village_and_rolls_back(self):
        linked=wire_proposal(self.scene);self.assertFalse(linked['blocked'],linked['report']);self.publish(linked)
        env=load_environment(self.scene);vid=self.villages[0]
        # Fixture preparation: remove the unrelated, unconnected pole using
        # its ordinary explicit facility command before the operation tested.
        extra=next(fid for fid,f in env.data['facilities'].items() if f['owner_id']==vid and fid!=self.source)
        q=facility_proposal(env,self.city,env.data['facilities'][extra]['region_id'],'REMOVE',facility_id=extra)
        self.assertFalse(q['blocked'],q['report']);self.publish(q);env=load_environment(self.scene)
        desired,town,_=remove(env,self.city,vid,True,remove_internal_utility=True,disconnect_cross_utility=True)
        plan=load_environment_plan(self.scene);entry=next(e for e in plan.components if e.component['semantic']=='facility:'+self.target)
        foreign=next(o for o in self.scene.objects if o.get('bc_environment_component')==entry.component_id)
        foreign_record=(foreign.as_pointer(),foreign.data.as_pointer(),facts(foreign));before=self.state();resources=inventory();native=self.physical()
        persist=EnvironmentAdapter.persist
        def fail(adapter,*args):persist(adapter,*args);raise RuntimeError('injected cross delete persist')
        with patch.object(EnvironmentAdapter,'persist',fail),self.assertRaisesRegex(TransactionFailure,'injected cross delete persist'):
            self.publish({'environment':desired,'city':town})
        self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(native,self.physical())
        outcome=bpy.ops.building_creator.village(action='DELETE',village_id=vid,remove_terrain=True,remove_internal_utility=True,disconnect_cross_utility=True)
        self.assertEqual({'FINISHED'},outcome);actual=load_environment(self.scene)
        self.assertNotIn(vid,actual.data['villages']);self.assertIn(self.villages[1],actual.data['villages'])
        self.assertNotIn(linked['report']['span_id'],actual.data['utility_spans']);self.assertIn(self.target,actual.data['facilities'])
        self.assertEqual(foreign_record,(foreign.as_pointer(),foreign.data.as_pointer(),facts(foreign)))
