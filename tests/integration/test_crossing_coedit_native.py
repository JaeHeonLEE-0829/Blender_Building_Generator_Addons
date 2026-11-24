from pathlib import Path
from threading import Event
from unittest.mock import patch
import runpy
import bpy
from test_ground_modes import GroundModesIntegrationTests,inventory
from test_streetlight_native import snapshots
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city
from building_creator.blender.road_junction_runtime import proposal
from building_creator.blender.road_crossing_runtime import contacts
from building_creator.validation.reconciliation import reconcile


class CrossingCoeditNative(GroundModesIntegrationTests):
    def setup_network(self):
        fixture=runpy.run_path(str(Path(__file__).resolve().parents[1]/'unit/test_crossing_coedit.py'))['connected_crossings']
        e,c,roads,js,cs=fixture();self.publish({'environment':e,'city':c});s=self.scene.bc_environment
        s.junction_id=js[0];s.junction_height=.06;s.junction_width_a=5;s.junction_walk_a=3.5;s.junction_width_b=4;s.junction_walk_b=4;s.junction_coedit_crossings=True
        return e,c,roads,js,cs

    def health(self):
        e=load_environment(self.scene);p=load_environment_plan(self.scene);self.assertEqual([],reconcile(p,EnvironmentAdapter(self.scene).bindings(e.building_id)));contacts(self.scene,e,p)

    def tearDown(self):
        from building_creator.operators.road_junctions import cancel_all
        cancel_all();super().tearDown()

    def test_coedit_actual_width_height_three_children_and_scope(self):
        e,c,roads,js,cs=self.setup_network();old={o.as_pointer():facts(o) for o in EnvironmentAdapter(self.scene).objects(e.building_id)}
        q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);self.assertEqual(set(cs),{x['crossing_id'] for x in q['report']['crossing_changes']});q['validate']();self.publish(q);self.health()
        after=load_environment(self.scene)
        for category in ('grounds','regions','parcels','sites','vegetation','fences','facilities'):self.assertEqual(e.data.get(category),after.data.get(category))
        self.assertEqual(c.dumps(),load_city(self.scene).dumps())
        for obj in EnvironmentAdapter(self.scene).objects(e.building_id):
            if obj.get('bc_environment_component') not in q['report']['changed_components']:self.assertEqual(old[obj.as_pointer()],facts(obj))
        s=self.scene.bc_environment;s.junction_id=js[1]
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.road_junction(action='LOAD'));s.junction_height=.273
        q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);self.publish(q);self.health();self.assertAlmostEqual(.273,load_environment(self.scene).data['road_junctions'][js[1]]['center'][2],places=6)

    def test_coedit_locks_exact_transform_late_props_and_input_consent(self):
        e,c,roads,js,cs=self.setup_network();s=self.scene.bc_environment;s.junction_coedit_crossings=False;old=self.state();q=proposal(self.scene);self.assertTrue(q['blocked']);self.assertEqual(old,self.state());s.junction_coedit_crossings=True
        p=load_environment_plan(self.scene);entry=next(x for x in p.components if x.component['semantic']=='crossing:'+js[2]+':'+cs[2]);obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==entry.component_id)
        for flag in ('bc_locked','bc_detached'):
            obj[flag]=True;q=proposal(self.scene);self.assertTrue(q['blocked']);self.assertIn('잠금',str(q['report']['reasons']));del obj[flag]
        obj.location.x+=1e-7;self.scene.view_layers[0].update();q=proposal(self.scene);self.assertTrue(q['blocked']);self.assertIn('변환',str(q['report']['reasons']));obj.location.x=0;self.scene.view_layers[0].update()
        q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);obj['artist_note']={'preserve':[7,8]}
        with self.assertRaisesRegex(ValueError,'사용자'):q['validate']()
        q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);s.junction_coedit_crossings=False
        with self.assertRaisesRegex(ValueError,'입력'):q['validate']()
        s.junction_coedit_crossings=True;q=proposal(self.scene);self.publish(q);self.assertEqual([7,8],list(obj['artist_note']['preserve']));self.health()

    def test_coedit_cancel_faults_silent_paint_failure_exact_restore(self):
        e,c,roads,js,cs=self.setup_network();before=self.state();native=snapshots(self.scene);ids=inventory()
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.road_junction(action='PREVIEW'));self.assertEqual({'FINISHED'},bpy.ops.building_creator.road_junction(action='CANCEL'));self.assertEqual(before,self.state());self.assertEqual(ids,inventory());q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons'])
        def unchanged():
            self.assertEqual(before,self.state());self.assertEqual(native,snapshots(self.scene));self.assertEqual(ids,inventory());self.health()
        for phase in ('BEFORE','PRECOMMIT'):
            def fault(at):
                if at==phase:raise RuntimeError('Coedit phase '+phase)
            with self.assertRaises(Exception):self.publish(q,fault=fault)
            unchanged()
        original=EnvironmentAdapter.apply
        for prefix in ('junction:','crossing:'):
            stop=Event()
            def wrote(adapter,change,context):
                result=original(adapter,change,context)
                if change.after and change.after.component['semantic'].startswith(prefix):stop.set()
                return result
            with patch.object(EnvironmentAdapter,'apply',wrote),self.assertRaises(Exception):self.publish(q,cancelled=stop.is_set)
            self.assertTrue(stop.is_set());unchanged()
        def corrupt(adapter,change,context):
            result=original(adapter,change,context)
            if change.after and change.after.component['semantic'].startswith('crossing:'):next(o for o in adapter.scene.objects if o.get('bc_environment_component')==change.component_id).data.vertices[0].co.z+=.01
            return result
        with patch.object(EnvironmentAdapter,'apply',corrupt),self.assertRaises(Exception):self.publish(q)
        unchanged()

        original_persist=EnvironmentAdapter.persist
        def persist(adapter,*args):original_persist(adapter,*args);raise RuntimeError('Coedit persistence')
        with patch.object(EnvironmentAdapter,'persist',persist),self.assertRaises(Exception):self.publish(q)
        unchanged()

    def test_coedit_new_corridor_late_unmanaged_obstacle_blocks_before_write(self):
        e,c,roads,js,cs=self.setup_network();q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);old=self.state()
        mesh=bpy.data.meshes.new('Late user obstacle');mesh.from_pydata([[4.4,3.95,0],[4.6,3.95,0],[4.6,4.15,0],[4.4,4.15,0],[4.4,3.95,1],[4.6,3.95,1],[4.6,4.15,1],[4.4,4.15,1]],[],[[0,1,2,3],[4,5,6,7]]);obj=bpy.data.objects.new('Late obstacle only in widened route',mesh);self.scene.collection.objects.link(obj);self.scene.view_layers[0].update();native=snapshots(self.scene);ids=inventory()
        with self.assertRaisesRegex(ValueError,'사용자 자원'):q['validate']()
        self.assertEqual(old,self.state());self.assertEqual(native,snapshots(self.scene));self.assertEqual(ids,inventory())
