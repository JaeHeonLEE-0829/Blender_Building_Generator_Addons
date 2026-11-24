"""Native frontage candidates, ordinary manual placement and exact atomic recovery."""
from pathlib import Path
import sys,unittest
from copy import deepcopy
from threading import Event
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests/integration')]
import bpy
from test_parcel_topology import TopologyIntegrationTests
from test_ground_modes import inventory
from building_creator.core.values import new_id
from building_creator.core.road_frontage import KEY
from building_creator.blender.parcel_runtime import proposal
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city

class FrontageIntegrationTests(TopologyIntegrationTests):
    def setup_frontage(self,bend=False):
        e,c,v,bps=self.village();g=next(iter(e.data['grounds']));r=next(iter(e.data['regions']));rid=new_id('road')
        e=e.edited(lambda d:d['roads'].__setitem__(rid,{'name':'Existing road','ground_id':g,'owner_id':v,'frame_id':d['grounds'][g]['frame_id'],'points':[[-14,0,0],[0,0,0],[0,14,0]] if bend else [[-14,0,0],[14,0,0]],'width':4,'sidewalk':1,'blend':1}))
        self.publish({'environment':e,'city':c});s=self.scene.bc_environment;s.parcel_operation='FRONTAGE';s.region=r;s.frontage_road=rid;s.frontage_offset=1;s.frontage_count=2;s.frontage_width=12;s.frontage_depth=12;s.frontage_gap=1;s.frontage_setback=1
        return e,c,r,rid,v
    def test_frontage_native_preview_stable_ids_cancel_confirm_and_duplicate_block(self):
        e,c,r,rid,v=self.setup_frontage();before=self.state();ids=inventory();physical=self.physical()
        from building_creator.operators.parcels import _drafts
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_boundary(action='PREVIEW'));p=_drafts[self.scene.as_pointer()]['proposal'];keys=[r['parcel_id'] for r in p['report']]
        self.assertFalse(p['blocked']);self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_boundary(action='CANCEL'));self.assertEqual(before,self.state())
        bpy.ops.building_creator.parcel_boundary(action='PREVIEW');keys=[r['parcel_id'] for r in _drafts[self.scene.as_pointer()]['proposal']['report']]
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_boundary(action='APPLY'));self.assertEqual(set(keys),set(load_environment(self.scene).data['parcels']));self.assertEqual(physical,self.physical());self.health()
        raw=self.state();bpy.ops.building_creator.parcel_boundary(action='PREVIEW');self.assertTrue(_drafts[self.scene.as_pointer()]['proposal']['blocked'])
        self.assertEqual({'CANCELLED'},bpy.ops.building_creator.parcel_boundary(action='APPLY'));self.assertEqual(raw,self.state())

    def test_frontage_each_invalid_bend_candidate_visible_no_partial_publish(self):
        self.setup_frontage(True);s=self.scene.bc_environment;s.frontage_last=2;s.frontage_count=1;s.frontage_width=10;s.frontage_depth=8
        old=self.state();ids=inventory();p=proposal(self.scene);self.assertEqual(2,len(p['report']));self.assertTrue(p['blocked']);self.assertTrue(all(r['reasons'] for r in p['report']))
        bpy.ops.building_creator.parcel_boundary(action='PREVIEW');from building_creator.operators.parcels import _drafts
        self.assertEqual(2,len(_drafts[self.scene.as_pointer()]['proposal']['report']));self.assertEqual({'CANCELLED'},bpy.ops.building_creator.parcel_boundary(action='APPLY'));self.assertEqual(old,self.state());self.assertEqual(ids,inventory())

    def test_frontage_manual_placement_real_site_selected_road_and_no_shrinking(self):
        self.setup_frontage();bp=self.design();p=proposal(self.scene);self.assertFalse(p['blocked']);self.publish(p);pid=p['report'][0]['parcel_id'];s=self.scene.bc_environment;s.use_parcel=True;s.parcel_selection_id=pid
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.city_change(action='PLACE',design_id=bp.building_id,position=(-7,10,0),yaw=0),self.scene.bc_city.message)
        e=load_environment(self.scene);site=next(iter(e.data['sites'].values()));self.assertEqual(pid,site['parcel_id']);self.assertTrue(site['access']);self.assertAlmostEqual(3,site['access'][0][1]);self.health()
        old=self.state();s.parcel_selection_id=p['report'][1]['parcel_id']
        self.assertEqual({'CANCELLED'},bpy.ops.building_creator.city_change(action='PLACE',design_id=bp.building_id,position=(14,10,0),yaw=0));self.assertEqual(old,self.state())

    def test_frontage_failure_stages_after_each_actual_write_and_persist_restore(self):
        self.setup_frontage();p=proposal(self.scene);before=self.state();ids=inventory();physical=self.physical()
        for phase in ('BEFORE','PRECOMMIT'):
            def fault(at):
                if at==phase:raise RuntimeError('Injected '+phase)
            with self.assertRaises(Exception):self.publish(p,fault=fault)
            self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(physical,self.physical())
        for stop_after in (1,2):
            apply=EnvironmentAdapter.apply;stop=Event();writes=[]
            def changed(adapter,change,context):
                result=apply(adapter,change,context)
                if change.after and change.after.component['semantic'].startswith('parcel:'):
                    writes.append(change.component_id)
                    if len(writes)==stop_after:stop.set()
                return result
            with patch.object(EnvironmentAdapter,'apply',changed),self.assertRaises(Exception):self.publish(p,cancelled=stop.is_set)
            self.assertTrue(stop.is_set());self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(physical,self.physical())
        persist=EnvironmentAdapter.persist
        def failed(adapter,*args):persist(adapter,*args);raise RuntimeError('Injected after frontage persistence')
        with patch.object(EnvironmentAdapter,'persist',failed),self.assertRaises(Exception):self.publish(p)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(physical,self.physical());self.health()

    def test_frontage_native_dependencies_locks_direct_edit_and_stale_preview(self):
        self.setup_frontage();before=self.state()
        road=next(o for o in self.scene.objects if o.name.startswith('road:'))
        for flag in ('bc_locked','bc_detached'):
            road[flag]=True;p=proposal(self.scene);self.assertTrue(p['blocked']);self.assertTrue(any('잠금' in s for s in p['report'][0]['reasons']));del road[flag]
        road.data.vertices[0].co.x+=.2;self.scene.view_layers[0].update();self.assertTrue(proposal(self.scene)['blocked']);road.data.vertices[0].co.x-=.2;self.scene.view_layers[0].update()
        bpy.ops.building_creator.parcel_boundary(action='PREVIEW');self.scene.bc_environment.frontage_entry=15
        self.assertEqual({'CANCELLED'},bpy.ops.building_creator.parcel_boundary(action='APPLY'));self.assertEqual(before,self.state())

    def test_frontage_silent_wrong_realized_vertex_rejected_and_rolled_back(self):
        self.setup_frontage();p=proposal(self.scene);before=self.state();ids=inventory();apply=EnvironmentAdapter.apply
        def wrong(adapter,change,context):
            result=apply(adapter,change,context)
            if change.after and change.after.component['semantic'].startswith('parcel:'):
                obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==change.component_id);obj.data.vertices[0].co.x+=.25
            return result
        with patch.object(EnvironmentAdapter,'apply',wrong),self.assertRaisesRegex(Exception,'결과 계획'):self.publish(p)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.health()

    def test_frontage_later_road_edit_keeps_parcels_and_blocks_guessed_new_connection(self):
        self.setup_frontage();bp=self.design();p=proposal(self.scene);self.publish(p);e,c=load_environment(self.scene),load_city(self.scene);old=deepcopy(e.data['parcels']);city_raw=self.scene['bc_city_document']
        rid=next(iter(e.data['roads']));e=e.edited(lambda d:d['roads'][rid].update(width=3));self.publish({'environment':e,'city':c})
        self.assertEqual(old,load_environment(self.scene).data['parcels']);self.assertEqual(city_raw,self.scene['bc_city_document']);before=self.state()
        s=self.scene.bc_environment;s.use_parcel=True;s.parcel_selection_id=p['report'][0]['parcel_id']
        self.assertEqual({'CANCELLED'},bpy.ops.building_creator.city_change(action='PLACE',design_id=bp.building_id,position=(-7,10,0),yaw=0));self.assertIn('이후 변경',self.scene.bc_city.message);self.assertEqual(before,self.state())

    def test_frontage_external_link_copy_preserves_original_and_checks_holes(self):
        from building_creator.blender.ground_runtime import link_proposal
        from building_creator.blender.ground_sources import source_evidence
        e,c,r,rid,v=self.setup_frontage();source=self.source(x=0);original=source_evidence(self.scene,source)
        # External plane is z=0: the existing road's protected support is z-.06.
        e=e.edited(lambda d:d['roads'][rid].update(points=[[-14,0,.06],[14,0,.06]]));self.publish({'environment':e,'city':c})
        d,t,bindings=link_proposal(self.scene,e,c,v,source);self.publish({'environment':d,'city':t},external_bindings=bindings)
        p=proposal(self.scene);self.assertFalse(p['blocked']);self.publish(p);self.assertEqual(original,source_evidence(self.scene,source));self.health()

    def test_frontage_applied_terrain_keeps_target_mesh_and_all_protected_values(self):
        from building_creator.blender.terrain_application import proposal as apply_terrain
        from building_creator.blender.ground_sources import source_evidence
        e,c,r,rid,v=self.setup_frontage();e=e.edited(lambda d:d['roads'][rid].update(points=[[-14,0,.06],[14,0,.06]]));self.publish({'environment':e,'city':c})
        source=self.source(x=-100,z=-2);source.rotation_euler.z=0;source.scale=(1,1,1);self.scene.view_layers[0].update();original=source_evidence(self.scene,source)
        p,target=self.copy(source,offset=(100,0,0));d,t,bindings,_=apply_terrain(self.scene,load_environment(self.scene),load_city(self.scene),v,target);self.import_commit(d,t,{},bindings)
        old=self.physical();protected={k:deepcopy(load_environment(self.scene).data[k]) for k in ('grounds','roads','sites','strokes','vegetation')}
        p=proposal(self.scene);self.assertFalse(p['blocked']);self.publish(p);self.assertEqual(old,self.physical());self.assertEqual(original,source_evidence(self.scene,source))
        self.assertTrue(all(load_environment(self.scene).data[k]==val for k,val in protected.items()));self.health()

if __name__=='__main__':
    suite=unittest.TestSuite(FrontageIntegrationTests(n) for n in dir(FrontageIntegrationTests) if n.startswith('test_frontage_'))
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():raise RuntimeError('Frontage integration failed')
