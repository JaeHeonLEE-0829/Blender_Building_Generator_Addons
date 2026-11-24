"""Native parcel topology, occupied site bindings and full rollback inventories."""
from pathlib import Path
import sys,unittest
from copy import deepcopy
from threading import Event
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests/integration')]
import bpy
from test_ground_modes import GroundModesIntegrationTests,inventory
from building_creator.blender.parcel_runtime import proposal
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city,root_for
from building_creator.application.commands.parcels import edit
from building_creator.core.parcel_topology import coverage
from building_creator.profiles.authoring import create_blueprint
from building_creator.validation.reconciliation import reconcile

class TopologyIntegrationTests(GroundModesIntegrationTests):
    def setup_topology(self,poly=None):
        e,c,v,bps=self.village();r=next(iter(e.data['regions']))
        e,c,report=edit(e,c,r,None,'CREATE',points=poly or [[-15,-15],[15,-15],[15,15],[-15,15]])
        self.publish({'environment':e,'city':c});p=report[0]['parcel_id'];self.scene.bc_environment.parcel_selection_id=p
        return e,c,r,p,v
    def propose(self,op,p=None,q=None):
        s=self.scene.bc_environment;s.parcel_operation=op
        if p:s.parcel_selection_id=p
        if q:s.parcel_merge_selection_id=q
        return proposal(self.scene)
    def split(self,p=None):
        prop=self.propose('SPLIT',p);self.publish(prop);e=load_environment(self.scene)
        return next(k for k in e.data['parcels'] if k!=self.scene.bc_environment.parcel_selection_id)
    def physical(self):return {o.as_pointer():(o.data.as_pointer() if o.data else None,deepcopy(facts(o)) if o.type=='MESH' else [list(r) for r in o.matrix_world]) for o in self.scene.objects if not o.get('bc_parcel_boundary')}
    def health(self):self.assertEqual([],reconcile(load_environment_plan(self.scene),EnvironmentAdapter(self.scene).bindings(load_environment(self.scene).building_id)))
    def design(self):
        e,c=load_environment(self.scene),load_city(self.scene);v=next(iter(e.data['villages']))
        bp=create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0,'site.width':6,'site.depth':5})
        c=c.edited(lambda d:d['designs'].__setitem__(bp.building_id,{'design_id':bp.building_id,'name':'House','owner_id':v}));self.import_commit(e,c,{bp.building_id:bp});return bp
    def place(self,bp,x):
        self.scene.bc_environment.use_parcel=True
        old=set(load_city(self.scene).data['placements'])
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.city_change(action='PLACE',design_id=bp.building_id,position=(x,0,0),yaw=0),self.scene.bc_city.message)
        return next(k for k in load_city(self.scene).data['placements'] if k not in old)

    def test_topology_actual_shapes_coverage_and_every_physical_object_unchanged(self):
        for poly in ([[-15,-15],[15,-15],[15,15],[-15,15]],[[-15,-15],[15,-15],[10,15],[-10,15]],
                     [[-15,-15],[15,-15],[15,0],[0,0],[0,15],[-15,15]]):
            if self.scene.get('bc_environment_document'):
                self.tearDown();self.setUp()
            e,c,r,p,v=self.setup_topology(poly);before=self.physical();q=self.split(p)
            d=load_environment(self.scene);coverage([poly],[x['polygon'] for x in d.data['parcels'].values()]);self.assertEqual(before,self.physical())
            self.publish(self.propose('MERGE',p,q));coverage([poly],[load_environment(self.scene).data['parcels'][p]['polygon']]);self.assertEqual(before,self.physical());self.health()

    def test_topology_occupied_split_merge_preserves_sites_city_and_result_manual_use(self):
        e,c,r,p,v=self.setup_topology();bp=self.design();right=self.place(bp,8);before=self.physical();city_raw=self.scene['bc_city_document'];sites=deepcopy(load_environment(self.scene).data['sites'])
        q=self.split(p);site_id=load_city(self.scene).data['placements'][right]['site_id'];self.assertEqual(q,load_environment(self.scene).data['sites'][site_id]['parcel_id']);self.assertEqual(before,self.physical());self.assertEqual(city_raw,self.scene['bc_city_document'])
        self.scene.bc_environment.parcel_selection_id=p;left=self.place(bp,-8);before=self.physical();sites=deepcopy(load_environment(self.scene).data['sites']);city_raw=self.scene['bc_city_document']
        self.publish(self.propose('MERGE',p,q));d=load_environment(self.scene);self.assertEqual(before,self.physical());self.assertEqual(city_raw,self.scene['bc_city_document'])
        for sid,s in sites.items():self.assertEqual({**s,'parcel_id':p},d.data['sites'][sid])
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.city_change(action='MOVE',placement_id=left,position=(-7,0,0),yaw=0),self.scene.bc_city.message);self.health()

    def test_topology_crossing_occupied_site_block_keeps_raw_and_resources(self):
        self.setup_topology();bp=self.design();self.place(bp,0);s=self.scene.bc_environment;before=self.state();ids=inventory()
        with self.assertRaisesRegex(ValueError,'보호 대지'):self.propose('SPLIT')
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory())

    def test_topology_actual_locks_edits_and_retired_native_data_are_not_lost(self):
        e,c,r,p,v=self.setup_topology();q=self.split(p);old=self.state();ids=inventory();obj=next(o for o in self.scene.objects if o.name=='parcel:'+q)
        for key in ('bc_locked','bc_detached'):
            obj[key]=True
            with self.assertRaisesRegex(ValueError,'잠금'):self.propose('MERGE',p,q)
            del obj[key]
        obj['user_note']={'future':[1,2]}
        with self.assertRaisesRegex(ValueError,'사용자 속성'):self.propose('MERGE',p,q)
        del obj['user_note'];obj['bc_unknown_future']={'keep':[1,2]}
        with self.assertRaisesRegex(ValueError,'bc_unknown_future'):self.propose('MERGE',p,q)
        del obj['bc_unknown_future'];obj.show_in_front=False
        with self.assertRaisesRegex(ValueError,'표시'):self.propose('MERGE',p,q)
        obj.show_in_front=True;obj.data['user_mesh_note']='keep'
        with self.assertRaisesRegex(ValueError,'메시 속성'):self.propose('MERGE',p,q)
        del obj.data['user_mesh_note'];obj.data.vertices[0].co.x+=.1;self.scene.view_layers[0].update()
        with self.assertRaisesRegex(ValueError,'직접 수정'):self.propose('MERGE',p,q)
        self.assertEqual(old,self.state());self.assertEqual(ids,inventory())

    def test_topology_actual_occupied_root_lock_and_direct_move_block_preview(self):
        self.setup_topology();bp=self.design();pid=self.place(bp,8);obj=root_for(self.scene,pid);old=self.state()
        obj['bc_locked']=True
        with self.assertRaisesRegex(ValueError,'잠금'):self.propose('SPLIT')
        del obj['bc_locked'];obj.location.y+=.2;self.scene.view_layers[0].update()
        with self.assertRaisesRegex(ValueError,'직접 수정'):self.propose('SPLIT')
        self.assertEqual(old,self.state())

    def test_topology_split_and_merge_failure_cancel_restore_raw_meshes_all_ids(self):
        e,c,r,p,v=self.setup_topology()
        for op in ('SPLIT','MERGE'):
            if op=='MERGE':q=self.split(p)
            prop=self.propose(op,p,q if op=='MERGE' else None);before=self.state();ids=inventory();pointers={o.as_pointer():o.data.as_pointer() if o.data else None for o in self.scene.objects}
            for stage in ('BEFORE','PRECOMMIT'):
                def fault(at):
                    if at==stage:raise RuntimeError('Injected '+op+' '+stage)
                with self.assertRaises(Exception):self.publish(prop,fault=fault)
                self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
            original=EnvironmentAdapter.apply;stop=Event()
            def actual(adapter,change,ctx):
                result=original(adapter,change,ctx)
                if (change.after or change.before).component['semantic'].startswith('parcel:'):stop.set()
                return result
            with patch.object(EnvironmentAdapter,'apply',actual),self.assertRaises(Exception):self.publish(prop,cancelled=stop.is_set)
            self.assertTrue(stop.is_set());self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
            persist=EnvironmentAdapter.persist
            def failed(adapter,*args):persist(adapter,*args);raise RuntimeError('Injected topology persisted')
            with patch.object(EnvironmentAdapter,'persist',failed),self.assertRaises(Exception):self.publish(prop)
            self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(pointers,{o.as_pointer():o.data.as_pointer() if o.data else None for o in self.scene.objects});self.health()

    def test_topology_native_preview_cancel_stale_cut_and_confirmation(self):
        e,c,r,p,v=self.setup_topology();self.scene.bc_environment.parcel_operation='SPLIT';before=self.state();ids=inventory()
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_boundary(action='PREVIEW'));self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        bpy.ops.building_creator.parcel_boundary(action='CANCEL');self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        bpy.ops.building_creator.parcel_boundary(action='PREVIEW');self.scene.bc_environment.parcel_cut_t_a=.4
        self.assertEqual({'CANCELLED'},bpy.ops.building_creator.parcel_boundary(action='APPLY'));self.assertEqual(before,self.state())
        bpy.ops.building_creator.parcel_boundary(action='PREVIEW');self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_boundary(action='APPLY'));self.assertEqual(2,len(load_environment(self.scene).data['parcels']));self.health()

    def test_topology_silent_wrong_realized_vertices_are_rejected_and_rolled_back(self):
        self.setup_topology();prop=self.propose('SPLIT');before=self.state();ids=inventory();apply=EnvironmentAdapter.apply
        def wrong(adapter,change,ctx):
            result=apply(adapter,change,ctx)
            if change.after and change.after.component['semantic'].startswith('parcel:'):
                obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==change.component_id);obj.data.vertices[0].co.x+=.01
            return result
        with patch.object(EnvironmentAdapter,'apply',wrong),self.assertRaises(Exception):self.publish(prop)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.health()

    def test_topology_linked_external_ground_stays_exact(self):
        from building_creator.blender.ground_runtime import link_proposal
        from building_creator.blender.ground_sources import source_evidence
        e,c,r,p,v=self.setup_topology();source=self.source(x=0);original=source_evidence(self.scene,source)
        d,t,bindings=link_proposal(self.scene,e,c,v,source);self.publish({'environment':d,'city':t},external_bindings=bindings)
        before=self.physical();q=self.split(p);self.publish(self.propose('MERGE',p,q));self.assertEqual(original,source_evidence(self.scene,source));self.assertEqual(before,self.physical());self.health()
        source.data.vertices[0].co.z+=.01;self.scene.view_layers[0].update()
        with self.assertRaisesRegex(ValueError,'변경'):self.propose('SPLIT',p)

    def test_topology_rotated_frame_and_surviving_native_properties_remain_exact(self):
        from building_creator.application.commands.village import transform
        e,c,r,p,v=self.setup_topology();d=transform(e,v,[100,20,2],.37);self.publish({'environment':d,'city':c})
        obj=next(o for o in self.scene.objects if o.name=='parcel:'+p);obj['user_note']={'nested':[2,3]};obj.name='User renamed parcel'
        before=self.physical();q=self.split(p);self.publish(self.propose('MERGE',p,q))
        self.assertEqual([2,3],list(obj['user_note']['nested']));self.assertEqual('User renamed parcel',obj.name);self.assertEqual(before,self.physical());self.health()

    def test_topology_occupied_rebinding_failure_restores_exact_refs_and_raw(self):
        e,c,r,p,v=self.setup_topology();bp=self.design();pid=self.place(bp,8);sid=load_city(self.scene).data['placements'][pid]['site_id']
        for op in ('SPLIT','MERGE'):
            if op=='MERGE':q=self.split(p);self.assertEqual(q,load_environment(self.scene).data['sites'][sid]['parcel_id'])
            prop=self.propose(op,p,q if op=='MERGE' else None);before=self.state();ids=inventory();physical=self.physical();persist=EnvironmentAdapter.persist
            def failed(adapter,*args):persist(adapter,*args);raise RuntimeError('Injected occupied reference persist')
            with patch.object(EnvironmentAdapter,'persist',failed),self.assertRaises(Exception):self.publish(prop)
            self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(physical,self.physical());self.health()

if __name__=='__main__':
    suite=unittest.TestSuite(TopologyIntegrationTests(n) for n in dir(TopologyIntegrationTests) if n.startswith('test_topology_'))
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():raise RuntimeError('Topology integration failed')
