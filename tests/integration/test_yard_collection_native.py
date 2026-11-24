from copy import deepcopy
from threading import Event
from unittest.mock import patch
from test_yard_topology_native import YardTopologyNative
from test_ground_modes import inventory
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.yard_runtime import proposal as yard_proposal
from building_creator.blender.parcel_runtime import proposal,preview
from building_creator.core.frames import point
from building_creator.core.yards import patches,selected

class YardCollectionNative(YardTopologyNative):
    def multi_fixture(self):
        import json
        pid,sid=self.yard_fixture();e=load_environment(self.scene);p=e.data['parcels'][pid];x=min(v[0] for v in p['polygon']);y=max(v[1] for v in p['polygon'])
        xy=[[x+6,y-2.5],[x+8,y-2.5],[x+8,y-1.5],[x+6,y-1.5]]
        s=self.scene.bc_environment;s.yard_action='CREATE';s.yard_parcel_id=pid;s.yard_polygon=json.dumps([point(e.data['frames'][p['frame_id']],v)[:2] for v in xy])
        q=yard_proposal(self.scene);self.publish(q);self.health();return pid,sid

    def test_actual_multiple_yard_topology_and_selected_style_preserve_other_geometry(self):
        pid,_=self.multi_fixture();e=load_environment(self.scene);old=deepcopy(e.data['parcels'][pid]['yard']);ids=[v['yard_id'] for v in patches(old)]
        native={y:(self.yard_object(y).as_pointer(),self.yard_object(y).data.as_pointer()) for y in ids}
        q=proposal(self.scene);self.assertEqual(2,len(q['report'][0]['yard_changes']));preview(self.scene,q);self.publish_prepared(q);self.health()
        d=load_environment(self.scene);owners=[k for k,p in d.data['parcels'].items() if patches(p.get('yard'))];self.assertEqual(1,len(owners))
        s=self.scene.bc_environment;s.parcel_operation='MERGE';s.parcel_selection_id=pid;s.parcel_merge_selection_id=next(k for k in d.data['parcels'] if k!=pid)
        q=proposal(self.scene);self.publish_prepared(q);self.health()
        for y in ids:self.assertEqual(native[y],(self.yard_object(y).as_pointer(),self.yard_object(y).data.as_pointer()))
        e=load_environment(self.scene);before=deepcopy(selected(e.data['parcels'][pid]['yard'],ids[0]));obj=self.yard_object(ids[0]);fixed=facts(obj)
        s.yard_parcel_id=pid;s.yard_action='STYLE';s.yard_selection_id=ids[1];s.yard_material='rock'
        q=yard_proposal(self.scene);self.assertEqual([ids[0]],q['report']['other_yards_preserved']);self.publish(q);self.health()
        self.assertEqual(before,selected(load_environment(self.scene).data['parcels'][pid]['yard'],ids[0]));self.assertEqual(fixed,facts(obj))
        self.assertEqual(2,sum(v.component['semantic'].startswith('yard:') for v in load_environment_plan(self.scene).components))

    def test_actual_multi_yard_fault_cancel_and_second_patch_lock_keep_all_resources(self):
        pid,_=self.multi_fixture();e=load_environment(self.scene);ids=[v['yard_id'] for v in patches(e.data['parcels'][pid]['yard'])]
        q=proposal(self.scene);before=self.state();resources=inventory();native={o.as_pointer():facts(o) for o in self.scene.objects};apply=EnvironmentAdapter.apply
        def broken(adapter,change,context):apply(adapter,change,context);raise RuntimeError('Multiple-yard actual mutation fault')
        with patch.object(EnvironmentAdapter,'apply',broken),self.assertRaisesRegex(RuntimeError,'Multiple-yard'):self.publish_prepared(q)
        self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(native,{o.as_pointer():facts(o) for o in self.scene.objects})
        stop=Event()
        def cancel(adapter,change,context):value=apply(adapter,change,context);stop.set();return value
        with patch.object(EnvironmentAdapter,'apply',cancel),self.assertRaises(Exception):self.publish_prepared(q,cancelled=stop.is_set)
        self.assertTrue(stop.is_set());self.assertEqual(before,self.state());self.assertEqual(resources,inventory())
        second=self.yard_object(ids[1]);second['bc_locked']=True
        try:
            with self.assertRaises(ValueError):proposal(self.scene)
            self.assertTrue(second['bc_locked']);self.assertEqual(before,self.state());self.assertEqual(resources,inventory())
        finally:del second['bc_locked']
        self.health()
