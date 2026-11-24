"""Per-frame native colors in existing prepared-tail authority and transactions."""
from pathlib import Path
from copy import deepcopy
import json,os,time,unittest
import bpy
from test_asset_sources import _ids
from test_compositing_capture import fixture
from test_compositing_output_curves_native import curved
from test_compositing_curve_capture_native import png,pixels
from building_creator.blender import compositor_runtime as flow,compositor_output as output
from building_creator.blender.compositor_capture import Capture,source_facts
from building_creator.blender.compositor_capture_frames import prepare
from building_creator.blender.adapters.restoration import value
from building_creator.blender.property_groups.compositing import settings
from building_creator.blender.adapters.scene_look import load_look
from building_creator.blender.compositor_export import Export
from building_creator.core.values import digest


def animated(scene):
    scene.view_settings.view_transform='Standard';curved(scene)
    for frame,ev,y in ((1,0.,.7),(3,1.,.9)):
        scene.view_settings.exposure=ev;scene.keyframe_insert(data_path='view_settings.exposure',frame=frame)
        scene.view_settings.curve_mapping.curves[3].points[1].location.y=y;scene.view_settings.curve_mapping.update();scene.keyframe_insert(data_path='view_settings.curve_mapping.curves[3].points[1].location',index=1,frame=frame)
    scene.frame_set(1);scene.view_settings.curve_mapping.update();scene.view_layers[0].update()


class AnimatedColorNative(unittest.TestCase):
    def setUp(self):
        import building_creator
        building_creator.register();self.initial=_ids();self.sc,self.vfx=fixture();bpy.context.window.scene=self.sc;animated(self.sc);self.folder=Path(os.environ['BC_COMPOSITOR_EVIDENCE'])
    def tearDown(self):
        flow.cancel(self.sc);bpy.context.window.scene=next(s for s in bpy.data.scenes if s.as_pointer() in self.initial);added=[v for k,v in _ids().items() if k not in self.initial]
        if added:bpy.data.batch_remove(added)

    def test_scene_action_edit_at_other_frame_is_observed_without_changing_document_or_anchor(self):
        sc=self.sc;doc=sc.get('bc_scene_look_document');before=source_facts(sc,self.vfx,sc.view_layers[0]);self.assertEqual(before,source_facts(sc,self.vfx,sc.view_layers[0]));self.assertEqual(1,sc.frame_current);self.assertEqual(doc,sc.get('bc_scene_look_document'))
        bags=[b for layer in sc.animation_data.action.layers for strip in layer.strips for b in strip.channelbags];curve=next(c for b in bags for c in b.fcurves if c.data_path=='view_settings.exposure');curve.keyframe_points[-1].co.y+=.000001
        self.assertNotEqual(digest(before),digest(source_facts(sc,self.vfx,sc.view_layers[0])));self.assertEqual(1,sc.frame_current);self.assertEqual(doc,sc.get('bc_scene_look_document'))

    def test_private_frame_color_and_preparation_receipt_mismatch_is_explicit(self):
        sc=self.sc;record=output.color_settings(sc);job={'frame_override':3,'original_tail_active':False,'output_color':record}
        prepare(sc,job);self.assertEqual(3,sc.frame_current);self.assertNotEqual(record,job['output_color']);self.assertEqual(1.,job['output_color']['view']['exposure'])
        self.assertAlmostEqual(.9,job['output_color']['curves']['curves'][3]['points'][1][0][1],places=6)
        with self.assertRaisesRegex(ValueError,'준비/렌더'):prepare(sc,dict(frame_override=3,original_tail_active=False,output_color=record,evaluated_output_color=record))

    def test_actual_animated_range_frame_preview_export_and_reference_png(self):
        sc=self.sc;expected={}
        # Reference renders are explicit test preparation, before the product
        # source-preservation baseline. Neither seek occurs in the live user.
        for frame in (1,3):
            sc.frame_set(frame);sc.view_settings.curve_mapping.update();sc.view_layers[0].update();expected[frame]=output.color_settings(sc);png(sc,self.folder/('reference-'+str(frame)+'.png'))
        sc.frame_set(1);sc.view_settings.curve_mapping.update();sc.view_layers[0].update();baseline=digest(source_facts(sc,self.vfx,sc.view_layers[0]));s=settings(sc);s.vfx_collection=self.vfx;s.layer=sc.view_layers[0].name;s.isolated_output=True;s.capture_mode='RANGE';s.frame_start=1;s.frame_end=3;s.frame_step=2
        d=flow.start(sc);stop=time.monotonic()+240
        while d['job'].poll() is None:
            if time.monotonic()>stop:self.fail('Animated range timeout')
            time.sleep(.1)
        for frame,root in d['job'].prepared_frames.items():self.assertEqual(expected[frame],value(root[output.COLOR]))
        self.assertEqual(baseline,digest(source_facts(sc,self.vfx,sc.view_layers[0])));self.assertEqual(1,sc.frame_current)
        flow.finish(sc);doc=flow.confirm(sc);raw=doc.dumps();flow.verify_render(sc);base_ids=set(_ids());original_target=output.target(sc)
        for frame in (1,3):
            flow.preview_frame(sc,frame);result=output.target(sc);output.verify_colors(result,expected[frame]);self.assertEqual(1,sc.frame_current);flow.cancel(sc);self.assertIs(original_target,output.target(sc));self.assertEqual(base_ids,set(_ids()));self.assertEqual(raw,load_look(sc).dumps())
        parent=self.folder/'outputs';parent.mkdir();export=Export(sc,parent,directory=self.folder);stop=time.monotonic()+180
        while export.poll() is None:
            if time.monotonic()>stop:export.cancel();self.fail('Animated export timeout')
            time.sleep(.1)
        destination=Path(export.result());export.cleanup();manifest=json.loads((destination/'sequence.json').read_text(encoding='utf8'));errors={}
        for row in manifest['frames']:
            frame=row['frame'];self.assertEqual(digest(expected[frame]),row['output_color_sha256']);reference=pixels(self.folder/('reference-'+str(frame)+'.png'));actual=pixels(destination/row['file']);self.assertEqual(len(reference),len(actual));errors[frame]=max(abs(a-b) for a,b in zip(reference,actual));self.assertLessEqual(errors[frame],1.01/65535)
        self.assertEqual(base_ids,set(_ids()));self.assertEqual(raw,load_look(sc).dumps());self.assertEqual(expected[1],output.color_settings(sc));self.assertEqual(1,sc.frame_current);flow.verify_render(sc)
        for layer in sc.view_layers:layer.update()
        bpy.ops.wm.save_as_mainfile(filepath=str(self.folder/'Animated-color.blend'))
        (self.folder/'animated-proof.json').write_text(json.dumps({'passed':True,'API_preparation_reference_seeks_before_baseline':True,'per_frame_colors':expected,'per_frame_png_errors':errors,'source_anchor_exact':True,'source_action_and_curves_unchanged':True,'preview_cancel_all_IDs_exact':True,'raw':raw,'plan':doc.plan().manifest(),'destination':str(destination),'manifest':manifest,'actual_UI_pending':True},ensure_ascii=False,indent=2),encoding='utf8')
