"""Fresh native guards, exact legacy ground checks and prepared road recovery."""
from pathlib import Path
import ast,math,time,threading,hashlib
from unittest.mock import patch
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from test_roads import RoadIntegrationTests
from test_ground_modes import inventory
from building_creator.blender import road_runtime,ground_sources,environment_runtime,runtime,village_runtime
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city
from building_creator.core.ground_projection import GroundProjection
from building_creator.application.services import road_proposal
from building_creator.application.services.transaction import Cancelled

class RoadProposalWorkerNative(RoadIntegrationTests):
    def publish_prepared(self,p,**kw):
        with runtime.MutationGuard():
            for _ in village_runtime.commit_steps(self.scene,p['source_environment'],p['environment'],p['source_city'],p['city'],input_validator=p['validate'],prepared_environment=p['preparation'],**kw):pass

    def test_native_height_and_exact_coverage_equal_the_actual_archived_060_sampler(self):
        root=Path(__file__).resolve().parents[2]/'.local/environment-v1/full-goal-20261025/asset-spatial-32a5-final/building_creator'
        code=(root/'blender/ground_sources.py').read_text(encoding='utf8');tree=ast.parse(code);node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='value_surface')
        scope={'math':math,'Vector':Vector,'BVHTree':BVHTree};exec(compile(ast.Module(body=[node],type_ignores=[]),str(root/'blender/ground_sources.py'),'exec'),scope)
        reference=scope['value_surface'];h=.00025
        vertices=[[-3,-3,0],[3,-3,.3],[3,3,.3],[-3,3,0],[-h,-h,.15],[h,-h,.15],[h,h,.15],[-h,h,.15]]
        ring=[t for a,b,c,d in ((0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)) for t in ((a,b,c),(a,c,d))]
        for offset in (0,6500.375):
            v=[[x+offset,y-offset,z] for x,y,z in vertices]
            for triangles in (ring,[*ring,[4,5,6],[4,6,7]],[list(reversed(t)) for t in ring]):
                old,new=reference(v,triangles),ground_sources.value_surface(v,triangles)
                for query in ([[-1,-1],[1,-1],[1,1],[-1,1]],[[2,0],[2.5,0],[2.5,1],[2,1]],[[4,0],[5,0],[5,1],[4,1]]):
                    poly=[[x+offset,y-offset] for x,y in query];outcomes=[]
                    for sample in (old,new):
                        try:sample.covered(poly);outcomes.append(None)
                        except ValueError as exc:outcomes.append(str(exc))
                    self.assertEqual(outcomes[0],outcomes[1]);self.assertEqual(old.contact_points(poly),new.contact_points(poly));self.assertEqual(old.support_triangles(poly),new.support_triangles(poly))
                for x,y in ((2,.5),(-2,.5),(0,0)):
                    outcomes=[]
                    for sample in (old,new):
                        try:outcomes.append(sample(x+offset,y-offset))
                        except ValueError as exc:outcomes.append(str(exc))
                    self.assertEqual(*outcomes)

    def test_command_plan_coverage_worker_native_queries_and_single_preparation(self):
        self.setup_road();before=self.state();ids=inventory();owner=threading.get_ident();plans=[];coverage=[];queries=[]
        real_prepare=environment_runtime.prepare_environment;real_covered=GroundProjection.covered;real_surface=ground_sources.value_surface
        def prepare(*a,**kw):plans.append(threading.get_ident());self.assertNotEqual(owner,plans[-1]);return real_prepare(*a,**kw)
        def covered(s,*a,**kw):coverage.append(threading.get_ident());return real_covered(s,*a,**kw)
        def surface(*a,**kw):
            self.assertEqual(owner,threading.get_ident());sample=real_surface(*a,**kw)
            def query(x,y):queries.append(threading.get_ident());self.assertEqual(owner,queries[-1]);return sample(x,y)
            for k in ('projection','covered','contact_points','support_triangles'):setattr(query,k,getattr(sample,k))
            return query
        with patch.object(environment_runtime,'prepare_environment',prepare),patch.object(GroundProjection,'covered',covered),patch.object(ground_sources,'value_surface',surface):p=road_runtime.proposal(self.scene)
        self.assertFalse(p['blocked'],p['report']);self.assertEqual(1,len(plans));self.assertTrue(any(t!=owner for t in coverage));self.assertTrue(queries);self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        with patch.object(village_runtime,'prepare_environment',side_effect=AssertionError('Repeated road plan preparation')):self.publish_prepared(p)
        self.health()

    def test_cancel_settings_raw_and_native_lock_during_command_never_publish_late_results(self):
        self.setup_road();before=self.state();ids=inventory();s=self.scene.bc_environment;old_width=s.road_edit_width
        entry=next(e for e in load_environment_plan(self.scene).components if e.component['semantic']=='road:'+s.road_selection_id);obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==entry.component_id);old_flag=obj.get('bc_locked',False)
        for mode in ('CANCEL','INPUT','RAW','LOCK'):
            started=threading.Event();release=threading.Event();finished=threading.Event();stop=threading.Event();real=road_proposal.compute
            def blocked(*a,**kw):
                started.set();release.wait(10)
                try:return real(*a,**kw)
                finally:finished.set()
            with patch.object(road_proposal,'compute',blocked):
                steps=road_runtime.proposal_steps(self.scene,stop.is_set);deadline=time.monotonic()+10
                while not started.is_set() and time.monotonic()<deadline:next(steps);time.sleep(.001)
                self.assertTrue(started.is_set())
                if mode=='CANCEL':stop.set()
                elif mode=='INPUT':s.road_edit_width=old_width+.1
                elif mode=='RAW':self.scene['bc_environment_document']=before[0]+' '
                else:obj['bc_locked']=True;release.set()
                try:
                    if mode=='LOCK':
                        p=road_runtime.consume(steps);self.assertTrue(p['blocked']);self.assertTrue(any('잠금' in r for r in p['report']['reasons']));self.assertTrue(obj['bc_locked'])
                    else:
                        with self.assertRaises(Cancelled if mode=='CANCEL' else ValueError):next(steps)
                finally:release.set();self.assertTrue(finished.wait(10));steps.close()
            self.assertEqual((before[0]+' ',*before[1:]) if mode=='RAW' else before,self.state());self.assertEqual(ids,inventory())
            s.road_edit_width=old_width;self.scene['bc_environment_document']=before[0];obj['bc_locked']=old_flag
        self.health()

    def test_prepared_actual_apply_fault_cancel_and_postworker_edit_restore_raw_and_resources(self):
        self.setup_road();p=road_runtime.proposal(self.scene);self.assertFalse(p['blocked'],p['report']);before=self.state();ids=inventory();native={o.as_pointer():facts(o) for o in self.scene.objects};apply=EnvironmentAdapter.apply
        def broken(adapter,change,context):apply(adapter,change,context);raise RuntimeError('Road worker actual apply fault')
        with patch.object(EnvironmentAdapter,'apply',broken),self.assertRaisesRegex(RuntimeError,'Road worker'):self.publish_prepared(p)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(native,{o.as_pointer():facts(o) for o in self.scene.objects})
        stop=threading.Event()
        def cancelled(adapter,change,context):r=apply(adapter,change,context);stop.set();return r
        with patch.object(EnvironmentAdapter,'apply',cancelled),self.assertRaises(Exception):self.publish_prepared(p,cancelled=stop.is_set)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.health()
        support=road_runtime.support_steps
        def postworker_edit(*a,**kw):
            yield from support(*a,**kw)
            cid=next(e.component_id for e in p['plan'].components if e.component['semantic']=='road:'+self.scene.bc_environment.road_selection_id)
            obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==cid)
            obj.data.vertices[0].co.z+=.003;obj.data.update()
        with patch.object(road_runtime,'support_steps',postworker_edit),self.assertRaisesRegex(RuntimeError,'결과 검증 중'):
            self.publish_prepared(p)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(native,{o.as_pointer():facts(o) for o in self.scene.objects});self.health()

    def test_actual_edit_while_coverage_worker_waits_is_preserved_and_blocks_preview(self):
        self.setup_road();before=self.state();ids=inventory();started=threading.Event();release=threading.Event();finished=threading.Event();real=road_proposal.contacts
        entry=next(e for e in load_environment_plan(self.scene).components if e.component['semantic']=='road:'+self.scene.bc_environment.road_selection_id);obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==entry.component_id);original=obj.data.vertices[0].co.z
        def blocked(*a,**kw):
            started.set();release.wait(10)
            try:return real(*a,**kw)
            finally:finished.set()
        try:
            with patch.object(road_runtime,'contacts',blocked):
                steps=road_runtime.proposal_steps(self.scene);deadline=time.monotonic()+15
                while not started.is_set() and time.monotonic()<deadline:next(steps);time.sleep(.001)
                self.assertTrue(started.is_set());obj.data.vertices[0].co.z=original+.00001;obj.data.update();bpy.context.view_layer.update();edited=facts(obj);release.set()
                p=road_runtime.consume(steps);self.assertTrue(p['blocked'],p['report']);self.assertTrue(finished.wait(10))
                self.assertEqual(edited,facts(obj));self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        finally:release.set();obj.data.vertices[0].co.z=original;obj.data.update();bpy.context.view_layer.update()
        self.health()
