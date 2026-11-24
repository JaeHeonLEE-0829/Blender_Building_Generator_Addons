"""A new road/junction is one native transaction, never an overlapping interim road."""
from copy import deepcopy
from test_road_authoring_native import RoadAuthoringNative
from building_creator.core.roads import identities
from building_creator.blender.road_runtime import proposal
from building_creator.blender.adapters.environment import load_environment,load_environment_plan


class ConnectedRoadAuthoringNative(RoadAuthoringNative):
    def new(self,kind='CROSS'):
        e,c,old,r,g=self.setup_road();s=self.scene.bc_environment
        s.road_action='CREATE';s.road_connection=kind;s.road_connect_target_id=old;s.road_connect_segment_id=identities(e.data['roads'][old],old)[1][0]
        s.road_position=(-12,4 if kind=='T_START' else -24,.06);s.road_end_position=(-12,24,.06);s.road_edit_width=4;s.road_edit_sidewalk=1;s.road_connect_height=.06
        return e,c,old,r,g

    def test_cross_native_one_publication_and_exact_planned_meshes(self):
        e,c,old,r,g=self.new();p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']['reasons'])
        rid=p['report']['road_id'];jid=p['report']['junction_id'];point_ids=deepcopy(p['report']['after']['point_ids'])
        self.assertNotIn(rid,load_environment(self.scene).data['roads']);self.assertNotIn(jid,load_environment(self.scene).data.get('road_junctions',{}))
        self.publish(p);self.health();env=load_environment(self.scene)
        self.assertEqual(point_ids,env.data['roads'][rid]['point_ids']);self.assertEqual(1,len(env.data['road_junctions']));self.assertEqual(2,len(env.data['roads']))
        self.assertEqual(identities(e.data['roads'][old],old),identities(env.data['roads'][old],old))
        self.assertTrue(any(x.component['semantic']=='junction:'+jid for x in load_environment_plan(self.scene).components))
        raw=self.state();repeat=proposal(self.scene);self.assertTrue(repeat['blocked']);self.assertEqual(raw,self.state())

    def test_t_native_explicit_start_reuses_joint_masks_and_new_point_identity(self):
        self.new('T_START');p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']['reasons']);rid=p['report']['road_id'];pid=p['report']['after']['point_ids'][0]
        self.assertEqual([rid],p['report']['new_road_ids']);self.assertEqual(2,len(p['report']['road_ids']));self.publish(p);self.health()
        env=load_environment(self.scene);j=env.data['road_junctions'][p['report']['junction_id']]
        self.assertEqual(pid,j['members'][1]['point_id']);self.assertEqual(j['center'],env.data['roads'][rid]['points'][0])

    def test_cross_faults_and_cancel_restore_raw_plan_all_native_resources(self):
        super().test_new_road_failure_after_real_apply_persist_and_cancellation_restore_raw_and_resources()
