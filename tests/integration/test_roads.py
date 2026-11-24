"""Private-scene road changes, real contact validation and exact atomic recovery."""
from pathlib import Path
import sys,unittest
from copy import deepcopy
from threading import Event
from unittest.mock import patch
R=Path(__file__).resolve().parents[2];sys.path.insert(0,str(R/'tests/integration'))
import bpy
from test_ground_modes import GroundModesIntegrationTests,inventory
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city
from building_creator.blender.road_runtime import proposal
from building_creator.core.values import new_id
from building_creator.core.roads import identities
from building_creator.application.commands.village import group_existing
from building_creator.application.commands.road_frontage import propose as frontage
from building_creator.core.city import CityDocument
from building_creator.generators.environment import hillside
from building_creator.validation.reconciliation import reconcile

class RoadIntegrationTests(GroundModesIntegrationTests):
    def tearDown(self):
        from building_creator.operators.roads import cancel_all
        cancel_all();super().tearDown()
    def setup_road(self):
        e=hillside(size=64,road=False);gid=next(iter(e.data['grounds']));e=e.edited(lambda d:(d['vegetation'].clear(),d['grounds'][gid].update(slope=[0,0],amplitude=0)))
        e,c,v=group_existing(e,CityDocument(),'Road editing',pivot=[0,0,0]);rid=new_id('road');reg=next(iter(e.data['regions']))
        e=e.edited(lambda d:d['roads'].__setitem__(rid,{'ground_id':gid,'owner_id':v,'frame_id':d['grounds'][gid]['frame_id'],'points':[[-24,0,.06],[0,0,.06],[24,0,.06]],'width':4,'sidewalk':1,'future':{'keep':[1,2]}}))
        self.publish({'environment':e,'city':c});s=self.scene.bc_environment;s.road_selection_id=rid;s.road_region_id=reg;s.road_action='DIMENSIONS';s.road_edit_width=5;s.road_edit_sidewalk=.5
        return e,c,rid,reg,gid
    def health(self):self.assertEqual([],reconcile(load_environment_plan(self.scene),EnvironmentAdapter(self.scene).bindings(load_environment(self.scene).building_id)))
    def test_roads_partition_retains_tiny_hole_detection_and_all_actual_contact_points(self):
        from building_creator.blender.ground_sources import value_surface
        from building_creator.core.ground_surface import contact_points
        axis=sorted(set([*range(-32,33,2),-.005,.005]));n=len(axis);verts=[[x,y,x*.01] for y in axis for x in axis];faces=[];hole=[]
        for j in range(n-1):
            for i in range(n-1):
                k=j*n+i;tris=[[k,k+1,k+n+1],[k,k+n+1,k+n]]
                if axis[i]==-.005 and axis[j]==-.005:hole=tris
                else:faces.extend(tris)
        sample=value_surface(verts,faces);poly=[[-24,-1],[24,-1],[24,1],[-24,1]]
        with self.assertRaisesRegex(ValueError,'빈 공간'):sample.covered(poly)
        all_triangles=[[verts[i] for i in t] for t in faces]
        self.assertEqual(contact_points(poly,all_triangles),sample.contact_points(poly))
        closed=value_surface(verts,faces+hole);closed.covered(poly);self.assertAlmostEqual(.1,closed(10,0),places=6)
    def test_roads_native_dimensions_and_actual_contact_preserve_other_resources(self):
        e,c,rd,r,g=self.setup_road();p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']);old=deepcopy(e.data);self.publish(p);d=load_environment(self.scene)
        self.assertEqual((5,.5),(d.data['roads'][rd]['width'],d.data['roads'][rd]['sidewalk']));self.assertEqual({'keep':[1,2]},d.data['roads'][rd]['future'])
        for k in ('grounds','regions','vegetation','sites','strokes'):self.assertEqual(old[k],d.data[k])
        self.health()
    def test_roads_native_grade_add_move_delete_and_ground_changes(self):
        e,c,rd,r,g=self.setup_road();s=self.scene.bc_environment;s.road_action='GRADE';s.road_point_id=identities(e.data['roads'][rd],rd)[0][-1];s.road_position=(24,0,.26)
        p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']);self.assertTrue(p['report']['ground_changes']);self.publish(p);self.health()
        s.road_action='ADD';s.road_insertion='END';s.road_position=(28,0,.26);p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']);pid=p['report']['point_ids_added'][0];self.publish(p)
        s.road_action='MOVE';s.road_point_id=pid;s.road_position=(29,0,.26);p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']);self.publish(p)
        s.road_action='DELETE';p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']);self.publish(p);self.assertNotIn(pid,load_environment(self.scene).data['roads'][rd]['point_ids']);self.health()
    def test_roads_preview_cancel_stale_inputs_ids_and_native_flags(self):
        self.setup_road();old=self.state();ids=inventory()
        bpy.ops.building_creator.road_edit(action='PREVIEW');from building_creator.operators.roads import _drafts
        self.assertFalse(_drafts[self.scene.as_pointer()]['blocked']);self.assertEqual(old,self.state());self.assertEqual(ids,inventory());bpy.ops.building_creator.road_edit(action='CANCEL');self.assertEqual(old,self.state());self.assertEqual(ids,inventory())
        bpy.ops.building_creator.road_edit(action='PREVIEW');self.scene.bc_environment.road_edit_width=4.5;self.assertEqual({'CANCELLED'},bpy.ops.building_creator.road_edit(action='APPLY'));self.assertEqual(old,self.state())
        road=next(o for o in self.scene.objects if o.name.startswith('road:'))
        for flag in ('bc_locked','bc_detached'):
            road[flag]=True;self.assertTrue(proposal(self.scene)['blocked']);del road[flag]
        attr=road.data.attributes.new('user_weight','FLOAT','POINT');self.assertTrue(proposal(self.scene)['blocked']);road.data.attributes.remove(attr)
        road.data.vertices[0].co.x+=.2;self.scene.view_layers[0].update();self.assertTrue(proposal(self.scene)['blocked']);self.assertEqual(old,self.state())
    def test_roads_failure_and_cancel_after_each_write_persist_restore_all_resources(self):
        self.setup_road();p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']);old=self.state();ids=inventory();native={o.as_pointer():facts(o) for o in self.scene.objects}
        for phase in ('BEFORE','PRECOMMIT'):
            def fault(at):
                if at==phase:raise RuntimeError('Injected '+phase)
            with self.assertRaises(Exception):self.publish(p,fault=fault)
            self.assertEqual(old,self.state());self.assertEqual(ids,inventory())
        apply=EnvironmentAdapter.apply
        for stop_at in (1,2):
            stop=Event();writes=[]
            def changed(adapter,change,context):
                result=apply(adapter,change,context);writes.append(change.component_id)
                if len(writes)==stop_at:stop.set()
                return result
            with patch.object(EnvironmentAdapter,'apply',changed),self.assertRaises(Exception):self.publish(p,cancelled=stop.is_set)
            self.assertTrue(stop.is_set());self.assertEqual(old,self.state());self.assertEqual(ids,inventory());self.assertEqual(native,{o.as_pointer():facts(o) for o in self.scene.objects})
        persist=EnvironmentAdapter.persist
        def failed(adapter,*args):persist(adapter,*args);raise RuntimeError('Injected persistence')
        with patch.object(EnvironmentAdapter,'persist',failed),self.assertRaises(Exception):self.publish(p)
        self.assertEqual(old,self.state());self.assertEqual(ids,inventory());self.health()
    def test_roads_silent_wrong_vertex_rejected_exact_restore(self):
        self.setup_road();p=proposal(self.scene);old=self.state();ids=inventory();apply=EnvironmentAdapter.apply
        def wrong(adapter,change,context):
            result=apply(adapter,change,context)
            if change.after and change.after.component['semantic'].startswith('road:'):
                obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==change.component_id);obj.data.vertices[0].co.x+=.25
            return result
        with patch.object(EnvironmentAdapter,'apply',wrong),self.assertRaises(Exception):self.publish(p)
        self.assertEqual(old,self.state());self.assertEqual(ids,inventory());self.health()
    def test_roads_frontage_reference_upgrade_safe_edit_and_unsafe_grade_block(self):
        e,c,rd,r,g=self.setup_road();e,c,rep=frontage(e,c,r,rd,offset=2,width=12,depth=12);self.assertFalse(rep[0]['reasons']);self.publish({'environment':e,'city':c});s=self.scene.bc_environment
        p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']);self.assertEqual(rep[0]['parcel_id'],p['report']['references'][0]['parcel_id']);self.publish(p);old=self.state()
        s.road_action='GRADE';s.road_point_id=identities(load_environment(self.scene).data['roads'][rd],rd)[0][0];s.road_position=(-24,0,1);p=proposal(self.scene);self.assertTrue(p['blocked']);self.assertEqual(old,self.state());self.health()
    def test_roads_link_is_read_only_and_grade_blocks_without_touching_source(self):
        from building_creator.blender.ground_runtime import link_proposal
        from building_creator.blender.ground_sources import source_evidence
        e,c,rd,r,g=self.setup_road();source=self.source(x=0);source.rotation_euler.z=0;source.scale=(1,1,1);self.scene.view_layers[0].update();original=source_evidence(self.scene,source);v=next(iter(e.data['villages']))
        d,t,bindings=link_proposal(self.scene,e,c,v,source);self.publish({'environment':d,'city':t},external_bindings=bindings)
        p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']);self.publish(p);self.assertEqual(original,source_evidence(self.scene,source));s=self.scene.bc_environment;s.road_action='GRADE';s.road_point_id=identities(load_environment(self.scene).data['roads'][rd],rd)[0][-1];s.road_position=(24,0,.5)
        old=self.state();self.assertTrue(proposal(self.scene)['blocked']);self.assertEqual(old,self.state());self.assertEqual(original,source_evidence(self.scene,source));self.health()
    def test_roads_bend_contact_and_occupied_frontage_manual_placement_preserved(self):
        from test_road_frontage import FrontageIntegrationTests
        e,c,rd,r,g=self.setup_road();e,c,rep=frontage(e,c,r,rd,offset=2,width=12,depth=12);self.publish({'environment':e,'city':c})
        bp=FrontageIntegrationTests.design(self);s=self.scene.bc_environment;s.use_parcel=True;s.parcel_selection_id=rep[0]['parcel_id']
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.city_change(action='PLACE',design_id=bp.building_id,position=(-16,10,0),yaw=0),self.scene.bc_city.message)
        before=load_city(self.scene).dumps();sites=deepcopy(load_environment(self.scene).data['sites']);p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']);self.publish(p)
        self.assertEqual(before,load_city(self.scene).dumps());self.assertEqual(sites,load_environment(self.scene).data['sites'])
        # The unreferenced third point may bend; referenced first segment and
        # the placed building's access remain exactly where they were.
        s.road_action='MOVE';s.road_point_id=identities(load_environment(self.scene).data['roads'][rd],rd)[0][-1];s.road_position=(24,8,.06)
        p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']);self.publish(p);self.assertEqual(before,load_city(self.scene).dumps());self.health()
        s.road_action='GRADE';s.road_position=(24,8,.26);p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']);self.publish(p);self.assertEqual(before,load_city(self.scene).dumps());self.health()
    def test_roads_editable_copy_keeps_uv_original_and_blocks_unrepresentable_grade(self):
        from building_creator.blender.ground_sources import source_evidence
        source=self.source(x=0);source.rotation_euler.z=0;source.scale=(1,1,1);self.scene.view_layers[0].update();original=source_evidence(self.scene,source)
        copied,obj=self.copy(source,offset=(0,0,0));e=load_environment(self.scene);c=load_city(self.scene);g=copied['ground_id'];ground=e.data['grounds'][g];reg=new_id('region');rd=new_id('road')
        e=e.edited(lambda d:(d['regions'].__setitem__(reg,{'ground_id':g,'owner_id':ground['owner_id'],'frame_id':ground['frame_id'],'kind':'RESIDENTIAL','bounds':[-32,-32,32,32]}),d['roads'].__setitem__(rd,{'ground_id':g,'owner_id':ground['owner_id'],'frame_id':ground['frame_id'],'points':[[-24,0,.06],[0,0,.06],[24,0,.06]],'width':4,'sidewalk':1})))
        self.publish({'environment':e,'city':c});s=self.scene.bc_environment;s.road_selection_id=rd;s.road_region_id=reg;s.road_action='DIMENSIONS';s.road_edit_width=5;s.road_edit_sidewalk=.5
        p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']);self.publish(p);self.assertEqual(original,source_evidence(self.scene,source));self.assertTrue(obj.data.uv_layers);self.assertIsNotNone(obj.data.attributes.get('future_weight'))
        s.road_action='GRADE';s.road_point_id=identities(load_environment(self.scene).data['roads'][rd],rd)[0][-1];s.road_position=(24,0,2)
        old=self.state();ids=inventory();p=proposal(self.scene);self.assertTrue(p['blocked']);self.assertEqual(old,self.state());self.assertEqual(ids,inventory());self.assertEqual(original,source_evidence(self.scene,source));self.health()

if __name__=='__main__':
    suite=unittest.TestSuite(RoadIntegrationTests(n) for n in unittest.defaultTestLoader.getTestCaseNames(RoadIntegrationTests) if n.startswith('test_roads_'))
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():raise RuntimeError('Road integration failed')
