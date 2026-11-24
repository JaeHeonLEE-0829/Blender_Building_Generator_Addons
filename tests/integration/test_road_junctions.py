"""Private-scene junction realization, protection and atomic recovery."""
from pathlib import Path
import sys,unittest
from copy import deepcopy
from threading import Event
from unittest.mock import patch
R=Path(__file__).resolve().parents[2];sys.path.insert(0,str(R/'tests/integration'))
import bpy
from test_ground_modes import GroundModesIntegrationTests,inventory
import runpy
fixture=runpy.run_path(str(R/'tests/unit/test_road_junctions.py'))['fixture']
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city
from building_creator.blender.road_junction_runtime import proposal
from building_creator.validation.reconciliation import reconcile

class JunctionIntegrationTests(GroundModesIntegrationTests):
    def tearDown(self):
        from building_creator.operators.road_junctions import cancel_all
        cancel_all();super().tearDown()
    def setup_junction(self,kind='T'):
        e,c,a=fixture(kind);self.publish({'environment':e,'city':c});s=self.scene.bc_environment
        for k,v in a.items():setattr(s,{'height':'junction_height','kind':'junction_kind','region_id':'junction_region_id'}.get(k,'junction_'+k+'_id'),v)
        return e,c,a
    def health(self):self.assertEqual([],reconcile(load_environment_plan(self.scene),EnvironmentAdapter(self.scene).bindings(load_environment(self.scene).building_id)))
    def test_junction_t_cross_grade_width_actual_contacts_and_ids(self):
        for kind in ('T','CROSS'):
            if kind=='CROSS':self.tearDown();self.setUp()
            e,c,a=self.setup_junction(kind);p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']);jid=p['report']['junction_id'];self.publish(p);self.health()
            self.assertEqual(jid,next(iter(load_environment(self.scene).data['road_junctions'])));s=self.scene.bc_environment;s.junction_id=jid;s.junction_height=.25;s.junction_width_b=5;s.junction_walk_b=.5
            q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']);self.publish(q);self.health()
            for key in ('regions','parcels','sites','vegetation','strokes'):self.assertEqual(e.data[key],load_environment(self.scene).data[key])
    def test_junction_cancel_stale_inputs_native_locks_edits_and_unknown_attributes(self):
        self.setup_junction();before=self.state();ids=inventory()
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.road_junction(action='PREVIEW'));self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.road_junction(action='CANCEL'));self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        bpy.ops.building_creator.road_junction(action='PREVIEW');self.scene.bc_environment.junction_height=.5;self.assertEqual({'CANCELLED'},bpy.ops.building_creator.road_junction(action='APPLY'));self.assertEqual(before,self.state())
        obj=next(o for o in self.scene.objects if o.name.startswith('road:'))
        for flag in ('bc_locked','bc_detached'):
            obj[flag]=True;self.assertTrue(proposal(self.scene)['blocked']);del obj[flag]
        attr=obj.data.attributes.new('user_junction_weight','FLOAT','POINT');self.assertTrue(proposal(self.scene)['blocked']);obj.data.attributes.remove(attr)
        obj.data.vertices[0].co.x+=.2;self.scene.view_layers[0].update();self.assertTrue(proposal(self.scene)['blocked'])
    def test_junction_failure_before_each_write_and_after_persist_resources_exact(self):
        self.setup_junction();p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']);before=self.state();ids=inventory();native={o.as_pointer():facts(o) for o in self.scene.objects}
        for phase in ('BEFORE','PRECOMMIT'):
            def fault(at):
                if at==phase:raise RuntimeError('Injected junction '+phase)
            with self.assertRaises(Exception):self.publish(p,fault=fault)
            self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        apply=EnvironmentAdapter.apply
        for stop_at in (1,2,3):
            stop=Event();writes=[]
            def changed(adapter,change,context):
                result=apply(adapter,change,context);writes.append(change.component_id)
                if len(writes)==stop_at:stop.set()
                return result
            with patch.object(EnvironmentAdapter,'apply',changed),self.assertRaises(Exception):self.publish(p,cancelled=stop.is_set)
            self.assertTrue(stop.is_set());self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(native,{o.as_pointer():facts(o) for o in self.scene.objects})
        persist=EnvironmentAdapter.persist
        def failed(adapter,*args):persist(adapter,*args);raise RuntimeError('Injected junction persistence')
        with patch.object(EnvironmentAdapter,'persist',failed),self.assertRaises(Exception):self.publish(p)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.health()
    def test_junction_silent_mesh_error_rolls_back(self):
        self.setup_junction('CROSS');p=proposal(self.scene);before=self.state();ids=inventory();apply=EnvironmentAdapter.apply
        def wrong(adapter,change,context):
            result=apply(adapter,change,context)
            if change.after and change.after.component['semantic'].startswith('junction:'):
                obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==change.component_id);obj.data.vertices[0].co.z+=.1
            return result
        with patch.object(EnvironmentAdapter,'apply',wrong),self.assertRaises(Exception):self.publish(p)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.health()
    def test_junction_occupied_frontage_manual_building_and_vegetation_regression(self):
        from building_creator.application.commands.road_frontage import propose as front
        from test_road_frontage import FrontageIntegrationTests
        e,c,a=self.setup_junction();e,c,rep=front(e,c,a['region_id'],a['road_a'],offset=1,width=12,depth=12,side='RIGHT');self.assertFalse(rep[0]['reasons']);self.publish({'environment':e,'city':c})
        bp=FrontageIntegrationTests.design(self);s=self.scene.bc_environment;s.use_parcel=True;s.parcel_selection_id=rep[0]['parcel_id']
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.city_change(action='PLACE',design_id=bp.building_id,position=(-17,-10,0),yaw=0),self.scene.bc_city.message)
        city=load_city(self.scene).dumps();sites=deepcopy(load_environment(self.scene).data['sites']);p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']);self.publish(p);self.health();self.assertEqual(city,load_city(self.scene).dumps());self.assertEqual(sites,load_environment(self.scene).data['sites'])
        from building_creator.blender.vegetation_runtime import proposal as brush
        s.veg_ground_id=next(iter(load_environment(self.scene).data['grounds']));s.veg_kind='SHRUB';s.veg_radius=3;s.veg_spacing=1;s.veg_density=1;s.veg_scale=.5
        original_junctions=deepcopy(load_environment(self.scene).data['road_junctions']);b=brush(self.scene,[[-20,20,0]],'ADD');self.assertTrue(b['report']['added']);self.publish(b);self.health()
        self.assertEqual('1.9.0',load_environment(self.scene).data['version']);self.assertEqual(original_junctions,load_environment(self.scene).data['road_junctions'])

if __name__=='__main__':
    suite=unittest.TestSuite(JunctionIntegrationTests(n) for n in unittest.defaultTestLoader.getTestCaseNames(JunctionIntegrationTests) if n.startswith('test_junction_'))
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():raise RuntimeError('Junction integration failed')
