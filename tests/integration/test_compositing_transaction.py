"""SceneLook compositor transaction ownership, rollback and native binding."""
from pathlib import Path
import hashlib,json,os,unittest
import bpy

from building_creator.core.scene_look import SceneLookDocument
from building_creator.core.compositing import defaults
from building_creator.core.contracts.generation import PlanDiffService
from building_creator.application.services.transaction import BuildingTransaction,TransactionFailure
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.blender.compositor_capture import read_completed
from building_creator.blender.compositor_resource import tree_facts,flags
from building_creator.blender.adapters.scene_look import SceneLookAdapter,load_look,world_facts,DOCUMENT
from building_creator.blender.village_runtime import inventory
from building_creator.validation.reconciliation import reconcile


class CompositingTransactionNative(unittest.TestCase):
    def setUp(self):
        source=Path(os.environ['BC_COMPLETED_CAPTURE']);manifest=source/'capture-result.json';self.refs,self.receipt,self.images=read_completed(source,expected_sha256=hashlib.sha256(manifest.read_bytes()).hexdigest())
        self.scene=bpy.data.scenes.new('Compositor transaction');bpy.context.window.scene=self.scene
        self.world=bpy.data.worlds.new('User unchanged World');self.world.use_nodes=True;self.scene.world=self.world
        self.original=bpy.data.node_groups.new('User compositor with tail','CompositorNodeTree');self.original.interface.new_socket(name='Image',in_out='OUTPUT',socket_type='NodeSocketColor');rl=self.original.nodes.new('CompositorNodeRLayers');rl.scene=self.scene;rl.layer=self.receipt['layer'];exposure=self.original.nodes.new('CompositorNodeExposure');exposure.label='User post processing';exposure.inputs['Exposure'].default_value=.25;out=self.original.nodes.new('NodeGroupOutput');self.original.links.new(rl.outputs['Image'],exposure.inputs['Image']);self.original.links.new(exposure.outputs['Image'],out.inputs['Image']);self.original['future']={'nested':{'numbers':[2,3],'switch':True,'text':'retained'}};self.scene.compositing_node_group=self.original;self.scene.use_nodes=False
        c=defaults();c.update(enabled=True,inputs=self.refs);c['background']['color']['ev']=1.;self.doc=SceneLookDocument().composite(c,lighting_active=False)

    def apply(self,doc,adapter=None,cancelled=lambda:False):
        before=load_look(self.scene);previous=before.plan() if before else None;plan=doc.plan();d=Diagnostics()
        return BuildingTransaction(adapter or SceneLookAdapter(self.scene),d).execute(doc,previous,plan,PlanDiffService().diff(previous,plan),d.operation(),cancelled)

    def test_apply_update_restore_copies_original_tail_without_touching_world_and_lighting(self):
        original=tree_facts(self.original,identity=True);world=world_facts(self.world,2);previous_flags=flags(self.scene);self.apply(self.doc)
        self.assertEqual(original,tree_facts(self.original,identity=True));self.assertEqual(world,world_facts(self.world,2));self.assertIs(self.world,self.scene.world);self.assertEqual([],list(self.scene.objects));self.assertFalse(reconcile(self.doc.plan(),SceneLookAdapter(self.scene).bindings(self.doc.building_id)))
        first=self.scene.compositing_node_group;self.assertIsNot(first,self.original);self.assertEqual(.25,next(n for n in first.nodes if n.bl_idname=='CompositorNodeExposure').inputs['Exposure'].default_value)
        updated=self.doc.composite({'background':{'color':{'ev':.5}}},lighting_active=False);self.apply(updated);self.assertFalse(reconcile(updated.plan(),SceneLookAdapter(self.scene).bindings(updated.building_id)));self.assertEqual(original,tree_facts(self.original,identity=True));self.assertEqual(self.doc.building_id,updated.building_id)
        off=updated.composite({'enabled':False},lighting_active=False);self.apply(off);self.assertIs(self.original,self.scene.compositing_node_group);self.assertEqual(previous_flags,flags(self.scene));self.assertEqual(original,tree_facts(self.original,identity=True));self.assertFalse(any(k.startswith('bc_compositor_original') for k in self.scene.keys()))

    def test_persistence_failure_restores_exact_raw_native_ids_and_compositor(self):
        class Fail(SceneLookAdapter):
            def persist(self,*args):super().persist(*args);raise RuntimeError('injected compositor publication')
        before=inventory();signature=SceneLookAdapter(self.scene).snapshot_signature(self.doc.building_id)
        with self.assertRaises(TransactionFailure) as failure:self.apply(self.doc,Fail(self.scene))
        self.assertTrue(failure.exception.receipt['rollback']['succeeded']);self.assertEqual(before,inventory());self.assertEqual(signature,SceneLookAdapter(self.scene).snapshot_signature(self.doc.building_id));self.assertNotIn(DOCUMENT,self.scene)

    def test_cancel_after_actual_graph_publication_restores_all_native_ids(self):
        class Mutated(SceneLookAdapter):
            changed=False
            def apply(self,*args):super().apply(*args);self.changed=True
        adapter=Mutated(self.scene);before=inventory();signature=adapter.snapshot_signature(self.doc.building_id)
        with self.assertRaises(TransactionFailure) as failure:self.apply(self.doc,adapter,lambda:adapter.changed)
        self.assertEqual('CANCELLED',failure.exception.receipt['outcome']);self.assertTrue(failure.exception.receipt['rollback']['succeeded']);self.assertEqual(before,inventory());self.assertEqual(signature,SceneLookAdapter(self.scene).snapshot_signature(self.doc.building_id))

    def test_direct_node_edit_blocks_update_and_is_preserved(self):
        self.apply(self.doc);root=self.scene.compositing_node_group;inner=next(n.node_tree for n in root.nodes if n.get('bc_compositor_effect'));next(n for n in inner.nodes if n.bl_idname=='CompositorNodeExposure').inputs['Exposure'].default_value=1.125;edited=tree_facts(root,identity=True);raw=self.scene[DOCUMENT];before=inventory()
        with self.assertRaises(TransactionFailure):self.apply(self.doc.composite({'background':{'color':{'ev':2.}}},lighting_active=False))
        self.assertEqual(raw,self.scene[DOCUMENT]);self.assertEqual(edited,tree_facts(root,identity=True));self.assertEqual(before,inventory())

    def test_save_packed_compositor_and_original_references_for_fresh_reopen(self):
        self.apply(self.doc);root=Path(os.environ['BC_COMPOSITOR_EVIDENCE']);path=root/'compositor-transaction.blend';(root/'before-save-facts.json').write_text(json.dumps(tree_facts(self.scene.compositing_node_group)),encoding='utf8');bpy.ops.wm.save_as_mainfile(filepath=str(path));(root/'reopen-expected.json').write_text(json.dumps({'scene':self.scene.name_full,'raw':self.doc.dumps(),'plan_hash':self.doc.plan().hash,'original_nodes':len(self.original.nodes),'world':world_facts(self.world,2)}),encoding='utf8')
