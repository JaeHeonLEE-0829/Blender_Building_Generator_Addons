"""Unpublished native graph tests, not completed SceneLook/UI acceptance."""
from pathlib import Path
import unittest
import bpy

from test_compositing import ready
from building_creator.core.compositing import PRESETS,preset,recompose
from building_creator.core.values import new_id
from building_creator.generators.compositing import compile_graph
from building_creator.blender.compositor_graph import build,verified
from building_creator.blender.village_runtime import inventory


class CompositingGraphNative(unittest.TestCase):
    def test_all_five_presets_have_real_supported_nodes_and_fresh_native_verification(self):
        before=inventory();groups=[]
        try:
            for name in PRESETS:
                graph=compile_graph(new_id('look'),ready(preset(name)));group=build(graph);groups.append(group);verified(group,graph)
                self.assertEqual(len(graph['nodes']),len(group.nodes));self.assertEqual(len(graph['links']),len(group.links))
        finally:
            for group in groups:bpy.data.node_groups.remove(group)
        self.assertEqual(before,inventory())

    def test_silent_input_edit_is_detected_and_failed_build_leaves_no_ids(self):
        c=ready();c['background']['color']['ev']=1.;graph=compile_graph(new_id('look'),c);group=build(graph)
        try:
            n=next(n for n in group.nodes if n.bl_idname=='CompositorNodeExposure');n.inputs['Exposure'].default_value=1.1
            with self.assertRaisesRegex(ValueError,'계획과 다릅니다'):verified(group,graph)
        finally:bpy.data.node_groups.remove(group)
        before=inventory();graph['links'].append([graph['nodes'][0]['node_id'],'MISSING_SOURCE_PORT',graph['nodes'][-1]['node_id'],'Image'])
        with self.assertRaisesRegex(ValueError,'소켓'):build(graph)
        self.assertEqual(before,inventory())

    def test_actual_linear_hdr_residual_render(self):
        import os
        c=ready();c['background']['color']['ev']=1.;graph=compile_graph(new_id('look'),c);inner=build(graph);sc=bpy.data.scenes.new('Compositing foundation synthetic pixels');root=bpy.data.node_groups.new('Synthetic compositor render','CompositorNodeTree');root.interface.new_socket(name='Image',in_out='OUTPUT',socket_type='NodeSocketColor')
        sc.compositing_node_group=root;sc.use_nodes=True;node=root.nodes.new('CompositorNodeGroup');node.node_tree=inner
        for k,v in {'FULL':[1.2,.3,.1,1.],'BACKGROUND':[.2,.2,.2,1.],'TRANSMITTANCE':[.5,.5,.5,1.]}.items():node.inputs[k].default_value=v
        out=root.nodes.new('NodeGroupOutput');root.links.new(node.outputs['Image'],out.inputs['Image'])
        cam=bpy.data.objects.new('Synthetic pixel camera',bpy.data.cameras.new('Synthetic pixel camera'));sc.collection.objects.link(cam);sc.camera=cam;sc.render.engine='BLENDER_EEVEE';sc.render.resolution_x=16;sc.render.resolution_y=16;sc.render.resolution_percentage=100;sc.render.image_settings.file_format='OPEN_EXR';sc.render.image_settings.color_mode='RGBA';sc.render.image_settings.color_depth='32';sc.render.image_settings.exr_codec='ZIP'
        path=Path(os.environ['BC_COMPOSITOR_EVIDENCE'])/'linear-residual.exr';sc.render.filepath=str(path);bpy.ops.render.render(write_still=True,scene=sc.name)
        image=bpy.data.images.load(str(path),check_existing=False);pixel=list(image.pixels[:4]);expected=recompose([.2,.2,.2,1.],[.4,.4,.4,1.],[1.2,.3,.1,1.],[.5,.5,.5])
        for actual,wanted in zip(pixel,expected):self.assertAlmostEqual(wanted,actual,places=5)
        self.assertGreater(pixel[0],1.);verified(inner,graph)
