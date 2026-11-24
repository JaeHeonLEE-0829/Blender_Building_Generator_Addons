"""Actual range flow APIs; native UI/export validation is still separate."""
from pathlib import Path
import json,os,time,unittest
import bpy
from test_asset_sources import _ids
from test_compositing_capture import fixture
from building_creator.blender import compositor_runtime as flow,compositor_output
from building_creator.blender.property_groups.compositing import settings
from building_creator.blender.adapters.scene_look import load_look
from building_creator.validation.reconciliation import reconcile
from building_creator.blender.adapters.scene_look import SceneLookAdapter


class BatchFlowNative(unittest.TestCase):
    def test_range_confirm_saved_effects_and_frame_preview_reuse_no_recapture(self):
        import building_creator
        building_creator.register();initial=_ids();sc,vfx=fixture();bpy.context.window.scene=sc
        sc.render.fps=24;sc.render.fps_base=1.001
        sc.camera.location=(0,-8,2);sc.camera.keyframe_insert(data_path='location',frame=1);sc.camera.location=(1,-8,2);sc.camera.keyframe_insert(data_path='location',frame=3);sc.frame_set(1);sc.view_layers[0].update()
        s=settings(sc);s.vfx_collection=vfx;s.layer=sc.view_layers[0].name;s.isolated_output=True;s.capture_mode='RANGE';s.frame_start=1;s.frame_end=3;s.frame_step=2
        try:
            d=flow.start(sc);stop=time.monotonic()+300
            while d['job'].poll() is None:
                if time.monotonic()>stop:self.fail('Batch timeout')
                time.sleep(.1)
            flow.finish(sc);doc=flow.confirm(sc);raw=doc.dumps();parent=compositor_output.target(sc).compositing_node_group
            self.assertEqual('FRAME_SEQUENCE',doc.data['compositing']['capture']['mode']);self.assertEqual(1,sc.frame_current);self.assertFalse(flow.busy());self.assertFalse(reconcile(doc.plan(),SceneLookAdapter(sc).bindings(doc.building_id)))
            flow.preview_frame(sc,3);self.assertEqual(3,compositor_output.target(sc).frame_current);self.assertEqual(raw,load_look(sc).dumps())
            with self.assertRaisesRegex(ValueError,'교체하지'):flow.confirm(sc)
            flow.cancel(sc);self.assertIs(parent,compositor_output.target(sc).compositing_node_group);self.assertEqual(raw,load_look(sc).dumps())
            s.background.ev=.5;flow.preview(sc);self.assertEqual(raw,load_look(sc).dumps());flow.cancel(sc);self.assertIs(parent,compositor_output.target(sc).compositing_node_group)
            flow.preview(sc);updated=flow.confirm(sc);self.assertEqual(.5,updated.data['compositing']['background']['color']['ev']);self.assertEqual(doc.data['compositing']['sequence'],updated.data['compositing']['sequence'])
            self.assertFalse(reconcile(updated.plan(),SceneLookAdapter(sc).bindings(updated.building_id)));self.assertEqual(1,sc.frame_current)
            # The ordinary save hook must restore a transient frame view before
            # serializing the still-authoritative complete range document.
            flow.preview_frame(sc,3)
            from building_creator.blender.runtime import before_save
            before_save();self.assertFalse(flow.busy());self.assertEqual(updated.dumps(),load_look(sc).dumps());self.assertEqual(1,compositor_output.target(sc).frame_current)
            # Real private output has no native edits in this process and
            # publishes a complete PNG set only after every frame is verified.
            from building_creator.blender.compositor_export import Export
            folder=Path(os.environ['BC_COMPOSITOR_EVIDENCE']);parent=folder/'outputs';parent.mkdir();native_before=set(_ids())
            for layer in sc.view_layers:layer.update()
            bpy.data.libraries.write(str(folder/'Sequence-input.blend'),{sc},path_remap='ABSOLUTE',fake_user=False,compress=True)
            exporter=Export(sc,parent,directory=folder);self.assertTrue(flow.busy());exporter.cancel();self.assertFalse(flow.busy());self.assertFalse(list(parent.iterdir()));self.assertEqual(native_before,set(_ids()));self.assertEqual(updated.dumps(),load_look(sc).dumps())
            exporter=Export(sc,parent,directory=folder);stop=time.monotonic()+180
            while exporter.poll() is None:
                if time.monotonic()>stop:exporter.cancel();self.fail('Sequence output timeout')
                time.sleep(.1)
            output=Path(exporter.result());exporter.cleanup();manifest=json.loads((output/'sequence.json').read_text(encoding='utf8'))
            self.assertTrue(manifest['complete']);self.assertEqual([1,3],[r['frame'] for r in manifest['frames']]);self.assertEqual(updated.data['compositing']['sequence']['frame_rate'],manifest['frame_rate']);self.assertNotEqual((output/'frame_0000001.png').read_bytes(),(output/'frame_0000003.png').read_bytes())
            self.assertEqual(native_before,set(_ids()));self.assertEqual(updated.dumps(),load_look(sc).dumps());self.assertFalse(flow.busy());flow.verify_render(sc)
            self.assertEqual((1,1),(compositor_output.target(sc).frame_start,compositor_output.target(sc).frame_end))
            # Save a private specimen; a fresh process must verify all assets.
            for layer in sc.view_layers:layer.update()
            bpy.data.libraries.write(str(folder/'Sequence.blend'),{sc},path_remap='ABSOLUTE',fake_user=False,compress=True)
            (Path(os.environ['BC_COMPOSITOR_EVIDENCE'])/'flow.json').write_text(json.dumps({'passed':True,'capture_frames':[1,3],'one_complete_authority':True,'selected_frame_preview_keeps_parent_raw':True,'frame_confirmation_blocked':True,'effect_edit_cancel_and_confirm_reuse_same_frame_inputs':True,'source_anchor_unchanged':True,'save_hook_restores_frame_preview':True,'actual_UI_export_and_reopen_pending':True},indent=2),encoding='utf8')
        finally:
            flow.cancel(sc);bpy.context.window.scene=next(scene for scene in bpy.data.scenes if scene.as_pointer() in initial)
            added=[value for key,value in _ids().items() if key not in initial]
            if added:bpy.data.batch_remove(added)
