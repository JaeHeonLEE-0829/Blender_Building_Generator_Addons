"""Adapter primitive tests. Not proof of an end-user wire authoring workflow.

The explicit opaque fixture extension drives a test generator; the production
Environment.utility_spans authority/UI integration follows separately.
"""
from copy import deepcopy
from threading import Event
from unittest.mock import patch
import bpy
from test_ground_modes import GroundModesIntegrationTests,inventory,drain
from building_creator.generators.environment import hillside,EnvironmentGenerator
from building_creator.core.utility_connections import points
from building_creator.core.contracts.generation import PlannedComponent,GenerationPlan
from building_creator.core.values import stable_id
from building_creator.application.services.environment import EnvironmentService
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.blender.adapters.environment import EnvironmentAdapter,load_environment,load_environment_plan,facts
from building_creator.blender.environment_curves import verify
from building_creator.validation.reconciliation import reconcile

FIXTURE='org.buildingcreator.test_native_curve_adapter'

class FixtureGenerator:
    def generate(self,document,blockout=False):
        base=EnvironmentGenerator().generate(document,blockout);entries=list(base.components)
        for g in document.data['extensions'].get(FIXTURE,[]):
            g={**deepcopy(g),'expression':document.data['expression'],'blockout':blockout,'material_version':document.data.get('resource_version',1)};cid=stable_id('cmp',document.building_id,'wire:'+g['wire_id']);entries.append(PlannedComponent.create({'component_id':cid,'state':{'generation':'GENERATED'},'semantic':'wire:'+g['wire_id'],'environment_id':document.building_id},g))
        return GenerationPlan(document.building_id,document.hash,tuple(entries))

class UtilityCurveNative(GroundModesIntegrationTests):
    def document(self,with_curves=True,sag=.6,frame=None):
        e=hillside(size=16,road=False)
        curves=[{'kind':'ENV_CURVE','curve_version':'1.0.0','segments':32,'points':points([-3,i,8 if i<3 else 6],[3,i,8 if i<3 else 6],sag),'radius':.0125 if i<3 else .009,'materials':['facility_dark'],'wire_id':stable_id('wire','native-curve-fixture',i),'frame':frame or {'origin':[0,0,0],'yaw':0}} for i in range(4)] if with_curves else []
        return e.edited(lambda d:(d['grounds'][next(iter(d['grounds']))].update(slope=[0,0],amplitude=0),d['vegetation'][next(iter(d['vegetation']))].update(density=0),d['extensions'].__setitem__(FIXTURE,curves)))

    def run_plan(self,e,cancelled=lambda:False):
        adapter=EnvironmentAdapter(self.scene);service=EnvironmentService(adapter,Diagnostics(),FixtureGenerator());p=drain(service.execute_steps(load_environment(self.scene),e,load_environment_plan(self.scene),cancelled=cancelled));self.assertEqual([],reconcile(p,adapter.bindings(e.building_id)));return p

    def curves(self):return [o for o in self.scene.objects if o.type=='CURVE' and o.get('bc_environment_id')]
    def physical(self):return {o.as_pointer():(o.data.as_pointer(),facts(o)) for o in self.scene.objects if o.get('bc_environment_id')}

    def test_native_curve_32_segments_exact_observation_and_frame_data_reuse(self):
        e=self.document();p=self.run_plan(e);self.assertEqual(4,len(self.curves()));before={o['bc_environment_component']:o.data.as_pointer() for o in self.curves()}
        for obj in self.curves():
            g=p.by_id[obj['bc_environment_component']].payload['geometry'];verify(obj,g,list(obj.data.materials));self.assertEqual(33,len(obj.data.splines[0].points))
        moved=e.edited(lambda d:[v.update(frame={'origin':[.37,.21,.11],'yaw':.13}) for v in d['extensions'][FIXTURE]]);p=self.run_plan(moved)
        for obj in self.curves():self.assertEqual(before[obj['bc_environment_component']],obj.data.as_pointer())
        obj=self.curves()[0];obj.data.splines[0].points[10].co.x+=1e-6;edited=self.physical();raw=self.state();resources=inventory();desired=moved.edited(lambda d:d['extensions'][FIXTURE][0]['points'][10].__setitem__(2,7.5))
        with self.assertRaises(Exception):self.run_plan(desired)
        self.assertEqual(edited,self.physical());self.assertEqual(raw,self.state());self.assertEqual(resources,inventory())

    def test_curve_corruption_write_cancel_persist_restore_and_user_orphan_preserved(self):
        base=self.document(False);self.run_plan(base);desired=base.edited(lambda d:d['extensions'].__setitem__(FIXTURE,self.document().data['extensions'][FIXTURE]));before=self.state();native=self.physical();resources=inventory();original=EnvironmentAdapter.apply
        def unchanged():self.assertEqual(before,self.state());self.assertEqual(native,self.physical());self.assertEqual(resources,inventory())
        def corrupt(adapter,change,context):
            result=original(adapter,change,context)
            if change.after and change.after.geometry_value('kind')=='ENV_CURVE':next(o for o in adapter.scene.objects if o.get('bc_environment_component')==change.component_id).data.bevel_depth*=2
            return result
        with patch.object(EnvironmentAdapter,'apply',corrupt),self.assertRaises(Exception):self.run_plan(desired)
        unchanged();stop=Event()
        def wrote(adapter,change,context):
            result=original(adapter,change,context)
            if change.after and change.after.geometry_value('kind')=='ENV_CURVE':stop.set()
            return result
        with patch.object(EnvironmentAdapter,'apply',wrote),self.assertRaises(Exception):self.run_plan(desired,cancelled=stop.is_set)
        self.assertTrue(stop.is_set());unchanged();original_persist=EnvironmentAdapter.persist
        def failed(adapter,*args):original_persist(adapter,*args);raise RuntimeError('Native curve persist fault')
        with patch.object(EnvironmentAdapter,'persist',failed),self.assertRaises(Exception):self.run_plan(desired)
        unchanged();foreign=[]
        def foreign_orphan(adapter,change,context):
            result=corrupt(adapter,change,context)
            if not foreign:foreign.append(bpy.data.curves.new('Unrelated new user curve','CURVE'))
            return result
        with patch.object(EnvironmentAdapter,'apply',foreign_orphan),self.assertRaises(Exception):self.run_plan(desired)
        from building_creator.blender.village_runtime import cleanup_new_unused
        cleanup_new_unused(resources)
        self.assertEqual(before,self.state());self.assertEqual(native,self.physical());expected=deepcopy(resources);expected['curves'].add(foreign[0].as_pointer());self.assertEqual(expected,inventory())
