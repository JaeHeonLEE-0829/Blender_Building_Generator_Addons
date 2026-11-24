from copy import deepcopy
from unittest.mock import patch
from test_facilities_native import FacilitiesNative
from building_creator.blender.facility_runtime import proposal,contacts
from building_creator.blender.adapters.environment import load_environment,load_environment_plan
from building_creator.blender.adapters.city import load_city,root_for
from building_creator.core.values import new_id
from building_creator.core.parcel_layout import envelope
from building_creator.core.frames import point


class FacilityBodyWorkNative(FacilitiesNative):
 def test_complete_shared_design_envelope_once_per_call_and_all_native_instances_still_checked(self):
    self.setup_facility();self.publish(proposal(self.scene));self.scene.bc_environment.facility_position=(18,-8);self.publish(proposal(self.scene))
    e,c=load_environment(self.scene),load_city(self.scene);pid=next(iter(c.data['placements']));extra=new_id('plc');p=deepcopy(c.data['placements'][pid]);p.update(placement_id=extra,position=[-18,-18,0]);p.pop('site_id',None)
    c=c.edited(lambda d:d['placements'].__setitem__(extra,p));self.publish({'environment':e,'city':c});self.health();raw=self.state();plan=load_environment_plan(self.scene)
    native=root_for(self.scene,extra);matrix=native.matrix_world.copy()
    try:
      with patch('building_creator.core.parcel_layout.envelope',wraps=envelope) as captured:
        contacts(self.scene,e,plan,planned=True);self.assertEqual(1,captured.call_count)
        contacts(self.scene,e,plan,planned=True);self.assertEqual(2,captured.call_count)
        facility=next(iter(e.data['facilities'].values()));world=point(e.data['frames'][facility['frame_id']],facility['position'])
        native.matrix_world.translation=(*world[:2],matrix.translation.z);self.scene.view_layers[0].update()
        with self.assertRaisesRegex(ValueError,'실제 건물 형상'):contacts(self.scene,e,plan,planned=True)
        self.assertEqual(3,captured.call_count)
    finally:native.matrix_world=matrix;self.scene.view_layers[0].update()
    self.assertEqual(raw,self.state());self.health()
