"""Real Blender plan publication for grouping independent and shared fences."""
from pathlib import Path
import sys,time,unittest
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests/unit'),str(ROOT/'tests/integration')]
import bpy,building_creator
from building_creator.blender import runtime
from building_creator.blender.adapters.environment import EnvironmentAdapter,load_environment,load_environment_plan
from building_creator.blender.village_runtime import commit_steps,inventory
from building_creator.application.commands.village import group_existing
from building_creator.application.services.environment import EnvironmentService
from building_creator.validation.reconciliation import reconcile
from test_village_group_facilities import ungroup

def drain(steps):
    while True:
        try:
            if next(steps)=='WAIT':time.sleep(.001)
        except StopIteration as done:return done.value

class NativeFenceGrouping(unittest.TestCase):
    @classmethod
    def setUpClass(cls):building_creator.register()
    @classmethod
    def tearDownClass(cls):building_creator.unregister()
    def setUp(self):
        self.original=bpy.context.window.scene
        self.scene=bpy.data.scenes.new('Fence grouping private test')
        bpy.context.window.scene=self.scene
    def tearDown(self):
        bpy.context.window.scene=self.original
        for obj in list(self.scene.objects):bpy.data.objects.remove(obj,do_unlink=True)
        bpy.data.scenes.remove(self.scene)
    def check(self,env,city):
        env=ungroup(env)
        with runtime.MutationGuard():drain(EnvironmentService(EnvironmentAdapter(self.scene),runtime.diagnostics()).execute_steps(None,env))
        self.scene.view_layers[0].update()
        old_plan=load_environment_plan(self.scene)
        ids={e.component_id for e in old_plan.components if e.component['semantic'].startswith('fence:')}
        before_shapes={o['bc_environment_component']:[tuple(o.matrix_world@v.co) for v in o.data.vertices] for o in self.scene.objects if o.get('bc_environment_component') in ids}
        self.assertTrue(before_shapes)
        desired,town,owner=group_existing(env,city,'담장 시험',pivot=[7.25,-3.5,1.25])
        before=inventory();raw=self.scene['bc_environment_document'];plan=self.scene['bc_environment_plan']
        def fault(phase):
            if phase=='PRECOMMIT':raise RuntimeError('injected')
        with self.assertRaisesRegex(RuntimeError,'injected'):
            with runtime.MutationGuard():drain(commit_steps(self.scene,env,desired,None,town,fault=fault))
        self.assertEqual(raw,self.scene['bc_environment_document']);self.assertEqual(plan,self.scene['bc_environment_plan']);self.assertEqual(before,inventory())
        with runtime.MutationGuard():drain(commit_steps(self.scene,env,desired,None,town))
        self.scene.view_layers[0].update()
        self.assertEqual(desired.hash,load_environment(self.scene).hash)
        self.assertEqual([],reconcile(load_environment_plan(self.scene),EnvironmentAdapter(self.scene).bindings(desired.building_id)))
        actual={o['bc_environment_component']:[tuple(o.matrix_world@v.co) for v in o.data.vertices] for o in self.scene.objects if o.get('bc_environment_component') in ids}
        self.assertEqual(set(before_shapes),set(actual))
        for cid,vertices in before_shapes.items():
            self.assertEqual(len(vertices),len(actual[cid]))
            for a,b in zip(vertices,actual[cid]):
                for x,y in zip(a,b):self.assertAlmostEqual(x,y,places=4)
    def test_independent_gate(self):
        from test_fences import fixture,create
        env,city,pid,sid=fixture();result=create(env,city,pid,sid);self.assertFalse(result['blocked'],result['report']);self.check(result['environment'],city)
    def test_two_shared_fences(self):
        from test_shared_fences import fixture,create
        env,city,ids=fixture()
        for index in (0,1):
            result=create(env,city,ids,index);self.assertFalse(result['blocked'],result['report']);env=result['environment']
        self.check(env,city)
