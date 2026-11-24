"""Native scene-owned utility grouping and rollback using existing authority."""
from pathlib import Path
import sys,time,unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests/unit'),str(ROOT/'tests/integration')]
import bpy,building_creator
from building_creator.blender import runtime
from building_creator.blender.adapters.environment import EnvironmentAdapter,load_environment,load_environment_plan
from building_creator.blender.village_runtime import commit_steps,inventory
from building_creator.application.commands.village import group_existing
from building_creator.application.services.environment import EnvironmentService
from building_creator.validation.reconciliation import reconcile
from test_village_group_utility import scene_with_wires

def drain(steps):
    while True:
        try:
            if next(steps)=='WAIT':time.sleep(.001)
        except StopIteration as done:return done.value

class NativeUtilityGrouping(unittest.TestCase):
    @classmethod
    def setUpClass(cls):building_creator.register()
    @classmethod
    def tearDownClass(cls):building_creator.unregister()
    def setUp(self):
        self.original=bpy.context.window.scene;self.scene=bpy.data.scenes.new('Wire grouping private test');bpy.context.window.scene=self.scene
    def tearDown(self):
        bpy.context.window.scene=self.original
        for obj in list(self.scene.objects):bpy.data.objects.remove(obj,do_unlink=True)
        bpy.data.scenes.remove(self.scene)
    def test_real_wires_and_failed_persist_restore(self):
        env,city,poles=scene_with_wires()
        with runtime.MutationGuard():drain(EnvironmentService(EnvironmentAdapter(self.scene),runtime.diagnostics()).execute_steps(None,env))
        self.scene.view_layers[0].update()
        def curves():
            return {o['bc_environment_component']:[tuple(o.matrix_world@p.co.to_3d()) for p in o.data.splines[0].points]
                    for o in self.scene.objects if o.type=='CURVE' and o.get('bc_environment_id')==env.building_id}
        old_curves=curves();self.assertEqual(8,len(old_curves))
        desired,town,owner=group_existing(env,city,'전선 마을',pivot=[7.25,-3.5,1.25])
        before=inventory();raw=self.scene['bc_environment_document'];plan=self.scene['bc_environment_plan'];persist=EnvironmentAdapter.persist
        def fail(adapter,*args):
            persist(adapter,*args);raise RuntimeError('injected utility persist')
        with patch.object(EnvironmentAdapter,'persist',fail),self.assertRaisesRegex(Exception,'injected utility persist'):
            with runtime.MutationGuard():drain(commit_steps(self.scene,env,desired,None,town))
        self.assertEqual(raw,self.scene['bc_environment_document']);self.assertEqual(plan,self.scene['bc_environment_plan']);self.assertEqual(before,inventory())
        with runtime.MutationGuard():drain(commit_steps(self.scene,env,desired,None,town))
        self.scene.view_layers[0].update();self.assertEqual(desired.hash,load_environment(self.scene).hash)
        self.assertEqual([],reconcile(load_environment_plan(self.scene),EnvironmentAdapter(self.scene).bindings(env.building_id)))
        now=curves();self.assertEqual(set(old_curves),set(now))
        for cid,points in old_curves.items():
            self.assertEqual(len(points),len(now[cid]))
            for a,b in zip(points,now[cid]):
                for x,y in zip(a,b):self.assertAlmostEqual(x,y,places=4)
