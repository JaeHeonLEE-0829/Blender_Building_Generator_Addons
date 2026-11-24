from pathlib import Path
import sys, unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src'))
import bpy
from building_creator.core.scene_look import SceneLookDocument
from building_creator.core.contracts.generation import PlanDiffService
from building_creator.application.services.transaction import BuildingTransaction, TransactionFailure
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.blender.adapters.scene_look import SceneLookAdapter, load_look, world_facts


class LookTests(unittest.TestCase):
    def setUp(self):
        self.scene=bpy.data.scenes.new('Look integration');bpy.context.window.scene=self.scene
        self.world=bpy.data.worlds.new('User original');self.world.use_nodes=True;self.scene.world=self.world
        self.facts=world_facts(self.world)
    def apply(self,doc,adapter=None):
        old=load_look(self.scene);before=old.plan() if old else None;plan=doc.plan()
        diagnostics=Diagnostics()
        return BuildingTransaction(adapter or SceneLookAdapter(self.scene),diagnostics).execute(
            doc,before,plan,PlanDiffService().diff(before,plan),diagnostics.operation())
    def test_day_night_and_release_preserve_original(self):
        doc=SceneLookDocument();self.apply(doc)
        from building_creator.validation.reconciliation import reconcile
        self.assertEqual([],reconcile(doc.plan(),SceneLookAdapter(self.scene).bindings(doc.building_id)))
        self.assertIsNot(self.world,self.scene.world)
        self.assertEqual(self.facts,world_facts(self.world))
        self.apply(doc.preset('NIGHT'))
        self.assertEqual(.045,load_look(self.scene).data['lighting']['strength'])
        self.apply(load_look(self.scene).edited(lambda d:d.update(active=False)))
        self.assertEqual(self.world,self.scene.world)
        self.assertFalse(any(o.get('bc_scene_look_id') for o in self.scene.objects))
    def test_external_world_edit_blocks_release(self):
        doc=SceneLookDocument();self.apply(doc)
        bg=next(n for n in self.scene.world.node_tree.nodes if n.type=='BACKGROUND')
        bg.inputs['Strength'].default_value=3
        before=world_facts(self.scene.world)
        with self.assertRaises(TransactionFailure):self.apply(doc.edited(lambda d:d.update(active=False)))
        self.assertEqual(before,world_facts(self.scene.world))
    def test_failure_restores_world_reference_and_nodes(self):
        class Failing(SceneLookAdapter):
            def persist(self,*args):
                super().persist(*args);raise RuntimeError('injected')
        with self.assertRaises(TransactionFailure) as exc:self.apply(SceneLookDocument(),Failing(self.scene))
        self.assertTrue(exc.exception.receipt['rollback']['succeeded'])
        self.assertEqual(self.world,self.scene.world)
        self.assertEqual(self.facts,world_facts(self.world))
    def test_background_compositing_is_not_silently_full_frame(self):
        doc=SceneLookDocument().edited(lambda d:d['compositing'].update(enabled=True))
        with self.assertRaisesRegex(ValueError,'분리 입력'):self.apply(doc)
        self.assertEqual(self.world,self.scene.world)


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(LookTests))
    if not result.wasSuccessful():raise SystemExit(1)
