"""Reproduce the UI frame-render -> saved effects -> commit input lifecycle."""
from pathlib import Path
import os,json,unittest
import bpy
from test_asset_sources import _ids
from building_creator.blender import compositor_runtime as flow,compositor_output,compositor_inputs
from building_creator.blender.adapters.scene_look import load_look
from building_creator.blender.compositor_tail import references
from building_creator.blender.property_groups.compositing import settings


class SeriesRenderEditNative(unittest.TestCase):
    def test_render_then_shared_effect_commit_keeps_all_inactive_guides(self):
        import building_creator
        building_creator.register();initial=_ids();path=Path(os.environ['BC_SEQUENCE_UI_INPUT']);folder=Path(os.environ['BC_COMPOSITOR_EVIDENCE'])
        with bpy.data.libraries.load(str(path),link=False) as (available,target):target.scenes=[n for n in available.scenes if n=='Static separated VFX fixture']
        sc=target.scenes[0];bpy.context.window.scene=sc;doc=load_look(sc);flow.verify_render(sc);original=doc.data['compositing']['sequence'];images={r['image_id']:compositor_inputs.resolve(r).as_pointer() for r in references(doc.data['compositing'])}
        try:
            flow.preview_frame(sc,3);result=compositor_output.target(sc)
            with bpy.context.temp_override(scene=result,view_layer=result.view_layers[0]):bpy.ops.render.render(scene=result.name,write_still=False)
            flow.verify_render(sc);flow.cancel(sc);flow.verify_render(sc)
            settings(sc).background.ev=.5;flow.controls_preview(sc);changed=flow.confirm(sc);flow.verify_render(sc)
            self.assertEqual(original,changed.data['compositing']['sequence']);self.assertEqual(images,{r['image_id']:compositor_inputs.resolve(r).as_pointer() for r in references(changed.data['compositing'])});self.assertEqual(1,sc.frame_current)
            from building_creator.blender.compositor_series import GUIDE,GUIDES_VERSION
            root=compositor_output.target(sc).compositing_node_group;self.assertEqual(1,root[GUIDES_VERSION]);holders=[n for n in root.nodes if GUIDE in n];self.assertEqual(len(images),len(holders));self.assertTrue(all(n.image.users>0 for n in holders))
            for layer in sc.view_layers:layer.update()
            bpy.data.libraries.write(str(folder/'Sequence-edited.blend'),{sc},path_remap='ABSOLUTE',fake_user=False,compress=True)
            bpy.ops.wm.save_as_mainfile(filepath=str(folder/'Sequence-full-save.blend'))
            (folder/'render-edit-proof.json').write_text(json.dumps({'passed':True,'source':str(path),'preserved_guide_images':len(images),'range_unchanged':True,'actual_render_frame':3,'source_frame':1,'background_ev':.5}),encoding='utf8')
        finally:
            flow.cancel(sc);bpy.context.window.scene=next(s for s in bpy.data.scenes if s.as_pointer() in initial);added=[v for k,v in _ids().items() if k not in initial]
            if added:bpy.data.batch_remove(added)
