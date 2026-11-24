import json
from copy import deepcopy
from threading import Event
from unittest.mock import patch
from test_prepared_parcel_native import PreparedParcelNative
from test_ground_modes import inventory
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city
from building_creator.blender.parcel_runtime import proposal,preview
from building_creator.blender.yard_runtime import proposal as yard_proposal
from building_creator.core.frames import point


class YardTopologyNative(PreparedParcelNative):
    def yard_fixture(self):
        pid,sid=self.prepare();e=load_environment(self.scene);p=e.data['parcels'][pid];poly=p['polygon'];x=min(v[0] for v in poly);y=max(v[1] for v in poly)
        patch_xy=[[x+2,y-2.5],[x+4,y-2.5],[x+4,y-1.5],[x+2,y-1.5]]
        s=self.scene.bc_environment;s.yard_parcel_id=pid;s.yard_action='CREATE';s.yard_polygon=json.dumps([point(e.data['frames'][p['frame_id']],v)[:2] for v in patch_xy])
        q=yard_proposal(self.scene);self.publish(q)
        e=load_environment(self.scene).edited(lambda d:d['parcels'][pid]['yard'].update(future={'opaque':[.125,'keep']},extensions={'custom':{'typed':[1,False]}}))
        self.publish({'environment':e,'city':load_city(self.scene)})
        return pid,sid

    def yard_object(self,yid):
        entry=next(e for e in load_environment_plan(self.scene).components if e.component['semantic']=='yard:'+yid)
        return next(o for o in self.scene.objects if o.get('bc_environment_component')==entry.component_id)

    def test_split_merge_preserve_one_yard_all_unknown_data_and_native_mesh_pointer(self):
        pid,sid=self.yard_fixture();e=load_environment(self.scene);old=deepcopy(e.data['parcels'][pid]['yard']);obj=self.yard_object(old['yard_id']);pointer=obj.as_pointer();mesh=obj.data.as_pointer()
        p=proposal(self.scene);self.assertTrue(p['report'][0]['yard_changes']);preview(self.scene,p);self.publish_prepared(p);self.health()
        d=load_environment(self.scene);owners=[k for k,v in d.data['parcels'].items() if v.get('yard')];self.assertEqual(1,len(owners));target=owners[0]
        actual=deepcopy(d.data['parcels'][target]['yard']);actual.pop('support_token');expected=deepcopy(old);expected.pop('support_token');self.assertEqual(expected,actual)
        kept=self.yard_object(old['yard_id']);self.assertEqual(pointer,kept.as_pointer());self.assertEqual(mesh,kept.data.as_pointer())
        other=next(k for k in d.data['parcels'] if k!=pid);s=self.scene.bc_environment;s.parcel_operation='MERGE';s.parcel_selection_id=pid;s.parcel_merge_selection_id=other
        q=proposal(self.scene);self.publish_prepared(q);self.health();merged=load_environment(self.scene)
        self.assertEqual(old['yard_id'],merged.data['parcels'][pid]['yard']['yard_id']);kept=self.yard_object(old['yard_id']);self.assertEqual(pointer,kept.as_pointer());self.assertEqual(mesh,kept.data.as_pointer())

    def test_failure_and_cancel_restore_exact_yard_raw_native_and_resources(self):
        self.yard_fixture();p=proposal(self.scene);before=self.state();ids=inventory();native={o.as_pointer():facts(o) for o in self.scene.objects};apply=EnvironmentAdapter.apply
        def broken(adapter,change,context):apply(adapter,change,context);raise RuntimeError('Yard correspondence mutation fault')
        with patch.object(EnvironmentAdapter,'apply',broken),self.assertRaisesRegex(RuntimeError,'Yard'):self.publish_prepared(p)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(native,{o.as_pointer():facts(o) for o in self.scene.objects})
        stop=Event()
        def cancelled(adapter,change,context):result=apply(adapter,change,context);stop.set();return result
        with patch.object(EnvironmentAdapter,'apply',cancelled),self.assertRaises(Exception):self.publish_prepared(p,cancelled=stop.is_set)
        self.assertTrue(stop.is_set());self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(native,{o.as_pointer():facts(o) for o in self.scene.objects});self.health()

    def test_yard_native_lock_custom_attachment_and_real_mesh_edit_are_blocked(self):
        pid,_=self.yard_fixture();e=load_environment(self.scene);obj=self.yard_object(e.data['parcels'][pid]['yard']['yard_id']);before=self.state();ids=inventory()
        for key in ('bc_locked','bc_detached','future_attachment'):
            exists=key in obj;old=obj.get(key);obj[key]=True
            try:
                with self.assertRaises(ValueError):proposal(self.scene)
                self.assertTrue(obj[key]);self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
            finally:
                if exists:obj[key]=old
                else:del obj[key]
        old=obj.data.vertices[0].co.copy();obj.data.vertices[0].co.x+=.02;obj.data.update()
        try:
            with self.assertRaises(ValueError):proposal(self.scene)
            self.assertNotEqual(old,obj.data.vertices[0].co);self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        finally:obj.data.vertices[0].co=old;obj.data.update()
        self.health()
