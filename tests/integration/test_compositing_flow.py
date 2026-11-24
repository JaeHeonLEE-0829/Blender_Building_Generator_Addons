from building_creator.blender.property_groups.compositing import settings as ui_settings
"""Changed-path captured-frame controller tests; actual UI is a separate gate."""
from pathlib import Path
import json,os,time,unittest
import bpy
from test_compositing_capture import fixture
from building_creator.blender import compositor_runtime as flow
from building_creator.blender.adapters.scene_look import load_look,SceneLookAdapter
from building_creator.blender.compositor_resource import flags
from building_creator.blender.village_runtime import inventory
from building_creator.validation.reconciliation import reconcile


class CompositingFlowNative(unittest.TestCase):
    def test_real_capture_preview_cancel_and_second_publish_preserve_source_and_bindings(self):
        root=Path(os.environ['BC_COMPOSITOR_EVIDENCE']);sc,vfx=fixture();sc.render.engine='CYCLES';sc.cycles.samples=32;sc.cycles.use_denoising=False;bpy.context.window.scene=sc;s=ui_settings(sc);s.vfx_collection=vfx;s.layer=sc.view_layers[0].name;s.background.ev=1.;original_flags=flags(sc);world=sc.world;before=inventory();raw=sc.get('bc_scene_look_document');d=flow.start(sc)
        try:
            deadline=time.monotonic()+180
            while d['job'].poll() is None:
                if time.monotonic()>deadline:self.fail('Private capture timeout')
                time.sleep(.1)
            preview=flow.finish(sc);self.assertEqual(raw,sc.get('bc_scene_look_document'));self.assertIs(sc.world,world);self.assertFalse(reconcile(preview['plan'],preview['adapter'].bindings(preview['doc'].building_id)));self.assertEqual(vfx,sc['bc_compositor_vfx_collection'])
            stable={role:ref['image_id'] for role,ref in d['refs'].items()};flow._restore_preview(sc);self.assertEqual(original_flags,flags(sc));self.assertIsNone(sc.compositing_node_group);self.assertEqual(raw,sc.get('bc_scene_look_document'))
            second=flow.preview(sc);self.assertEqual(stable,{role:ref['image_id'] for role,ref in d['refs'].items()});doc=flow.confirm(sc);self.assertEqual(doc.dumps(),sc['bc_scene_look_document']);self.assertFalse(flow.busy());self.assertFalse(reconcile(doc.plan(),SceneLookAdapter(sc).bindings(doc.building_id)));self.assertEqual(vfx,sc['bc_compositor_vfx_collection']);self.assertEqual(stable,{role:ref['image_id'] for role,ref in doc.data['compositing']['inputs'].items()})
            (root/'actual-capture-receipt.json').write_text(json.dumps(d['receipt'],indent=2),encoding='utf8');bpy.ops.wm.save_as_mainfile(filepath=str(root/'captured-flow.blend'))
            (root/'flow-reopen-expected.json').write_text(json.dumps({'scene':sc.name,'raw':doc.dumps(),'plan_hash':doc.plan().hash,'collection':vfx.name}),encoding='utf8')
            flow.restore(sc);self.assertIs(sc.world,world);self.assertIsNone(sc.compositing_node_group);self.assertEqual(original_flags,flags(sc));self.assertEqual(before,inventory())
        finally:flow.cancel(sc)
