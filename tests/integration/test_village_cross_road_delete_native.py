"""Scene-owned road disconnect and village deletion on native geometry."""
from copy import deepcopy
from unittest.mock import patch
import bpy
from test_ground_modes import GroundModesIntegrationTests,inventory
from test_intervillage_roads import specimen
from building_creator.application.commands.road_connections import propose,HISTORY
from building_creator.application.commands.village import remove
from building_creator.application.services.transaction import TransactionFailure
from building_creator.blender.adapters.environment import EnvironmentAdapter,load_environment


class VillageCrossRoadDeleteNative(GroundModesIntegrationTests):
    def test_cross_road_bundle_save_and_two_stage_original_recovery(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from building_creator.blender.ground_sources import target_objects
        from building_creator.blender.persistence.villages import read
        from building_creator.operators.village import _drafts,cancel_all
        from building_creator.operators.roads import _drafts as road_drafts,clear as clear_road
        args=specimen();env,city=args[:2];joined=propose(*args);self.assertFalse(joined['blocked'],joined['report'])
        self.publish({'environment':env,'city':city});self.publish(joined);original=load_environment(self.scene)
        cid=joined['report']['connection_id'];rid=joined['report']['road_id'];vid=original.data['roads'][args[3]]['owner_id']
        gid=next(k for k,g in original.data['grounds'].items() if g.get('owner_id')==vid);target=original.data['grounds'][gid]['target_ground_id'];ground=target_objects(self.scene,original,target)[0]
        with TemporaryDirectory() as tmp,patch('building_creator.blender.thumbnail_jobs.village'):
            path=Path(tmp)/'cross-road.bcvillage.json'
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='SAVE',village_id=vid,filepath=str(path),include_cross_roads=True,include_linked_ground=True))
            bundle,_=read(path);self.assertEqual('1.8.0',bundle['version']);self.assertIn(cid,bundle['payload']['cross_road_backup']['connections'])
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='DELETE',village_id=vid,remove_terrain=True,disconnect_cross_roads=True))
            raw=self.state();ids=inventory();self.scene.bc_environment.ground=ground
            try:
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(path),recover_link=True))
                self.assertEqual([cid],_drafts[self.scene.as_pointer()]['archived_road_ids'])
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='CANCEL'));self.assertEqual(raw,self.state());self.assertEqual(ids,inventory())
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(path),recover_link=True));self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='APPLY'))
                self.assertNotIn(cid,load_environment(self.scene).data['connections'])
                s=self.scene.bc_environment;s.road_action='RESTORE';s.road_retired_connection_id=cid
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.road_edit(action='PREVIEW'));self.assertFalse(road_drafts[self.scene.as_pointer()]['blocked'],road_drafts[self.scene.as_pointer()]['report'])
                before_road=self.state();resources=inventory();persist=EnvironmentAdapter.persist
                def fail(adapter,*values):persist(adapter,*values);raise RuntimeError('cross road restore persist failure')
                with patch.object(EnvironmentAdapter,'persist',fail),self.assertRaisesRegex(TransactionFailure,'cross road restore persist failure'):
                    self.publish(road_drafts[self.scene.as_pointer()])
                self.assertEqual(before_road,self.state());self.assertEqual(resources,inventory())
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.road_edit(action='APPLY'))
                result=load_environment(self.scene);self.assertEqual(original.data['connections'][cid],result.data['connections'][cid]);self.assertEqual(original.data['roads'][rid],result.data['roads'][rid])
            finally:cancel_all();clear_road(self.scene)

    def test_explicit_road_disconnect_delete_and_persist_failure(self):
        args=specimen();env,city=args[:2];joined=propose(*args);self.assertFalse(joined['blocked'],joined['report'])
        self.publish({'environment':env,'city':city});self.publish(joined)
        before_env=load_environment(self.scene);vid=before_env.data['roads'][args[3]]['owner_id']
        other=before_env.data['roads'][args[5]]['owner_id'];other_road=deepcopy(before_env.data['roads'][args[5]])
        desired,town,_=remove(before_env,city,vid,True,disconnect_cross_roads=True)
        before=self.state();resources=inventory();persist=EnvironmentAdapter.persist
        def fail(adapter,*values):persist(adapter,*values);raise RuntimeError('injected road disconnect persist')
        with patch.object(EnvironmentAdapter,'persist',fail),self.assertRaisesRegex(TransactionFailure,'injected road disconnect persist'):
            self.publish({'environment':desired,'city':town})
        self.assertEqual(before,self.state());self.assertEqual(resources,inventory())
        result=bpy.ops.building_creator.village(action='DELETE',village_id=vid,remove_terrain=True,disconnect_cross_roads=True)
        self.assertEqual({'FINISHED'},result);after=load_environment(self.scene)
        self.assertNotIn(vid,after.data['villages']);self.assertIn(other,after.data['villages'])
        self.assertEqual(other_road,after.data['roads'][args[5]])
        self.assertIn(joined['report']['connection_id'],after.data['extensions'][HISTORY]['retired'])
