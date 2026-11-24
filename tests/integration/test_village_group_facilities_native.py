"""Focused native transaction checks for grouping scene-owned facilities."""
from pathlib import Path
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'src'), str(ROOT/'tests/unit')]
import bpy
import building_creator
from building_creator.blender import runtime
from building_creator.blender.adapters.environment import EnvironmentAdapter,load_environment,load_environment_plan
from building_creator.blender.village_runtime import commit_steps,inventory
from building_creator.application.services.environment import EnvironmentService
from building_creator.application.commands.village import group_existing
from building_creator.validation.reconciliation import reconcile
from test_village_group_facilities import scene_with_facility


def drain(steps):
    while True:
        try:
            if next(steps)=='WAIT': time.sleep(.001)
        except StopIteration as done: return done.value


class NativeFacilityGrouping(unittest.TestCase):
    @classmethod
    def setUpClass(cls): building_creator.register()

    @classmethod
    def tearDownClass(cls): building_creator.unregister()

    def setUp(self):
        self.original=bpy.context.window.scene
        self.scene=bpy.data.scenes.new('Facility grouping test')
        bpy.context.window.scene=self.scene
        self.env,self.city,self.fid=scene_with_facility()
        with runtime.MutationGuard():
            drain(EnvironmentService(EnvironmentAdapter(self.scene),runtime.diagnostics()).execute_steps(None,self.env))

    def tearDown(self):
        bpy.context.window.scene=self.original
        for obj in list(self.scene.objects): bpy.data.objects.remove(obj,do_unlink=True)
        bpy.data.scenes.remove(self.scene)

    def test_native_group_and_precommit_failure_restore(self):
        from building_creator.blender.village_runtime import verify_capture
        old_plan=load_environment_plan(self.scene)
        component=next(entry.component_id for entry in old_plan.components if entry.component['semantic']=='facility:'+self.fid)
        obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==component)
        verify_capture(self.scene,self.env,self.city)
        saved=obj.location.copy()
        try:
            obj.location.x+=.1
            self.scene.view_layers[0].update()
            with self.assertRaisesRegex(ValueError,'직접 수정'):
                verify_capture(self.scene,self.env,self.city)
        finally:
            obj.location=saved
            self.scene.view_layers[0].update()
        new,city,owner=group_existing(self.env,self.city,'시설 마을',pivot=[7.25,-3.5,1.25])
        before=inventory(); raw=self.scene['bc_environment_document']; plan=self.scene['bc_environment_plan']
        def fail(phase):
            if phase=='PRECOMMIT': raise RuntimeError('injected')
        with self.assertRaisesRegex(RuntimeError,'injected'):
            with runtime.MutationGuard(): drain(commit_steps(self.scene,self.env,new,None,city,fault=fail))
        self.assertEqual(raw,self.scene['bc_environment_document'])
        self.assertEqual(plan,self.scene['bc_environment_plan'])
        self.assertEqual(before,inventory())
        with runtime.MutationGuard(): drain(commit_steps(self.scene,self.env,new,None,city))
        self.assertEqual(owner,load_environment(self.scene).data['facilities'][self.fid]['owner_id'])
        self.assertEqual([],reconcile(load_environment_plan(self.scene),EnvironmentAdapter(self.scene).bindings(new.building_id)))


if __name__=='__main__': unittest.main()
