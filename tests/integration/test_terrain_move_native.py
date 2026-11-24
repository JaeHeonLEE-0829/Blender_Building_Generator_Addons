"""Actual ground support and rollback for applied-village movement."""
from test_terrain_application import TerrainApplicationTests
from test_ground_modes import inventory
from building_creator.blender.adapters.environment import load_environment
from building_creator.blender.adapters.city import load_city
from building_creator.blender.terrain_application import proposal,move_applied_proposal
from unittest.mock import patch
from building_creator.operators import environment as preview_ui
import bpy


class TerrainMoveNative(TerrainApplicationTests):
    def test_move_preview_cancel_failure_and_commit_keep_local_identity(self):
        source,_,target,gid,merged,town,designs,vid=self.setup_application()
        desired,town,bindings,_=proposal(self.scene,merged,town,vid,target)
        self.import_commit(desired,town,designs,bindings)
        old=load_environment(self.scene);city=load_city(self.scene);before=self.state();ids=inventory();pointer=target.data.as_pointer()
        moved,new_city,report=move_applied_proposal(self.scene,old,city,vid,[104,0,0],0)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual('MOVE',report['transition'])
        self.assertEqual(old.data['vegetation'],moved.data['vegetation']);self.assertEqual(city.dumps(),new_city.dumps())
        def fail(phase):
            if phase=='PRECOMMIT':raise RuntimeError('move failure')
        with self.assertRaisesRegex(Exception,'move failure'):self.publish({'environment':moved,'city':new_city},fault=fail)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(pointer,target.data.as_pointer())
        with patch.object(preview_ui,'_preview',wraps=preview_ui._preview) as preview:
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='MOVE',village_id=vid,position=(104,0,0),yaw=0))
        _,preview_doc,starters=preview.call_args.args
        self.assertEqual([104,0,0],preview_doc.data['frames'][preview_doc.data['villages'][vid]['frame_id']]['origin'])
        # The foreground drawer applies that frame; already-translated positions
        # here would draw buildings twice as far away as their actual placement.
        supplied={item['placement']['placement_id']:item['placement'] for item in starters}
        self.assertTrue(supplied)
        self.assertEqual({k:v for k,v in city.data['placements'].items() if v['owner_id']==vid},supplied)
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='CANCEL'));self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='MOVE',village_id=vid,position=(104,0,0),yaw=0))
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='APPLY'))
        current=load_environment(self.scene);self.assertEqual([104,0,0],current.data['frames'][current.data['villages'][vid]['frame_id']]['origin'])
        self.assertEqual(city.dumps(),load_city(self.scene).dumps());self.assertEqual(old.data['vegetation'],current.data['vegetation'])

