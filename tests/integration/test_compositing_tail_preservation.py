"""Native user-tail state, curve edits and saved ID bindings."""
import json,os
import importlib.util
from pathlib import Path
import bpy
from test_compositing_transaction import CompositingTransactionNative
from building_creator.blender.compositor_resource import tree_facts,CompositorResource,flags
from building_creator.blender.adapters.scene_look import SceneLookAdapter,DOCUMENT,load_look
from building_creator.blender import compositor_runtime as flow
from building_creator.application.services.transaction import TransactionFailure
from building_creator.validation.reconciliation import reconcile


class CompositorTailPreservationNative(CompositingTransactionNative):
    def test_legacy_unobserved_curve_is_blocked_without_adopting_it(self):
        curve=self.original.nodes.new('CompositorNodeCurveRGB');self.apply(self.doc);root=self.scene.compositing_node_group
        from building_creator.blender.compositor_resource import REFERENCES,REFERENCE_PATHS
        del root[REFERENCES];del root[REFERENCE_PATHS];root['bc_compositor_observation_version']=2
        path=Path(os.environ['BC_LEGACY_COMPOSITOR_RESOURCE']);spec=importlib.util.spec_from_file_location('legacy_compositor_resource',path);legacy=importlib.util.module_from_spec(spec);spec.loader.exec_module(legacy)
        from building_creator.core.values import digest
        root['bc_look_realized']=digest({'tree':legacy.tree_facts(root),'flags':flags(self.scene)});before=CompositorResource(self.scene).signature();resource=CompositorResource(self.scene);resource.owner=self.doc.building_id
        with self.assertRaisesRegex(ValueError,'커브'):resource.protect(root)
        self.assertEqual(before,resource.signature())

    def test_user_socket_name_and_node_annotation_edits_are_preserved(self):
        self.apply(self.doc);root=self.scene.compositing_node_group;resource=CompositorResource(self.scene);resource.owner=self.doc.building_id;socket=next(item for item in root.interface.items_tree if item.item_type=='SOCKET');socket.name='User edited output'
        with self.assertRaises(ValueError):resource.protect(root)
        self.assertEqual('User edited output',socket.name)

    def test_disabled_render_tail_is_retained_without_activation(self):
        self.scene.render.use_compositing=False;before=tree_facts(self.original,identity=True);saved=flags(self.scene);glare=self.original.nodes.new('CompositorNodeGlare');out=next(n for n in self.original.nodes if n.type=='GROUP_OUTPUT');self.original.links.new(glare.outputs['Image'],out.inputs['Image']);before=tree_facts(self.original,identity=True)
        self.assertFalse(flow.external_glow(self.scene));self.apply(self.doc);self.assertEqual(before,tree_facts(self.original,identity=True));self.assertFalse(any(n.type=='GLARE' for n in self.scene.compositing_node_group.nodes));self.assertIs(self.scene['bc_compositor_original'],self.original)
        self.apply(self.doc.composite({'enabled':False},lighting_active=False));self.assertIs(self.original,self.scene.compositing_node_group);self.assertEqual(saved,flags(self.scene))

    def test_legacy_use_nodes_false_still_preserves_native_active_tail(self):
        self.scene.use_nodes=False;self.scene.render.use_compositing=True;self.apply(self.doc)
        self.assertTrue(any(n.bl_idname=='CompositorNodeExposure' and n.label=='User post processing' for n in self.scene.compositing_node_group.nodes))

    def test_curve_point_edit_is_detected_and_never_overwritten(self):
        curve=self.original.nodes.new('CompositorNodeCurveRGB');exposure=next(n for n in self.original.nodes if n.bl_idname=='CompositorNodeExposure');out=next(n for n in self.original.nodes if n.type=='GROUP_OUTPUT');self.original.links.new(exposure.outputs['Image'],curve.inputs['Image']);self.original.links.new(curve.outputs['Image'],out.inputs['Image']);self.apply(self.doc)
        current=self.scene.compositing_node_group;copy=current.nodes[curve.name];before=CompositorResource(self.scene).signature();copy.mapping.curves[3].points.new(.5,.8);copy.mapping.update();after=CompositorResource(self.scene).signature();self.assertNotEqual(before,after);raw=self.scene[DOCUMENT]
        with self.assertRaises(TransactionFailure):self.apply(self.doc.composite({'background':{'color':{'ev':.5}}},lighting_active=False))
        self.assertEqual(after,CompositorResource(self.scene).signature());self.assertEqual(raw,self.scene[DOCUMENT])

    def test_same_name_equal_pixels_image_replacement_is_an_id_edit(self):
        image=bpy.data.images.new('Original user image',width=4,height=4);image['future']={'label':'retained'};node=self.original.nodes.new('CompositorNodeImage');node.image=image;reference=bpy.data.objects.new('User referenced object',None);node['future_ref']=reference;self.apply(self.doc)
        current=self.scene.compositing_node_group;resource=CompositorResource(self.scene);resource.owner=self.doc.building_id;resource.protect(current);original_name=image.name;image.name='Preserved renamed original';resource.protect(current);replacement=image.copy();replacement.name=original_name;current.nodes[node.name].image=replacement
        with self.assertRaisesRegex(ValueError,'ID'):resource.protect(current)
        self.assertIs(current.nodes[node.name]['future_ref'],reference);self.assertEqual('retained',image['future']['label'])

    def test_native_references_save_with_exact_raw_plan_and_pointer_bindings(self):
        reference=bpy.data.objects.new('Opaque extension owner',None);self.original['future_ref']={'owner':reference};self.apply(self.doc);root=Path(os.environ['BC_COMPOSITOR_EVIDENCE']);path=root/'native-refs.blend';bpy.ops.wm.save_as_mainfile(filepath=str(path));self.assertFalse(reconcile(self.doc.plan(),SceneLookAdapter(self.scene).bindings(self.doc.building_id)));self.assertEqual(3,self.scene.compositing_node_group['bc_compositor_observation_version'])
        (root/'native-refs-expected.json').write_text(json.dumps({'file':str(path),'scene':self.scene.name,'raw':self.doc.dumps(),'plan_hash':self.doc.plan().hash,'extension_reference_name':reference.name_full}),encoding='utf8')
