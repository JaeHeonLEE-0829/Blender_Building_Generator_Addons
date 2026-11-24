"""One real shared wall through explicit parcel topology and multi-member edit."""
from copy import deepcopy
from threading import Event
from unittest.mock import patch
import json,bpy
from test_prepared_parcel_native import PreparedParcelNative
from test_shared_fences_native import SharedFenceIntegrationTests
from test_ground_modes import inventory
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city
from building_creator.blender.parcel_runtime import proposal as parcel_proposal
from building_creator.blender.fence_runtime import proposal as fence_proposal
from building_creator.core.values import digest


class SharedBoundaryTopologyNative(PreparedParcelNative):
    def prepare_span(self):
        SharedFenceIntegrationTests.fixture(self);s=self.scene.bc_environment;s.fence_action='CREATE';s.fence_shared_id=''
        p=fence_proposal(self.scene);self.assertFalse(p['blocked'],p['report']);self.publish(p);self.fid=p['report']['fence_id']
        e=load_environment(self.scene);s.region_selection_id=e.data['parcels'][self.pids[0]]['region_id'];s.parcel_selection_id=self.pids[0];s.parcel_operation='SPLIT';s.parcel_cut_edge_a=2;s.parcel_cut_edge_b=4;s.parcel_cut_t_a=.515625;s.parcel_cut_t_b=.484375;s.parcel_joint_ids=json.dumps([self.pids[1]])
        return self.fid

    def fence_objects(self):
        entries={v.component_id for v in load_environment_plan(self.scene).components if v.component['semantic'].startswith('fence:'+self.fid+':')}
        return {o['bc_environment_component']:(o.as_pointer(),o.data.as_pointer(),facts(o)) for o in self.scene.objects if o.get('bc_environment_component') in entries}

    def test_actual_explicit_split_merge_keeps_single_wall_native_objects_meshes_and_refs(self):
        fid=self.prepare_span();before=load_environment(self.scene);neighbor=deepcopy(before.data['parcels'][self.pids[1]]);objects=self.fence_objects();city=self.scene['bc_city_document']
        q=parcel_proposal(self.scene);self.assertTrue(q['report'][0]['attachment_changes']['shared_correspondence']);self.publish_prepared(q);self.health();e=load_environment(self.scene)
        self.assertEqual(1,len(e.data['fences']));self.assertEqual(3,len(e.data['fences'][fid]['shared']['members']));self.assertEqual(objects,self.fence_objects());self.assertEqual(neighbor,e.data['parcels'][self.pids[1]]);self.assertEqual(city,self.scene['bc_city_document'])
        result_ids=[r['parcel_id'] for r in q['report'] if r['action']=='SPLIT' and r['after']];self.assertEqual(2,len(result_ids))
        s=self.scene.bc_environment;s.parcel_operation='MERGE';s.parcel_selection_id=result_ids[0];s.parcel_merge_selection_id=result_ids[1];s.parcel_joint_ids=json.dumps([self.pids[1]])
        p=parcel_proposal(self.scene);self.publish_prepared(p);self.health();self.assertEqual(objects,self.fence_objects());self.assertEqual(neighbor,load_environment(self.scene).data['parcels'][self.pids[1]])

    def test_actual_all_member_confirmation_coedit_and_forged_signature_partial_failure(self):
        self.prepare_span();self.publish_prepared(parcel_proposal(self.scene));self.health();e=load_environment(self.scene);s=self.scene.bc_environment;s.fence_shared=True;s.fence_shared_id=self.fid
        from building_creator.blender.shared_fence_runtime import load
        load(self.scene);s.fence_height=1.5;s.fence_kit='WOOD'
        bad=fence_proposal(self.scene);self.assertTrue(bad['blocked']);self.assertTrue(any('모든 필지' in r for r in bad['report']['reasons']))
        s.fence_shared_confirm_ids=json.dumps(sorted({m['parcel_id'] for m in e.data['fences'][self.fid]['shared']['members']}));q=fence_proposal(self.scene);self.assertFalse(q['blocked'],q['report'])
        before=self.state();ids=inventory();native={o.as_pointer():facts(o) for o in self.scene.objects};original=EnvironmentAdapter.apply;wrong=bpy.data.materials.new('Explicit joint fence wrong material fixture')
        try:
            resources=inventory()
            for kind in ('geometry','material'):
                print('Explicit shared coedit actual fault subcase: '+kind,flush=True)
                writes=[]
                def corrupt(adapter,change,context):
                    value=original(adapter,change,context)
                    if change.after and change.after.component['semantic'].startswith('fence:'):
                        obj=next(o for o in adapter.objects(adapter.owner) if o.get('bc_environment_component')==change.component_id and o not in adapter.pending_delete)
                        if kind=='geometry':obj.data.vertices[0].co.z+=.01;obj.data.update()
                        else:obj.data.materials[0]=wrong
                        obj['bc_environment_realized']=digest(facts(obj));writes.append(kind)
                    return value
                with patch.object(EnvironmentAdapter,'apply',corrupt),self.assertRaises(Exception,msg='Actual '+kind+' mismatch must be detected despite forged native marker'):self.publish(q)
                self.assertTrue(writes);self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(native,{o.as_pointer():facts(o) for o in self.scene.objects})
        finally:bpy.data.materials.remove(wrong)
        self.assertEqual(ids,inventory());self.publish(q);self.health();self.assertEqual(e.data['parcels'],load_environment(self.scene).data['parcels'])

    def test_actual_neighbor_native_lock_stale_selection_faults_and_child_creation_cancel_restore(self):
        self.prepare_span();s=self.scene.bc_environment;before=self.state();ids=inventory();s.parcel_joint_ids='[]'
        with self.assertRaises(ValueError):parcel_proposal(self.scene)
        s.parcel_joint_ids=json.dumps([self.pids[1]]);q=parcel_proposal(self.scene);plan=load_environment_plan(self.scene);cid=next(v.component_id for v in plan.components if v.component['semantic']=='parcel:'+self.pids[1]);obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==cid);obj['bc_locked']=True
        try:
            with self.assertRaises(ValueError):q['validate']()
            self.assertTrue(obj['bc_locked']);self.assertEqual(before,self.state())
        finally:del obj['bc_locked']
        s.parcel_joint_ids='[]'
        with self.assertRaises(ValueError):q['validate']()
        s.parcel_joint_ids=json.dumps([self.pids[1]]);native={o.as_pointer():facts(o) for o in self.scene.objects}
        for stage in ('BEFORE','PRECOMMIT'):
            def fault(at):
                if at==stage:raise RuntimeError('Explicit shared topology phase fault '+stage)
            with self.assertRaises(Exception):self.publish_prepared(q,fault=fault)
            self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(native,{o.as_pointer():facts(o) for o in self.scene.objects})
        stop=Event();writes=[];original=EnvironmentAdapter.apply
        def cancel(adapter,change,context):
            value=original(adapter,change,context)
            if change.after and change.after.component['semantic'].startswith('parcel:'):writes.append(change.component_id);stop.set()
            return value
        with patch.object(EnvironmentAdapter,'apply',cancel),self.assertRaises(Exception):self.publish_prepared(q,cancelled=stop.is_set)
        self.assertTrue(writes);self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(native,{o.as_pointer():facts(o) for o in self.scene.objects});self.health()
