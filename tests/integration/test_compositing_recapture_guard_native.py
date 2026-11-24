"""Source/result signatures and user edits to retained output Scenes."""
from pathlib import Path
import os,unittest
import bpy
from test_asset_sources import _ids
from building_creator.blender import compositor_runtime as flow,compositor_output as output
from building_creator.blender.compositor_capture import Capture,source_facts
from building_creator.blender.compositor_resource import CompositorResource
from building_creator.blender.adapters.scene_look import load_look
from building_creator.blender.property_groups.compositing import settings
from building_creator.core.values import digest


class RecaptureGuardNative(unittest.TestCase):
    def setUp(self):
        import building_creator
        building_creator.register();self.initial=_ids()
    def load(self,name):
        p=Path(os.environ['BC_COMPOSITOR_EVIDENCE']).parent/name
        with bpy.data.libraries.load(str(p),link=False) as (src,dst):dst.scenes=[n for n in src.scenes if n=='Static separated VFX fixture']
        sc=dst.scenes[0];bpy.context.window.scene=sc;return sc
    def tearDown(self):
        bpy.context.window.scene=next(s for s in bpy.data.scenes if s.as_pointer() in self.initial);added=[v for k,v in _ids().items() if k not in self.initial]
        if added:bpy.data.batch_remove(added)

    def test_derived_snapshot_never_substitutes_for_actual_source_and_real_edits_still_block(self):
        sc=self.load('installed-output-curves/Captured-curves.blend');doc=load_look(sc);snapshot=CompositorResource(sc).snapshot(doc.building_id);job=Capture.__new__(Capture);job.scene=sc;job.collection=sc['bc_compositor_vfx_collection'];job.layer=sc.view_layers[0];job.provider=None;job.before=digest(source_facts(sc,job.collection,job.layer))
        job.unchanged(compositor=snapshot)
        point=sc.view_settings.curve_mapping.curves[0].points[1];point.location.y+=.000001;sc.view_settings.curve_mapping.update()
        with self.assertRaisesRegex(ValueError,'변경'):job.unchanged(compositor=snapshot)

    def test_retained_curve_edit_is_detected_and_cancel_preserves_user_value(self):
        sc=self.load('installed-output-curves/Captured-curves.blend');old=output.target(sc);raw=load_look(sc).dumps();settings(sc).background.ev=.25;flow.controls_preview(sc);self.assertIsNot(old,output.target(sc))
        point=old.view_settings.curve_mapping.curves[3].points[1];point.location.y+=.125;old.view_settings.curve_mapping.update();edited=point.location.y
        with self.assertRaisesRegex(ValueError,'직접 변경'):flow.verify_render(sc)
        flow.cancel(sc);self.assertIs(old,output.target(sc));self.assertEqual(edited,old.view_settings.curve_mapping.curves[3].points[1].location.y);self.assertEqual(raw,load_look(sc).dumps());self.assertTrue(any(k.startswith('bc_compositor_recovered_scene_') for k in sc.keys()))

    def test_legacy_result_also_retains_exact_scene_and_user_settings_on_cancel(self):
        sc=self.load('ui-sequence-254/Compositing.blend');old=output.target(sc);self.assertIsNone(old.view_settings.curve_mapping);raw=load_look(sc).dumps();settings(sc).background.ev=.75;flow.controls_preview(sc);self.assertIsNot(old,output.target(sc));old.view_settings.exposure+=.125;edited=old.view_settings.exposure
        with self.assertRaisesRegex(ValueError,'직접 변경'):flow.verify_render(sc)
        flow.cancel(sc);self.assertIs(old,output.target(sc));self.assertEqual(edited,old.view_settings.exposure);self.assertIsNone(old.view_settings.curve_mapping);self.assertEqual(raw,load_look(sc).dumps())

    def test_new_result_has_native_scene_lifecycle_state_before_stamping_and_save(self):
        sc=self.load('ui-sequence-254/Compositing.blend');settings(sc).background.ev=.75;draft=flow.controls_preview(sc);self.assertTrue(output.target(sc).use_extra_user);doc=flow.confirm(sc);flow.verify_render(sc)
        folder=Path(os.environ['BC_COMPOSITOR_EVIDENCE'])
        for layer in sc.view_layers:layer.update()
        bpy.ops.wm.save_as_mainfile(filepath=str(folder/'Scene-lifecycle.blend'))
        import json
        (folder/'lifecycle.json').write_text(json.dumps({'raw':doc.dumps(),'plan':doc.plan().manifest(),'use_extra_user':True,'same_strict_observation':True}),encoding='utf8')
