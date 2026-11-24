"""Resume verified native capture bindings without repeating scene renders."""
from pathlib import Path
import hashlib,os,unittest
import bpy
from building_creator.blender.compositor_capture import read_completed
from building_creator.blender import compositor_inputs
from building_creator.core.compositing import defaults
from building_creator.core.values import new_id
from building_creator.generators.compositing import compile_graph
from building_creator.blender.compositor_graph import build,verified
from building_creator.blender.village_runtime import inventory


class CompositingInputNative(unittest.TestCase):
    def test_actual_completed_cycles_inputs_pack_and_native_render_then_pixel_interpretation_guard(self):
        root=Path(os.environ['BC_COMPOSITOR_EVIDENCE']);source=Path(os.environ['BC_COMPLETED_CAPTURE']);manifest=source/'capture-result.json';refs,receipt,images=read_completed(source,expected_sha256=hashlib.sha256(manifest.read_bytes()).hexdigest())
        self.assertEqual(6,receipt['scene_renders']);self.assertEqual([0.,1.],receipt['transmittance_range'])
        sc=bpy.data.scenes.new('Actual captured-input render');cam=bpy.data.objects.new('Input render camera',bpy.data.cameras.new('Input render camera'));sc.collection.objects.link(cam);sc.camera=cam;sc.render.engine='BLENDER_EEVEE';sc.render.resolution_x=sc.render.resolution_y=48;sc.render.resolution_percentage=100;sc.render.compositor_precision='FULL'
        c=defaults();c.update(enabled=True,inputs=refs);c['background']['color']['ev']=1.;graph=compile_graph(new_id('look'),c);inner=build(graph);tree=bpy.data.node_groups.new('Actual captured graph','CompositorNodeTree');tree.interface.new_socket(name='Image',in_out='OUTPUT',socket_type='NodeSocketColor');node=tree.nodes.new('CompositorNodeGroup');node.node_tree=inner
        for role,ref in refs.items():
            if role in node.inputs:tree.links.new(compositor_inputs.socket(tree,ref),node.inputs[role])
        out=tree.nodes.new('NodeGroupOutput');tree.links.new(node.outputs['Image'],out.inputs['Image']);sc.compositing_node_group=tree;sc.use_nodes=True;sc.render.image_settings.file_format='OPEN_EXR';sc.render.image_settings.color_depth='32';sc.render.filepath=str(root/'actual-separated-color.exr');bpy.ops.render.render(write_still=True,scene=sc.name)
        rendered=bpy.data.images.load(sc.render.filepath,check_existing=False);pixels=list(rendered.pixels);self.assertTrue(pixels);self.assertGreater(max(pixels),1.);verified(inner,graph)
        image=compositor_inputs.resolve(refs['FULL']);image.alpha_mode='STRAIGHT'
        with self.assertRaisesRegex(ValueError,'수정'):compositor_inputs.verify(image,refs['FULL'])
        image.alpha_mode='PREMUL';compositor_inputs.verify(image,refs['FULL'])
        before=inventory()
        with self.assertRaisesRegex(ValueError,'바이트'):compositor_inputs.load(source/receipt['passes']['FULL']['file'],expected_sha256='0'*64,size=receipt['size'])
        self.assertEqual(before,inventory())

    def test_exact_multilayer_pass_is_required_and_failed_bind_leaves_no_node(self):
        source=Path(os.environ['BC_COMPLETED_CAPTURE']);manifest=source/'capture-result.json';refs,receipt,images=read_completed(source,expected_sha256=hashlib.sha256(manifest.read_bytes()).hexdigest());tree=bpy.data.node_groups.new('Pass refusal','CompositorNodeTree')
        try:
            with self.assertRaisesRegex(ValueError,'패스'):compositor_inputs.socket(tree,{**refs['FULL'],'channel':'MISSING_EXPLICIT_PASS'})
            self.assertEqual(0,len(tree.nodes))
        finally:
            bpy.data.node_groups.remove(tree)
            for image in images:
                if image.users==0:bpy.data.images.remove(image)
