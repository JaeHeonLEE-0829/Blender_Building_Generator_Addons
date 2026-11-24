"""Installed native parcel transaction and existing City placement, private only."""
import math,unittest
from pathlib import Path
from unittest.mock import patch
import bpy
from building_creator.blender import environment_runtime
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city
from building_creator.blender.village_runtime import inventory,commit_steps
from building_creator.blender.parcel_runtime import proposal
from building_creator.core.water_frontage import KEY
from building_creator.operators import parcels


class WaterFrontageNative(unittest.TestCase):
    def setUp(self):
        self._prev_dev_regions=environment_runtime._development_regions
        path=Path(r'D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\compositing-bundle\ui-countryside-treebelt-291\Countryside.blend')
        bpy.ops.wm.open_mainfile(filepath=str(path));self.sc=next(s for s in bpy.data.scenes if s.get('bc_environment_document'));bpy.context.window.scene=self.sc
        environment_runtime._development_regions=frozenset(('COUNTRYSIDE',));self.env=load_environment(self.sc);self.city=load_city(self.sc)
        self.eid=next(k for k,v in self.env.data['water_edges'].items() if self.env.data['water_nodes'][v['source_id']]['position'][1]<0)
        edge=self.env.data['water_edges'][self.eid];a,b=[self.env.data['water_nodes'][edge[k]]['position'] for k in ('source_id','target_id')]
        s=self.sc.bc_environment;s.region=edge['region_id'];s.water_edge=self.eid;s.parcel_operation='WATER_FRONTAGE';s.parcel_name='수로 전면';s.frontage_first=s.frontage_last=s.frontage_count=1;s.frontage_side='LEFT';s.frontage_offset=(math.dist(a[:2],b[:2])-24)/2;s.frontage_width=24;s.frontage_depth=18;s.frontage_setback=5;s.frontage_gap=s.frontage_boundary=s.frontage_entry=0

    def tearDown(self):parcels.cancel_all();environment_runtime._development_regions=self._prev_dev_regions

    def raw(self):return [self.sc.get(k) for k in ('bc_environment_document','bc_environment_plan','bc_city_document','bc_city_plan')]

    def preview(self):
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_boundary(action='PREVIEW'),self.sc.bc_environment.message)
        return parcels._drafts[self.sc.as_pointer()]['proposal']

    def test_native_preview_stable_confirm_existing_manual_placement_and_preservation(self):
        raw=self.raw();ids=inventory();q=self.preview();self.assertFalse(q['blocked'],q['report']);self.assertEqual(raw,self.raw());self.assertEqual(ids,inventory())
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_boundary(action='CANCEL'));self.assertEqual(raw,self.raw());self.assertEqual(ids,inventory())
        q=self.preview();pid=q['report'][0]['parcel_id'];desired=q['environment'].dumps();self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_boundary(action='APPLY'),self.sc.bc_environment.message)
        self.assertEqual(desired,self.sc['bc_environment_document']);self.assertIn(pid,load_environment(self.sc).data['parcels'])
        s=self.sc.bc_environment;s.parcel_selection_id=pid;s.use_parcel=True
        p=load_environment(self.sc).data['parcels'][pid];center=[sum(v[i] for v in p['polygon'])/len(p['polygon']) for i in (0,1)];did=next(iter(self.city.data['designs']))
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.city_change(action='PLACE',design_id=did,position=(*center,0),yaw=0),self.sc.bc_city.message)
        env=load_environment(self.sc);town=load_city(self.sc);placed=next(v for k,v in town.data['placements'].items() if k not in self.city.data['placements']);site=env.data['sites'][placed['site_id']]
        self.assertEqual(pid,site['parcel_id']);self.assertEqual(p['extensions'][KEY]['entry']['front'],site['access'][0][:2]);self.assertTrue(all(v[1]<-30 and v[2]==0 for v in site['access']))
        for key in ('water_edges','water_nodes','roads','vegetation','strokes'):self.assertEqual(self.env.data[key],env.data[key],key)
        for key,p in self.env.data['parcels'].items():self.assertEqual(p,env.data['parcels'][key])
        for key,v in self.env.data['sites'].items():self.assertEqual(v,env.data['sites'][key])
        from building_creator.blender.cultivation_runtime import contacts as crops
        from building_creator.blender.water_runtime import contacts as water
        from building_creator.validation.reconciliation import reconcile
        plan=load_environment_plan(self.sc);crops(self.sc,env,plan);water(self.sc,env,plan);self.assertFalse(reconcile(plan,EnvironmentAdapter(self.sc).bindings(env.building_id)))
        q=self.preview();self.assertTrue(q['blocked']);self.assertTrue(any('중첩' in r for c in q['report'] for r in c['reasons']))

    def test_post_persist_failure_and_cancel_restore_raw_resources_and_facts(self):
        from building_creator.blender.adapters.environment_city import EnvironmentCityAdapter
        from building_creator.application.services.transaction import Cancelled,TransactionFailure
        raw=self.raw();ids=inventory();signature=EnvironmentAdapter(self.sc).snapshot_signature(self.env.building_id);q=self.preview();self.assertFalse(q['blocked'])
        with self.assertRaises((Cancelled,TransactionFailure)):
            for _ in commit_steps(self.sc,self.env,q['environment'],self.city,q['city'],input_validator=q['validate'],prepared_environment=q['preparation'],cancelled=lambda:self.sc.get('bc_environment_document')!=raw[0]):pass
        self.assertEqual(raw,self.raw());self.assertEqual(ids,inventory());self.assertEqual(signature,EnvironmentAdapter(self.sc).snapshot_signature(self.env.building_id));bpy.ops.building_creator.parcel_boundary(action='CANCEL')
        q=self.preview();persist=EnvironmentCityAdapter.persist
        def failure(adapter,*args,**kw):persist(adapter,*args,**kw);raise RuntimeError('Water-frontage after PERSIST fault')
        with patch.object(EnvironmentCityAdapter,'persist',failure):self.assertEqual({'CANCELLED'},bpy.ops.building_creator.parcel_boundary(action='APPLY'))
        self.assertEqual(raw,self.raw());self.assertEqual(ids,inventory());self.assertEqual(signature,EnvironmentAdapter(self.sc).snapshot_signature(self.env.building_id))

    def test_insufficient_bank_clearance_blocks_actual_building_without_adjusting_water(self):
        s=self.sc.bc_environment;s.frontage_setback=2;q=self.preview();self.assertFalse(q['blocked'],q['report']);pid=q['report'][0]['parcel_id'];self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_boundary(action='APPLY'));s.use_parcel=True;s.parcel_selection_id=pid
        p=load_environment(self.sc).data['parcels'][pid];center=[sum(v[i] for v in p['polygon'])/len(p['polygon']) for i in (0,1)];raw=self.raw();ids=inventory();did=next(iter(self.city.data['designs']))
        self.assertEqual({'CANCELLED'},bpy.ops.building_creator.city_change(action='PLACE',design_id=did,position=(*center,0),yaw=0));self.assertIn('강변 바깥 지면',self.sc.bc_city.message);self.assertEqual(raw,self.raw());self.assertEqual(ids,inventory());self.assertEqual(self.env.data['water_edges'],load_environment(self.sc).data['water_edges'])

    def test_actual_water_lock_direct_edit_invalid_candidates_and_stale_inputs_block(self):
        raw=self.raw();obj=next(o for o in self.sc.objects if o.get('bc_water_surface')==self.eid)
        for key in ('bc_locked','bc_detached'):
            obj[key]=True;q=self.preview();self.assertTrue(q['blocked']);bpy.ops.building_creator.parcel_boundary(action='CANCEL');del obj[key]
        old=obj.data.vertices[0].co.x;obj.data.vertices[0].co.x+=.001;self.sc.view_layers[0].update();q=self.preview();self.assertTrue(q['blocked']);bpy.ops.building_creator.parcel_boundary(action='CANCEL');obj.data.vertices[0].co.x=old;self.sc.view_layers[0].update()
        s=self.sc.bc_environment;s.frontage_width=64;q=self.preview();self.assertTrue(q['blocked']);self.assertTrue(q['report'][0]['reasons']);bpy.ops.building_creator.parcel_boundary(action='CANCEL');s.frontage_width=24
        q=self.preview();self.assertFalse(q['blocked'],q['report']);s.frontage_setback=3;self.assertEqual({'CANCELLED'},bpy.ops.building_creator.parcel_boundary(action='APPLY'));self.assertEqual(raw,self.raw())
