import time,threading
from unittest.mock import patch
from test_prepared_parcel_native import PreparedParcelNative
from test_ground_modes import inventory
from building_creator.blender import parcel_runtime,ground_sources,environment_runtime
from building_creator.application.services import parcel_proposal
from building_creator.application.services.transaction import Cancelled


class ParcelProposalWorkerNative(PreparedParcelNative):
    def test_native_lock_changed_during_pure_work_is_still_detected_and_preserved(self):
        self.prepare();before=self.state();ids=inventory();started=threading.Event();release=threading.Event();finished=threading.Event();real=parcel_proposal.compute
        from building_creator.blender.adapters.environment import load_environment_plan
        semantic='parcel:'+self.scene.bc_environment.parcel_selection_id
        entry=next(e for e in load_environment_plan(self.scene).components if e.component['semantic']==semantic)
        obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==entry.component_id)
        original=obj.get('bc_locked',False)
        def blocked(*args,**kw):
            started.set();release.wait(10)
            try:return real(*args,**kw)
            finally:finished.set()
        try:
            with patch.object(parcel_proposal,'compute',blocked):
                steps=parcel_runtime.proposal_steps(self.scene);deadline=time.monotonic()+10
                while not started.is_set() and time.monotonic()<deadline:next(steps);time.sleep(.001)
                self.assertTrue(started.is_set());obj['bc_locked']=True;release.set()
                with self.assertRaisesRegex(ValueError,'잠금'):
                    deadline=time.monotonic()+15
                    while time.monotonic()<deadline:next(steps);time.sleep(.001)
                self.assertTrue(finished.wait(10))
            self.assertTrue(obj['bc_locked']);self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        finally:
            release.set();obj['bc_locked']=original
        self.health()

    def test_support_queries_stay_native_thread_and_pure_plan_is_worker_owned(self):
        self.prepare();before=self.state();ids=inventory();owner=threading.get_ident();queries=[];plans=[]
        real_surface=ground_sources.surface;real_prepare=environment_runtime.prepare_environment
        def surface(*args,**kw):
            queries.append(threading.get_ident());self.assertEqual(owner,queries[-1]);return real_surface(*args,**kw)
        def prepare(*args,**kw):
            plans.append(threading.get_ident());self.assertNotEqual(owner,plans[-1]);return real_prepare(*args,**kw)
        with patch.object(ground_sources,'surface',surface),patch.object(environment_runtime,'prepare_environment',prepare):
            p=parcel_runtime.proposal(self.scene)
        self.assertTrue(queries);self.assertEqual(1,len(plans));self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        p['validate']();self.publish_prepared(p);self.health()

    def test_cancel_and_stale_inputs_while_worker_waits_never_publish_late_result(self):
        self.prepare();before=self.state();ids=inventory();s=self.scene.bc_environment;name=s.parcel_name
        for mode in ('CANCEL','INPUT','RAW'):
            started=threading.Event();release=threading.Event();finished=threading.Event();stop=threading.Event();real=parcel_proposal.compute
            def blocked(*args,**kw):
                started.set();release.wait(10)
                try:return real(*args,**kw)
                finally:finished.set()
            with patch.object(parcel_proposal,'compute',blocked):
                steps=parcel_runtime.proposal_steps(self.scene,stop.is_set);deadline=time.monotonic()+10
                while not started.is_set() and time.monotonic()<deadline:next(steps);time.sleep(.001)
                self.assertTrue(started.is_set())
                if mode=='CANCEL':stop.set()
                elif mode=='INPUT':s.parcel_name=name+' changed'
                else:self.scene['bc_environment_document']=before[0]+' '
                try:
                    with self.assertRaises(Cancelled if mode=='CANCEL' else ValueError):next(steps)
                finally:
                    release.set();self.assertTrue(finished.wait(10))
            expected=(before[0]+' ',*before[1:]) if mode=='RAW' else before
            self.assertEqual(expected,self.state());self.assertEqual(ids,inventory())
            from building_creator.operators.parcels import _drafts
            from building_creator.operators.environment import _previews
            self.assertNotIn(self.scene.as_pointer(),_drafts);self.assertNotIn(self.scene.as_pointer(),_previews)
            s.parcel_name=name;self.scene['bc_environment_document']=before[0]
        self.health()
