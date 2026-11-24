"""Lane paint uses existing road geometry and exact native transaction recovery."""
from copy import deepcopy
from threading import Event
from unittest.mock import patch
from test_road_connected_authoring_native import ConnectedRoadAuthoringNative
from test_roads import inventory
from building_creator.blender.road_runtime import proposal
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.core.road_lanes import KEY
from building_creator.core.roads import identities


class RoadLanesNative(ConnectedRoadAuthoringNative):
    def lanes(self,connected=False):
        if connected:
            e,c,old,r,g=self.new();p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']['reasons']);self.publish(p)
        else:e,c,old,r,g=self.setup_road()
        s=self.scene.bc_environment;s.road_action='LANES';s.road_selection_id=old;s.road_edit_width=4;s.road_edit_sidewalk=1;s.road_lane_count=2;s.road_lane_forward=2;s.road_lane_side='RIGHT'
        return old

    def test_native_white_lane_marking_and_stable_road_geometry_refs(self):
        road=self.lanes();before=load_environment(self.scene);p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']['reasons']);self.publish(p);self.health()
        after=load_environment(self.scene);self.assertEqual('1.22.0',after.data['version']);self.assertEqual(2,after.data['roads'][road]['extensions'][KEY]['count'])
        for key in ('points','frame_id','ground_id','owner_id'):self.assertEqual(p['report']['before'].get(key),p['report']['after'].get(key))
        self.assertEqual(identities(p['report']['before'],road),identities(p['report']['after'],road))
        component=next(e for e in load_environment_plan(self.scene).components if e.component['semantic']=='road:'+road)
        self.assertIn('crosswalk_white',component.geometry_value('materials'));self.assertNotIn('marking',component.geometry_value('materials'))
        obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==component.component_id);self.assertTrue(any('crosswalk_white' in (s.material.get('bc_material_key','') if s.material else '') or 'crosswalk_white' in (s.material.name if s.material else '') for s in obj.material_slots))

    def test_connected_lane_edit_preserves_native_junction_and_existing_network(self):
        road=self.lanes(True);before=load_environment(self.scene);joints=deepcopy(before.data['road_junctions']);plan=load_environment_plan(self.scene)
        ids={e.component_id for e in plan.components if e.component['semantic'].startswith('junction:')};meshes={o['bc_environment_component']:o.data.as_pointer() for o in self.scene.objects if o.get('bc_environment_component') in ids}
        p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']['reasons']);self.publish(p);self.health();after=load_environment(self.scene)
        self.assertEqual(joints,after.data['road_junctions']);self.assertEqual(meshes,{o['bc_environment_component']:o.data.as_pointer() for o in self.scene.objects if o.get('bc_environment_component') in ids})
        for rid,value in before.data['roads'].items():
            if rid!=road:self.assertEqual(value,after.data['roads'][rid])

    def test_lane_failures_and_cancel_restore_exact_raw_plan_meshes_materials_and_resources(self):
        self.lanes();p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']['reasons']);raw=self.state();ids=inventory();original=EnvironmentAdapter.apply;persist=EnvironmentAdapter.persist
        for stage in ('BEFORE','PRECOMMIT','APPLY','PERSIST'):
            def fault(at):
                if at==stage:raise RuntimeError('Injected lane '+stage)
            def applied(adapter,*args,**kw):
                result=original(adapter,*args,**kw)
                if stage=='APPLY':raise RuntimeError('Injected lane APPLY')
                return result
            def persisted(adapter,*args,**kw):
                result=persist(adapter,*args,**kw)
                if stage=='PERSIST':raise RuntimeError('Injected lane PERSIST')
                return result
            with patch.object(EnvironmentAdapter,'apply',applied),patch.object(EnvironmentAdapter,'persist',persisted),self.assertRaises(Exception):self.publish(p,fault=fault)
            self.assertEqual(raw,self.state());self.assertEqual(ids,inventory());self.health()
        stop=Event()
        def changed(adapter,*args,**kw):result=original(adapter,*args,**kw);stop.set();return result
        with patch.object(EnvironmentAdapter,'apply',changed),self.assertRaises(Exception):self.publish(p,cancelled=stop.is_set)
        self.assertTrue(stop.is_set());self.assertEqual(raw,self.state());self.assertEqual(ids,inventory());self.health()
