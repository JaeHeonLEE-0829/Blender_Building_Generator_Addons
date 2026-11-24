from copy import deepcopy
import bpy,unittest
from unittest.mock import patch
from test_asset_sources import _ids
from building_creator.blender.material_resources import clone_image
from building_creator.blender.ground_sources import clone_material
from building_creator.blender.observation import material_signature


class GroundMaterialResourcesNative(unittest.TestCase):
    def setUp(self):self.before=_ids()
    def tearDown(self):
        added=[v for key,v in _ids().items() if key not in self.before]
        if added:bpy.data.batch_remove(added)
    def source(self):
        image=bpy.data.images.new('Owned original editable ground HDR pixels',width=4,height=4,alpha=True,float_buffer=True);image.colorspace_settings.name='Non-Color';image.pixels[:]=[.12,.27,3.25,.7]*16
        image['vendor']={'future':{'weights':[1,2,3]}};image.display_aspect=(.7,1.3);image.use_view_as_render=True;image.use_fake_user=True
        material=bpy.data.materials.new('Owned original editable ground shader');material.use_nodes=True
        node=material.node_tree.nodes.new('ShaderNodeTexImage');node.image=image
        material.node_tree.links.new(node.outputs['Color'],next(n for n in material.node_tree.nodes if n.type=='BSDF_PRINCIPLED').inputs['Base Color'])
        return material,image
    def test_explicit_image_copy_preserves_HDR_custom_metadata_and_original_storage(self):
        material,image=self.source();original=list(image.pixels);before=material_signature(material,{});properties=deepcopy(image['vendor'].to_dict())
        copied=clone_image(image);self.assertIsNot(image,copied);self.assertEqual(original,list(copied.pixels));self.assertEqual('CHANNEL_PACKED',copied.alpha_mode)
        self.assertEqual(properties,copied['vendor'].to_dict());self.assertEqual(tuple(image.display_aspect),tuple(copied.display_aspect));self.assertEqual(image.use_view_as_render,copied.use_view_as_render)
        copied['vendor']['future']['weights'][0]=99;copied.pixels[0]=.9
        self.assertEqual(properties,image['vendor'].to_dict());self.assertEqual(original,list(image.pixels));self.assertTrue(image.use_fake_user);self.assertFalse(copied.use_fake_user);self.assertEqual(before,material_signature(material,{}))
    def test_copied_ground_image_interpretation_edits_are_observed_and_source_is_independent(self):
        material,image=self.source();original=material_signature(material,{});copied=clone_material(material);before=material_signature(copied,{})
        texture=next(n for n in copied.node_tree.nodes if n.type=='TEX_IMAGE');self.assertIsNot(image,texture.image)
        texture.image.alpha_mode='STRAIGHT';self.assertNotEqual(before,material_signature(copied,{}));self.assertEqual(original,material_signature(material,{}))
        # A second explicitly requested copy retains the actual edited FILE
        # interpretation, rather than reviving an obsolete source receipt.
        again=clone_image(texture.image);self.assertEqual('STRAIGHT',again.alpha_mode);self.assertEqual(list(texture.image.pixels),list(again.pixels))
    def test_image_realization_failure_removes_only_its_own_ID(self):
        _,image=self.source();before=set(_ids())
        from building_creator.blender import material_resources as native
        original=native._image_from_pixels
        def failure(*args,**kwargs):original(*args,**kwargs);raise RuntimeError('Owned copied image failure')
        with patch.object(native,'_image_from_pixels',failure),self.assertRaisesRegex(RuntimeError,'Owned copied image'):clone_image(image)
        self.assertEqual(before,set(_ids()));self.assertEqual(3.25,image.pixels[2])
    def test_portable_image_metadata_roundtrip_and_external_custom_ID_block(self):
        from building_creator.blender.material_resources import capture,realize
        material,image=self.source();source=material_signature(material,{})
        record=capture(material);self.assertEqual('1.1.0',record['version'])
        restored=realize(record);self.assertEqual(record,capture(restored))
        copied=next(n.image for n in restored.node_tree.nodes if n.type=='TEX_IMAGE')
        self.assertEqual(image['vendor'].to_dict(),copied['vendor'].to_dict());self.assertEqual(tuple(image.display_aspect),tuple(copied.display_aspect));self.assertEqual(image.use_view_as_render,copied.use_view_as_render)
        copied['vendor']['future']['weights'][0]=72;self.assertEqual(1,image['vendor']['future']['weights'][0]);self.assertEqual(source,material_signature(material,{}))
        image['native_external_reference']=material;before=set(_ids())
        with self.assertRaisesRegex(ValueError,'native ID'):capture(material)
        self.assertEqual(before,set(_ids()));self.assertIs(image['native_external_reference'],material)
