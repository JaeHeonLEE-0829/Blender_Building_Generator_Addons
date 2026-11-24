"""Opaque plan transport fields survive real publication and exact rollback."""
import json
from test_road_lanes_native import RoadLanesNative
from building_creator.blender.road_runtime import proposal


class EnvironmentPlanEnvelopeNative(RoadLanesNative):
    def opaque(self,storage=2):
        value=json.loads(self.scene['bc_environment_plan'])
        if storage==1:
            value['plan_storage']=1
            # Legacy storage1 also carries JSON strings. It permits their
            # original whitespace rather than the canonical transport in2.
            value['components']=[[cid,json.dumps(json.loads(payload),ensure_ascii=False,indent=1)] for cid,payload in value['components']]
        extras={'future_header':{'version':'9.7','owner_token':'keep_as_opaque','values':[None,True,1.25,'미지 데이터']},'future_list':[3,{'id':'cmp_not_a_reference'}]}
        value.update(extras)
        self.scene['bc_environment_plan']=json.dumps(value,ensure_ascii=False,indent=2)
        return extras

    def lanes(self,connected=False):
        road=super().lanes(connected);self.opaque();return road

    def test_supported_storage_1_and_2_preserve_unknown_root_fields_on_real_commit(self):
        for n,storage in enumerate((2,1)):
            if n:self.tearDown();self.setUp()
            self.lanes();extra=self.opaque(storage)
            print('Opaque plan transport publication:',storage,flush=True)
            p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']['reasons']);self.publish(p);self.health()
            actual=json.loads(self.scene['bc_environment_plan'])
            for key,value in extra.items():self.assertIn(key,set(actual));self.assertEqual(value,actual[key])
            self.assertEqual(2,actual['plan_storage'])

    def test_unknown_root_fields_and_exact_raw_whitespace_restore_on_failures_and_cancel(self):
        self.test_lane_failures_and_cancel_restore_exact_raw_plan_meshes_materials_and_resources()
