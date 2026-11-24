"""Rotated cross-frame wire chains retain explicit terminal identity."""
from test_intervillage_utility_native import InterVillageUtilityNative
from building_creator.blender.utility_runtime import proposal
from building_creator.blender.utility_contacts import contacts
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,facts


class InterVillageSharedTerminalNative(InterVillageUtilityNative):
    stations=(90,6,40)
    common_yaw=.2

    def test_cross_frame_and_local_wire_share_port_and_exact_native_edit_still_blocks(self):
        first=proposal(self.scene);self.assertFalse(first['blocked'],first['report']);self.publish(first)
        first_objects={o['bc_environment_component']:facts(o) for o in self.scene.objects if o.type=='CURVE'}
        third=next(k for k,v in self.env.data['facilities'].items() if v['owner_id']==self.villages[1] and v.get('surface_binding',{}).get('station')==40)
        s=self.scene.bc_environment;s.utility_action='CREATE';s.utility_source_id=self.target;s.utility_target_id=third;s.utility_cross_village=False
        second=proposal(self.scene);self.assertFalse(second['blocked'],second['report']);self.publish(second)
        env=load_environment(self.scene);plan=load_environment_plan(self.scene)
        contacts(self.scene,env,plan)
        curves=[o for o in self.scene.objects if o.type=='CURVE' and o.get('bc_environment_id')==env.building_id]
        self.assertEqual(8,len(curves))
        for cid,before in first_objects.items():
            self.assertEqual(before,facts(next(o for o in curves if o['bc_environment_component']==cid)))
        raw=self.state();obj=curves[-1];point=obj.data.splines[0].points[0];original=tuple(point.co)
        try:
            point.co.x+=.001
            with self.assertRaises(ValueError):contacts(self.scene,env,plan)
            self.assertEqual(raw,self.state())
        finally:point.co=original
