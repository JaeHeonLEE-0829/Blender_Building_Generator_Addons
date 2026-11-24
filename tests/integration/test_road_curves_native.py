"""Actual curved road/ground contact and unchanged junction ownership/resources."""
from copy import deepcopy
import bpy
from test_road_lanes_native import RoadLanesNative
from building_creator.blender.road_runtime import proposal
from building_creator.blender.adapters.environment import load_environment,load_environment_plan
from building_creator.core.roads import identities
from building_creator.core.road_curves import KEY


class RoadCurvesNative(RoadLanesNative):
    def lanes(self,connected=False):
        e,c,road,region,gid=self.setup_road();s=self.scene.bc_environment
        # The inherited fixture has THREE authored points. Explicitly use the
        # existing DELETE transaction to prepare the intended one-span road.
        s.road_action='DELETE';s.road_point_id=identities(e.data['roads'][road],road)[0][1]
        prepared=proposal(self.scene);self.assertFalse(prepared['blocked'],prepared['report']['reasons']);self.publish(prepared)
        e=load_environment(self.scene)
        s.road_action='CURVE';s.road_selection_id=road
        s.road_segment_id=identities(e.data['roads'][road],road)[1][0]
        s.road_handle_start=(-8,8,.06);s.road_handle_end=(8,8,.06)
        return road

    def test_curve_actual_asphalt_curb_paint_ground_and_stable_identity(self):
        road=self.lanes();before=load_environment(self.scene);p=proposal(self.scene)
        self.assertFalse(p['blocked'],p['report']['reasons']);self.assertTrue(p['report']['ground_changes'])
        self.publish(p);self.health();after=load_environment(self.scene)
        self.assertEqual('1.23.0',after.data['version']);self.assertEqual(identities(before.data['roads'][road],road),identities(after.data['roads'][road],road))
        self.assertTrue(after.data['roads'][road]['extensions'][KEY]['segments'])
        entry=next(e for e in load_environment_plan(self.scene).components if e.component['semantic']=='road:'+road)
        self.assertGreater(max(v[1] for v in entry.geometry_value('vertices')),7)
        self.assertIn('marking',entry.geometry_value('materials'));self.assertIn('curb',entry.geometry_value('materials'))

    def test_curve_failure_cancel_raw_native_resources_restore(self):
        self.test_lane_failures_and_cancel_restore_exact_raw_plan_meshes_materials_and_resources()

    def test_curve_stale_preview_native_lock_attribute_and_direct_edit_are_blocked(self):
        road=self.lanes();old=self.state()
        bpy.ops.building_creator.road_edit(action='PREVIEW')
        self.scene.bc_environment.road_handle_start[1]+=.25
        self.assertEqual({'CANCELLED'},bpy.ops.building_creator.road_edit(action='APPLY'));self.assertEqual(old,self.state())
        obj=next(o for o in self.scene.objects if o.name.startswith('road:'))
        for flag in ('bc_locked','bc_detached'):
            obj[flag]=True;self.assertTrue(proposal(self.scene)['blocked']);del obj[flag]
        attr=obj.data.attributes.new('user_weight','FLOAT','POINT');self.assertTrue(proposal(self.scene)['blocked']);obj.data.attributes.remove(attr)
        obj.data.vertices[0].co.x+=.000001;self.scene.view_layers[0].update()
        self.assertTrue(proposal(self.scene)['blocked']);self.assertEqual(old,self.state())

    def test_curve_other_segment_keeps_real_existing_junction_mesh_and_refs(self):
        e,c,road,region,gid=self.setup_road();s=self.scene.bc_environment
        s.road_action='CREATE';s.road_connection='CROSS';s.road_connect_target_id=road;s.road_connect_segment_id=identities(e.data['roads'][road],road)[1][0]
        s.road_position=(-12,-24,.06);s.road_end_position=(-12,24,.06);s.road_edit_width=4;s.road_edit_sidewalk=1;s.road_connect_height=.06
        p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']['reasons']);self.publish(p)
        e=load_environment(self.scene);joints=deepcopy(e.data['road_junctions']);ids={x.component_id for x in load_environment_plan(self.scene).components if x.component['semantic'].startswith('junction:')}
        pointers={o['bc_environment_component']:o.data.as_pointer() for o in self.scene.objects if o.get('bc_environment_component') in ids}
        s.road_action='CURVE';s.road_selection_id=road;s.road_segment_id=e.data['roads'][road]['segment_ids'][1];s.road_handle_start=(8,0,.06);s.road_handle_end=(16,3,.06)
        p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']['reasons']);self.publish(p);self.health()
        self.assertEqual(joints,load_environment(self.scene).data['road_junctions'])
        self.assertEqual(pointers,{o['bc_environment_component']:o.data.as_pointer() for o in self.scene.objects if o.get('bc_environment_component') in ids})
