"""New roads reuse the existing road transaction, contact and preservation checks."""
import bpy
from copy import deepcopy
from unittest.mock import patch
from threading import Event
from test_roads import RoadIntegrationTests,inventory
from building_creator.blender.road_runtime import proposal
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city
from building_creator.application.commands.roads import propose


class RoadAuthoringNative(RoadIntegrationTests):
    def new(self):
        e,c,rid,reg,gid=self.setup_road();s=self.scene.bc_environment;s.road_action='CREATE';s.road_position=(-16,14,.06);s.road_end_position=(16,14,.06);s.road_edit_width=4;s.road_edit_sidewalk=1
        return e,c,rid,reg,gid
    def test_native_new_road_contact_exact_scope_and_same_point_editor(self):
        e,c,old,r,g=self.new();raw=self.state();previous=load_environment_plan(self.scene);p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']['reasons']);rid=p['report']['road_id'];ids=deepcopy(p['report']['after']['point_ids'])
        self.publish(p);self.health();self.assertEqual(e.data['roads'][old],load_environment(self.scene).data['roads'][old]);self.assertEqual(c.dumps(),load_city(self.scene).dumps())
        self.assertEqual(ids,load_environment(self.scene).data['roads'][rid]['point_ids']);self.assertTrue(any(x.component['semantic']=='road:'+rid for x in load_environment_plan(self.scene).components))
        # The generated road is edited through the same existing point/width path.
        s=self.scene.bc_environment;s.road_action='DIMENSIONS';s.road_selection_id=rid;s.road_edit_width=5;s.road_edit_sidewalk=.5
        edit=proposal(self.scene);self.assertFalse(edit['blocked'],edit['report']['reasons']);self.publish(edit);self.health();self.assertEqual(ids,load_environment(self.scene).data['roads'][rid]['point_ids'])
    def test_new_road_failure_after_real_apply_persist_and_cancellation_restore_raw_and_resources(self):
        self.new();p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']['reasons']);raw=self.state();ids=inventory()
        for stage in ('BEFORE','PRECOMMIT','APPLY','PERSIST'):
            apply=EnvironmentAdapter.apply;persist=EnvironmentAdapter.persist
            def fault(name):
                if name==stage:raise RuntimeError('Injected new road '+stage)
            def applied(adapter,*args,**kwargs):
                result=apply(adapter,*args,**kwargs)
                if stage=='APPLY':raise RuntimeError('Injected new road APPLY')
                return result
            def persisted(adapter,*args,**kwargs):
                result=persist(adapter,*args,**kwargs)
                if stage=='PERSIST':raise RuntimeError('Injected new road PERSIST')
                return result
            with patch.object(EnvironmentAdapter,'apply',applied),patch.object(EnvironmentAdapter,'persist',persisted),self.assertRaises(Exception):self.publish(p,fault=fault)
            self.assertEqual(raw,self.state());self.assertEqual(ids,inventory());self.health()
        stop=Event();apply=EnvironmentAdapter.apply
        def applied(adapter,*args,**kwargs):result=apply(adapter,*args,**kwargs);stop.set();return result
        with patch.object(EnvironmentAdapter,'apply',applied),self.assertRaises(Exception):self.publish(p,cancelled=stop.is_set)
        self.assertTrue(stop.is_set());self.assertEqual(raw,self.state());self.assertEqual(ids,inventory());self.health()
