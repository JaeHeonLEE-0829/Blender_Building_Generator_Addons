"""Focused native observation and captured output-color contracts."""
from copy import deepcopy
import unittest
import bpy
from bpy.props import FloatProperty
from building_creator.blender import compositor_output as output
from building_creator.blender.observation import semantic_values
from building_creator.core.scene_look import SceneLookDocument
from building_creator.core.values import new_id


class OutputSceneTests(unittest.TestCase):
    def setUp(self):
        self.scenes=[];self.groups=[];self.props=[]
        self.scene=self.new_scene()

    def new_scene(self):
        scene=bpy.data.scenes.new('Explicit output contract test');self.scenes.append(scene);return scene

    def tearDown(self):
        for name in self.props:
            if hasattr(bpy.types.Scene,name):delattr(bpy.types.Scene,name)
        for scene in reversed(self.scenes):bpy.data.scenes.remove(scene)
        for group in self.groups:
            if not group.users:bpy.data.node_groups.remove(group)

    def observe(self,version=3):return output.facts(self.scene,lambda native:[native.bl_rna.identifier,native.name_full],version=version)

    def add_property(self,name,**kwargs):
        self.assertFalse(hasattr(bpy.types.Scene,name));setattr(bpy.types.Scene,name,FloatProperty(**kwargs));self.props.append(name)

    def test_optional_default_registration_is_observational_and_portable(self):
        document=SceneLookDocument();raw=document.dumps();plan=document.plan().hash;before=self.observe();custom=dict(self.scene.items())
        self.add_property('bc_output_contract_optional',default=3.5)
        self.assertFalse(self.scene.is_property_set('bc_output_contract_optional'));self.assertEqual(before,self.observe())
        self.assertIn('bc_output_contract_optional',self.observe(version=2)['settings'])
        del bpy.types.Scene.bc_output_contract_optional
        # Same property-count replacement must not reuse an unrelated getter.
        calls=[]
        self.add_property('bc_output_contract_getter',get=lambda scene:calls.append(True) or 9.)
        self.assertEqual(before,self.observe());self.assertFalse(calls)
        self.assertEqual(custom,dict(self.scene.items()));self.assertEqual(raw,document.dumps());self.assertEqual(plan,document.plan().hash)

    def test_explicit_default_and_float32_edits_remain_observed(self):
        self.add_property('bc_output_contract_optional',default=3.5);before=self.observe();self.scene.bc_output_contract_optional=3.5
        explicit=self.observe();self.assertNotEqual(before,explicit);self.assertTrue(self.scene.is_property_set('bc_output_contract_optional'))
        self.scene.bc_output_contract_optional=4.25;first=self.observe();self.scene.bc_output_contract_optional=4.250000476837158
        self.assertNotEqual(first,self.observe());self.scene['future_extension']={'keep':[1,2,3]};self.assertEqual([1,2,3],self.observe()['custom']['future_extension']['keep'])
        saved=self.scene.bc_output_contract_optional;assigned=self.observe();del bpy.types.Scene.bc_output_contract_optional
        # Blender5.2 stores registered RNA separately from ID.items(). A
        # missing explicitly assigned provider must fail closed, not be treated
        # as an unused default or repaired by guessing an ID-property value.
        self.assertNotEqual(assigned,self.observe());self.assertEqual([1,2,3],list(self.scene['future_extension']['keep']))
        self.add_property('bc_output_contract_optional',default=3.5)
        self.assertEqual(saved,self.scene.bc_output_contract_optional)

    def test_color_copy_preserves_exact_native_parameters_without_whitepoint_setter(self):
        source=self.scene;target=self.new_scene();source.view_settings.view_transform='Standard';source.view_settings.use_white_balance=True
        source.view_settings.white_balance_temperature=4250.25;source.view_settings.white_balance_tint=17.125;source.view_settings.exposure=1.25;source.view_settings.gamma=1.1
        source.sequencer_colorspace_settings.name='sRGB';native=semantic_values(source.view_settings);record=output.color_settings(source);self.assertNotIn('white_balance_whitepoint',record['view'])
        output.write_colors(target,record);self.assertEqual(native,semantic_values(target.view_settings));self.assertEqual(record,output.color_settings(target));self.assertEqual(native,semantic_values(source.view_settings))
        before=output.color_settings(target);unknown=deepcopy(record);unknown['view']['future_transform']=1
        with self.assertRaisesRegex(ValueError,'미지'):output.write_colors(target,unknown)
        self.assertEqual(before,output.color_settings(target))

    def test_recapture_uses_captured_color_and_cancel_restores_previous_settings(self):
        source=self.scene;source.view_settings.use_white_balance=True;source.view_settings.white_balance_temperature=4250.25;source.view_settings.white_balance_tint=17.125
        captured=output.color_settings(source);group=bpy.data.node_groups.new('Explicit captured color','CompositorNodeTree');self.groups.append(group);group[output.COLOR]=captured
        source.view_settings.white_balance_temperature=5100.;later=output.color_settings(source)
        capture={'output_scene_id':new_id('cscene'),'engine':'BLENDER_EEVEE','size':[16,16],'frame':20,'subframe':0.}
        result=output.create(source,new_id('look'),capture,defaults=group);self.scenes.append(result);self.assertEqual(captured,output.color_settings(result));self.assertEqual(later,output.color_settings(source))
        previous=output.state(result);group[output.COLOR]=later;output.configure(result,capture,defaults=group);self.assertEqual(later,output.color_settings(result))
        output.restore_state(result,previous);self.assertEqual(previous,output.state(result));self.assertEqual(later,output.color_settings(source))
        changed_space='Linear Rec.709' if captured['sequencer']['name']=='sRGB' else 'sRGB';result.sequencer_colorspace_settings.name=changed_space
        with self.assertRaisesRegex(ValueError,'시퀀서'):output.verify_colors(result,captured)
        self.assertEqual(changed_space,result.sequencer_colorspace_settings.name)
        result.sequencer_colorspace_settings.name=captured['sequencer']['name'];output.verify_colors(result,captured)
