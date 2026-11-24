"""Actual native parcel objects, manual city/site use and atomic restoration."""
from pathlib import Path
import sys,unittest
from threading import Event
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests/integration')]
from test_ground_modes import GroundModesIntegrationTests,inventory
import bpy
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city
from building_creator.blender.parcel_runtime import proposal
from building_creator.application.commands.parcels import edit,shape
from building_creator.application.commands.regions import edit as region_edit
from building_creator.validation.reconciliation import reconcile
from building_creator.core.values import new_id

class ParcelIntegrationTests(GroundModesIntegrationTests):
    def test_parcel_legacy_bounds_region_without_city_native_preview_cancel_and_confirm(self):
        from building_creator.generators.environment import hillside
        from building_creator.blender.environment_runtime import prepare_environment
        from building_creator.application.services.transaction import BuildingTransaction
        from building_creator.core.contracts.generation import PlanDiffService
        from building_creator.blender import runtime
        from test_ground_modes import drain
        e=hillside(size=32,road=False);plan,planner=prepare_environment(e);adapter=EnvironmentAdapter(self.scene);adapter.ground_document=e;adapter.ground_plan=plan
        changes=PlanDiffService().diff(None,plan);adapter.configure_changes(changes)
        with runtime.MutationGuard():drain(BuildingTransaction(adapter,runtime.diagnostics()).execute_steps(e,None,plan,changes,runtime.diagnostics().operation()))
        self.assertIsNone(load_city(self.scene));s=self.scene.bc_environment;s.region=next(iter(e.data['regions']));s.parcel_width=8;s.parcel_depth=8
        before,ids=self.raw_and_ids()
        bpy.ops.building_creator.parcel_boundary(action='PREVIEW');self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        bpy.ops.building_creator.parcel_boundary(action='CANCEL');self.assertEqual(before,self.state());self.assertIsNone(load_city(self.scene))
        bpy.ops.building_creator.parcel_boundary(action='PREVIEW');self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_boundary(action='APPLY'))
        self.assertEqual('1.5.0',load_environment(self.scene).data['version']);self.assertEqual('1.2.0',load_city(self.scene).data['version']);self.check_health()
    def setup_parcels(self):
        e,c,v,bps=self.village(buildings=True);r=next(iter(e.data['regions']))
        # Existing buildings stay at +/-8,0. Free space is south of their pads.
        s=self.scene.bc_environment;s.region=r;s.parcel_center=(0,-11);s.parcel_width=12;s.parcel_depth=6
        return e,c,r,v,bps
    def add(self,kind='RECTANGLE',center=(0,-11),width=12,depth=6,poly=None):
        s=self.scene.bc_environment;s.parcel_operation='CREATE';s.parcel_shape=kind;s.parcel_center=center;s.parcel_width=width;s.parcel_depth=depth;s.parcel_top_width=8
        if poly:
            import json
            s.parcel_polygon=json.dumps(poly)
        p=proposal(self.scene);self.publish(p);pid=p['report'][0]['parcel_id'];s.parcel_selection_id=pid;return pid
    def raw_and_ids(self):return self.state(),inventory()
    def check_health(self):self.assertEqual([],reconcile(load_environment_plan(self.scene),EnvironmentAdapter(self.scene).bindings(load_environment(self.scene).building_id)))

    def test_parcel_three_shapes_actual_points_edit_remove_preserve_physical_resources(self):
        e,c,r,v,bps=self.setup_parcels();before={o.as_pointer():o.data.as_pointer() if o.data else None for o in self.scene.objects}
        for kind,poly in [('RECTANGLE',None),('TRAPEZOID',None),('POLYGON',[[-6,-14],[6,-14],[6,-9],[0,-9],[0,-8],[-6,-8]])]:
            pid=self.add(kind,poly=poly);obj=next(o for o in self.scene.objects if o.get('bc_parcel_boundary'));self.assertTrue(obj.hide_render)
            self.assertEqual(len(load_environment(self.scene).data['parcels'][pid]['polygon'])*4,len(obj.data.vertices))
            s=self.scene.bc_environment;s.parcel_operation='ADD';s.parcel_index=1;s.parcel_position=(0,-14);self.publish(proposal(self.scene))
            s.parcel_operation='MOVE';s.parcel_index=2;s.parcel_position=(0,-13.5);self.publish(proposal(self.scene))
            s.parcel_operation='DELETE';self.publish(proposal(self.scene));s.parcel_operation='REMOVE';self.publish(proposal(self.scene));self.check_health()
            self.assertFalse(load_environment(self.scene).data['parcels'])
        for o in self.scene.objects:self.assertEqual(before[o.as_pointer()],o.data.as_pointer() if o.data else None)
        e2=load_environment(self.scene)
        for cat in ('grounds','sites','roads','vegetation','strokes'):self.assertEqual(e.data[cat],e2.data[cat])

    def test_parcel_preview_cancel_stale_and_native_confirm(self):
        e,c,r,v,bps=self.setup_parcels();before,ids=self.raw_and_ids()
        for action in ('PREVIEW','CANCEL'):self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_boundary(action=action));self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        bpy.ops.building_creator.parcel_boundary(action='PREVIEW');self.scene.bc_environment.parcel_width=11
        self.assertEqual({'CANCELLED'},bpy.ops.building_creator.parcel_boundary(action='APPLY'));self.assertEqual(before,self.state())
        bpy.ops.building_creator.parcel_boundary(action='PREVIEW');self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_boundary(action='APPLY'));self.check_health()

    def test_parcel_failure_and_cancel_restore_exact_raw_and_every_id(self):
        e,c,r,v,bps=self.setup_parcels();p=proposal(self.scene);before,ids=self.raw_and_ids()
        for stage in ('BEFORE','PRECOMMIT'):
            def fault(at):
                if at==stage:raise RuntimeError('Injected '+stage)
            with self.assertRaises(Exception):self.publish(p,fault=fault)
            self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        apply=EnvironmentAdapter.apply;stop=Event()
        def changed(adapter,change,ctx):
            result=apply(adapter,change,ctx)
            if change.after and change.after.component['semantic'].startswith('parcel:'):stop.set()
            return result
        with patch.object(EnvironmentAdapter,'apply',changed),self.assertRaises(Exception):self.publish(p,cancelled=stop.is_set)
        self.assertTrue(stop.is_set());self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        persist=EnvironmentAdapter.persist
        def persisted(adapter,*args):persist(adapter,*args);raise RuntimeError('Injected after persist')
        with patch.object(EnvironmentAdapter,'persist',persisted),self.assertRaises(Exception):self.publish(p)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.check_health()

    def test_parcel_invalid_overlap_locked_detached_and_native_edit_block(self):
        self.setup_parcels();pid=self.add();before=self.state()
        with self.assertRaisesRegex(ValueError,'중첩'):self.add()
        with self.assertRaisesRegex(ValueError,'보호 대지'):self.add(center=(-8,0))
        with self.assertRaisesRegex(ValueError,'구역'):self.add(center=(-40,0))
        self.assertEqual(before,self.state());s=self.scene.bc_environment;s.parcel_operation='MOVE';s.parcel_selection_id=pid;s.parcel_index=1;s.parcel_position=(-5,-14)
        obj=next(o for o in self.scene.objects if o.get('bc_parcel_boundary'))
        for key in ('bc_locked','bc_detached'):
            obj[key]=True
            with self.assertRaises(Exception):self.publish(proposal(self.scene))
            self.assertEqual(before,self.state());del obj[key]
        obj.data.vertices[0].co.x+=.2;self.scene.view_layers[0].update()
        with self.assertRaises(Exception):self.publish(proposal(self.scene))
        self.assertEqual(before,self.state())

    def test_parcel_actual_dependency_lock_blocks_preview_even_without_ground_diff(self):
        self.setup_parcels();ground=next(o for o in self.scene.objects if o.name.startswith('terrain:'))
        before,ids=self.raw_and_ids()
        for key in ('bc_locked','bc_detached'):
            ground[key]=True
            with self.assertRaisesRegex(ValueError,'실제'):proposal(self.scene)
            self.assertEqual(before,self.state());self.assertEqual(ids,inventory());del ground[key]

    def test_parcel_manual_placement_uses_real_site_reference_and_blocks_occupied_edits(self):
        e,c,r,v,bps=self.setup_parcels()
        # Put a sufficiently large free parcel in the north; normal city PLACE is used.
        pid=self.add(center=(0,10),width=14,depth=12);s=self.scene.bc_environment;s.use_parcel=True
        bid=next(iter(bps));result=bpy.ops.building_creator.city_change(action='PLACE',design_id=bid,position=(0,10,0),yaw=0)
        self.assertEqual({'FINISHED'},result,self.scene.bc_city.message);town=load_city(self.scene);env=load_environment(self.scene)
        placed=next(p for p in town.data['placements'].values() if p not in c.data['placements'].values());site=env.data['sites'][placed['site_id']]
        self.assertEqual(pid,site['parcel_id']);self.assertEqual(v,placed['owner_id']);self.check_health();before=self.state()
        for op in ('MOVE','REMOVE'):
            s.parcel_operation=op
            with self.assertRaisesRegex(ValueError,'사용 중'):proposal(self.scene)
            self.assertEqual(before,self.state())
        self.assertEqual({'CANCELLED'},bpy.ops.building_creator.city_change(action='MOVE',placement_id=placed['placement_id'],position=(14,10,0),yaw=0));self.assertEqual(before,self.state())

    def test_parcel_copy_ground_hole_and_readonly_external_preservation(self):
        e,c,r,v,bps=self.setup_parcels();source=self.source(x=100,hole=True);from building_creator.blender.ground_sources import source_evidence
        original=source_evidence(self.scene,source);p,obj=self.copy(source,offset=(-100,0,0));e=load_environment(self.scene);gid=p['ground_id'];rid=new_id('region');g=e.data['grounds'][gid]
        e=e.edited(lambda d:d['regions'].__setitem__(rid,{'ground_id':gid,'frame_id':g['frame_id'],'owner_id':g['owner_id'],'bounds':[-30,-20,30,20],'kind':'RESIDENTIAL'}));self.publish({'environment':e,'city':load_city(self.scene)})
        self.scene.bc_environment.region=rid
        with self.assertRaisesRegex(ValueError,'빈 공간'):self.add(center=(0,0),width=20,depth=20)
        self.add(center=(-20,0),width=8,depth=8);self.assertEqual(original,source_evidence(self.scene,source));self.check_health()
        from building_creator.blender.ground_sources import target_objects
        targets=target_objects(self.scene,load_environment(self.scene),gid)
        self.assertEqual([obj],targets,'Boundary annotations must never become sampled ground')

    def test_parcel_existing_edit_and_delete_failure_preserve_mesh_pointer_and_overrides(self):
        self.setup_parcels();pid=self.add();s=self.scene.bc_environment;obj=next(o for o in self.scene.objects if o.get('bc_parcel_boundary'))
        obj.show_in_front=False;obj['user_note']={'keep':[8,13]};before,ids=self.raw_and_ids();mesh=obj.data.as_pointer()
        for action in ('MOVE','REMOVE'):
            s.parcel_operation=action;s.parcel_index=1;s.parcel_position=(-5,-14);p=proposal(self.scene)
            persist=EnvironmentAdapter.persist
            def failed(adapter,*args):persist(adapter,*args);raise RuntimeError('Injected existing parcel persist')
            with patch.object(EnvironmentAdapter,'persist',failed),self.assertRaises(Exception):self.publish(p)
            self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(mesh,obj.data.as_pointer());self.assertFalse(obj.show_in_front);self.assertEqual([8,13],list(obj['user_note']['keep']))
        s.parcel_operation='MOVE';self.publish(proposal(self.scene));self.assertFalse(obj.show_in_front);self.assertEqual([8,13],list(obj['user_note']['keep']));self.check_health()

    def test_parcel_linked_ground_manual_placement_keeps_source_and_heights(self):
        from building_creator.blender.ground_runtime import link_proposal
        from building_creator.blender.ground_sources import source_evidence
        e,c,r,v,bps=self.setup_parcels();source=self.source(x=0);original=source_evidence(self.scene,source)
        d,t,bindings=link_proposal(self.scene,e,c,v,source);self.publish({'environment':d,'city':t},external_bindings=bindings)
        pid=self.add(center=(0,10),width=14,depth=12);self.scene.bc_environment.use_parcel=True
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.city_change(action='PLACE',design_id=next(iter(bps)),position=(0,10,0),yaw=0),self.scene.bc_city.message)
        self.assertEqual(original,source_evidence(self.scene,source));e=load_environment(self.scene);self.assertEqual(1,sum(s.get('parcel_id')==pid for s in e.data['sites'].values()));self.check_health()

if __name__=='__main__':
    suite=unittest.TestSuite(ParcelIntegrationTests(n) for n in dir(ParcelIntegrationTests) if n.startswith('test_parcel_'))
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():raise RuntimeError('Parcel integration failed')
