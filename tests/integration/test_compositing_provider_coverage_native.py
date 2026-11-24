"""Actual provider foreign-surface coverage adapter, in a private process."""
from unittest.mock import patch
import unittest
import bpy

from test_asset_sources import _ids
from test_compositing_materials_native import nested_material
from building_creator.blender import material_resources
from building_creator.blender.compositor_materials import port
from building_creator.blender.compositor_provider_coverage import opaque_volume_sources


class ProviderCoverageNative(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bpy.ops.preferences.addon_enable(module='bl_ext.user_default.my_anime_vfx')
        from bl_ext.user_default.my_anime_vfx.core import glare_volume
        cls.provider=glare_volume
    def setUp(self):self.before=_ids()
    def tearDown(self):
        added=[value for key,value in _ids().items() if key not in self.before]
        if added:bpy.data.batch_remove(added)
    def entry(self):return {'materials':[],'trees':[],'shader_pairs':[]}
    def final_coverage(self,mat):
        out=next(n for n in mat.node_tree.nodes if n.type=='OUTPUT_MATERIAL' and n.is_active_output)
        mix=port(out,'Surface').links[0].from_node;self.assertEqual('MIX_SHADER',mix.type)
        self.assertEqual('BSDF_TRANSPARENT',mix.inputs[1].links[0].from_node.type)
        self.assertEqual('HOLDOUT',mix.inputs[2].links[0].from_node.type)
        from building_creator.blender.compositor_materials import _Surface
        return _Surface(mat).scalar(mix.inputs[0])

    def test_actual_provider_opaque_group_and_plain_closure_coverage_match(self):
        mat,_,_=nested_material();before=material_resources.capture(mat);old=self.provider._shader_copy;entry=self.entry()
        with opaque_volume_sources([mat]) as proof:actual=self.provider._shader_copy(mat,entry,False,False)
        self.assertIs(self.provider._shader_copy,old);self.assertEqual(1,len(proof));self.assertEqual(before['sha256'],proof[0]['material_resource_sha256'])
        plain=bpy.data.materials.new('Native provider reference opaque');plain.use_nodes=True
        reference=old(plain,self.entry(),False,False)
        self.assertEqual(1.,self.final_coverage(actual));self.assertEqual(self.final_coverage(reference),self.final_coverage(actual))
        self.assertEqual(before,material_resources.capture(mat));self.assertIn(entry['materials'][0],bpy.data.materials.values())
        self.assertTrue(all(value.get(self.provider.TAG) for value in entry['materials']))

    def test_alpha_and_volume_are_blocked_before_proxy_allocation(self):
        mat,group,_=nested_material();old=self.provider._shader_copy
        for alpha in (.5,.99999994):
            group.inputs['Alpha'].default_value=alpha;record=material_resources.capture(mat);before=set(_ids());entry=self.entry()
            with self.assertRaisesRegex(ValueError,'Alpha'):
                with opaque_volume_sources([mat]):self.provider._shader_copy(mat,entry,False,False)
            self.assertIs(self.provider._shader_copy,old);self.assertEqual(before,set(_ids()));self.assertFalse(entry['materials']);self.assertEqual(record,material_resources.capture(mat))
        group.inputs['Alpha'].default_value=1.;vol=mat.node_tree.nodes.new('ShaderNodeVolumePrincipled');out=next(n for n in mat.node_tree.nodes if n.type=='OUTPUT_MATERIAL');mat.node_tree.links.new(vol.outputs[0],port(out,'Volume'))
        before=set(_ids())
        with self.assertRaisesRegex(ValueError,'볼륨'):
            with opaque_volume_sources([mat]):self.provider._shader_copy(mat,self.entry(),False,True)
        self.assertEqual(before,set(_ids()));self.assertIs(self.provider._shader_copy,old)

    def test_actual_volume_target_is_delegated_without_opaque_substitution(self):
        mat,_,_=nested_material();old=self.provider._shader_copy;before=material_resources.capture(mat);calls=[]
        def native(original,entry,keep_volume,mask_only):
            calls.append((original,keep_volume,mask_only));return old(original,entry,keep_volume,mask_only)
        with patch.object(self.provider,'_shader_copy',native):
            with opaque_volume_sources([mat]) as proof:result=self.provider._shader_copy(mat,self.entry(),True,False)
            self.assertIs(self.provider._shader_copy,native)
        self.assertEqual([(mat,True,False)],calls);self.assertEqual([],proof)
        self.assertEqual(before,material_resources.capture(mat));self.assertTrue(any(n.type=='GROUP' for n in result.node_tree.nodes))

    def test_native_failure_restores_function_and_tracks_exact_new_proxy(self):
        mat,_,_=nested_material();before=material_resources.capture(mat);ids=set(_ids());entry=self.entry()
        def fail(original,entry,keep_volume,mask_only):raise RuntimeError('Injected actual provider copy failure')
        with patch.object(self.provider,'_shader_copy',fail):
            with self.assertRaisesRegex(RuntimeError,'Injected'):
                with opaque_volume_sources([mat]):self.provider._shader_copy(mat,entry,False,False)
            self.assertIs(self.provider._shader_copy,fail)
        self.assertEqual(before,material_resources.capture(mat));self.assertEqual(1,len(entry['materials']))
        self.assertEqual({entry['materials'][0].as_pointer()},set(_ids())-ids)
        bpy.data.batch_remove(entry['materials']);self.assertEqual(ids,set(_ids()))
