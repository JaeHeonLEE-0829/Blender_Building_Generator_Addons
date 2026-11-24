"""Native connected-road edits and exact atomic recovery, installed package only."""
import bpy,runpy,unittest
from pathlib import Path
from threading import Event
from unittest.mock import patch
from test_road_junctions import JunctionIntegrationTests
from test_ground_modes import inventory
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.road_junction_runtime import proposal
from building_creator.validation.reconciliation import reconcile
fixture=runpy.run_path(str(Path(__file__).resolve().parents[1]/'unit/test_road_network.py'))['fixture']

class RoadNetworkIntegrationTests(JunctionIntegrationTests):
    def setup_network(self,split=False):
        e,c,roads,args=fixture(split);self.publish({'environment':e,'city':c});js=[]
        for a in args:
            s=self.scene.bc_environment;s.junction_id=''
            for k,v in a.items():setattr(s,{'height':'junction_height','kind':'junction_kind','region_id':'junction_region_id'}.get(k,'junction_'+k+'_id'),v)
            p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']);self.publish(p);js.append(p['report']['junction_id']);self.health()
        self.scene.bc_environment.junction_id=js[1];bpy.ops.building_creator.road_junction(action='LOAD')
        return roads,js
    def test_network_native_same_different_segments_edit_and_all_junctions(self):
        for split in (False,True):
            if split:self.tearDown();self.setUp()
            roads,js=self.setup_network(split);s=self.scene.bc_environment;s.junction_height=.26;s.junction_width_a=5;s.junction_walk_a=.5
            p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']);self.assertEqual(set(js),set(p['report']['junction_ids']));self.publish(p);self.health()
            self.assertEqual(3,len(load_environment(self.scene).data['road_junctions']))
    def test_network_cancel_faults_all_actual_resources_and_raw_restore(self):
        self.setup_network();s=self.scene.bc_environment;s.junction_height=.26;s.junction_width_a=5;s.junction_walk_a=.5
        p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']);before=self.state();ids=inventory();native={o.as_pointer():facts(o) for o in self.scene.objects}
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.road_junction(action='PREVIEW'));self.assertEqual({'FINISHED'},bpy.ops.building_creator.road_junction(action='CANCEL'));self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        for phase in ('BEFORE','PRECOMMIT'):
            def fault(at):
                if at==phase:raise RuntimeError('Network fault '+phase)
            with self.assertRaises(Exception):self.publish(p,fault=fault)
            self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        apply=EnvironmentAdapter.apply
        for stop_at in (1,2,4):
            stop=Event();writes=[]
            def changed(adapter,change,context):
                result=apply(adapter,change,context);writes.append(change.component_id)
                if len(writes)==stop_at:stop.set()
                return result
            with patch.object(EnvironmentAdapter,'apply',changed),self.assertRaises(Exception):self.publish(p,cancelled=stop.is_set)
            self.assertTrue(stop.is_set());self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(native,{o.as_pointer():facts(o) for o in self.scene.objects})
        persist=EnvironmentAdapter.persist
        def failed(adapter,*args):persist(adapter,*args);raise RuntimeError('Network persistence fault')
        with patch.object(EnvironmentAdapter,'persist',failed),self.assertRaises(Exception):self.publish(p)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.health()
    def test_network_remote_junction_native_lock_and_silent_corruption(self):
        roads,js=self.setup_network();s=self.scene.bc_environment;s.junction_width_a=5;s.junction_walk_a=.5
        remote=next(o for o in self.scene.objects if o.get('bc_environment_component')==next(e.component_id for e in load_environment_plan(self.scene).components if e.component['semantic']=='junction:'+js[2]))
        remote['bc_locked']=True;self.assertTrue(proposal(self.scene)['blocked']);del remote['bc_locked']
        p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']);before=self.state();ids=inventory();apply=EnvironmentAdapter.apply
        def wrong(adapter,change,context):
            result=apply(adapter,change,context)
            if change.after and change.after.component['semantic']=='junction:'+js[2]:
                obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==change.component_id);obj.data.vertices[0].co.z+=.1
            return result
        with patch.object(EnvironmentAdapter,'apply',wrong),self.assertRaises(Exception):self.publish(p)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.health()
