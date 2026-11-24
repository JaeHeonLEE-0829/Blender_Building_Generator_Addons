"""Real sequence assets/transaction/selected-frame preview; UI is separate."""
from pathlib import Path
from unittest.mock import patch
import json,os,time,unittest
import bpy

from test_asset_sources import _ids
from test_compositing_capture import fixture
from building_creator.blender.compositor_capture import Capture
from building_creator.blender.adapters.scene_look import SceneLookAdapter,DOCUMENT
from building_creator.blender.look_runtime import PreviewAdapter
from building_creator.blender import compositor_output
from building_creator.blender.compositor_series import frame_sources,nodes
from building_creator.core.compositor_sequence import assemble,frame_config
from building_creator.core.compositing import defaults
from building_creator.core.scene_look import SceneLookDocument
from building_creator.core.values import new_id
from building_creator.core.contracts.generation import PlanDiffService
from building_creator.application.services.transaction import BuildingTransaction
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.validation.reconciliation import reconcile


class SeriesNative(unittest.TestCase):
    def test_atomic_failure_commit_inactive_asset_guard_frame_preview_cancel_and_delete(self):
        initial=_ids();jobs=[];folder=Path(os.environ['BC_COMPOSITOR_EVIDENCE']);sc,vfx=fixture();bpy.context.window.scene=sc
        sc.camera.location=(0,-8,2);sc.camera.keyframe_insert(data_path='location',frame=1);sc.camera.location=(1,-8,2);sc.camera.keyframe_insert(data_path='location',frame=3);sc.frame_set(1);sc.view_layers[0].update()
        target=new_id('cscene');records=[];sources={}
        try:
            for frame in (1,3):
                job=Capture(sc,vfx,sc.view_layers[0],isolated=True,frame=frame,directory=folder);jobs.append(job);stop=time.monotonic()+240
                while job.poll() is None:
                    if time.monotonic()>stop:self.fail('Capture timeout')
                    time.sleep(.1)
                refs,receipt=job.result();settings=defaults();settings.update(enabled=True,inputs=refs,prepared_tail=job.prepared['reference'],capture={'version':2,'mode':'FIXED_FRAME','source_set_id':new_id('cset'),'engine':receipt['engine'],'layer':receipt['layer'],'frame':frame,'subframe':0.,'output':'ISOLATED','output_scene_id':target,'size':receipt['size']})
                records.append({'frame':frame,'settings':settings});sources[frame]=job.prepared['root']
            config=assemble(records[0]['settings'],1,3,2,records,source_set_id=new_id('cset'),source_frame=1,frame_rate={'fps':sc.render.fps,'fps_base':sc.render.fps_base});doc=SceneLookDocument().composite(config,lighting_active=False)
            def adapter(cls=SceneLookAdapter):
                a=cls(sc);a.compositor.selected_source=vfx;a.compositor.selected_frames=sources;return a
            def execute(a,current,previous=None):
                plan=current.plan();before=previous.plan() if previous else None;diag=Diagnostics()
                return BuildingTransaction(a,diag).execute(current,before,plan,PlanDiffService().diff(before,plan),diag.operation())
            class FailPersist(SceneLookAdapter):
                def persist(self,document,plan):super().persist(document,plan);raise RuntimeError('Injected sequence persist failure')
            before=set(_ids())
            with self.assertRaisesRegex(Exception,'Injected sequence'):execute(adapter(FailPersist),doc)
            self.assertEqual(before,set(_ids()));self.assertIsNone(sc.get(DOCUMENT))
            execute(adapter(),doc);result=compositor_output.target(sc);root=result.compositing_node_group
            self.assertEqual({1,3},set(frame_sources(root)));self.assertEqual([1],[n['bc_compositor_series_frame'] for n in nodes(root)])
            self.assertFalse(reconcile(doc.plan(),SceneLookAdapter(sc).bindings(doc.building_id)));raw=sc[DOCUMENT]
            asset=frame_sources(root)[3];asset['user_proposed_inactive_override']={'preserve':True}
            checker=SceneLookAdapter(sc).compositor;checker.owner=doc.building_id
            with self.assertRaises(ValueError):checker.protect(root)
            self.assertTrue(asset['user_proposed_inactive_override']['preserve']);self.assertEqual(raw,sc[DOCUMENT]);del asset['user_proposed_inactive_override']
            self.assertFalse(reconcile(doc.plan(),SceneLookAdapter(sc).bindings(doc.building_id)))
            # Frame3 is derived from the saved range. Preview never publishes a
            # competing fixed-frame document or changes the source timeline.
            fixed=doc.edited(lambda d:d.update(compositing=frame_config(config,3)));preview=PreviewAdapter(sc);preview.compositor.selected_source=vfx;preview.compositor.selected_prepared=sources[3]
            before=set(_ids());execute(preview,fixed,doc);self.assertEqual(3,compositor_output.target(sc).frame_current);self.assertEqual(raw,sc[DOCUMENT]);self.assertEqual(1,sc.frame_current)
            preview.restore(preview.saved,None);self.assertEqual(before,set(_ids()));self.assertEqual(raw,sc[DOCUMENT]);self.assertEqual(1,compositor_output.target(sc).frame_current)
            self.assertFalse(reconcile(doc.plan(),SceneLookAdapter(sc).bindings(doc.building_id)))
            for job in jobs:job.discard_images();job.cleanup()
            disabled=doc.composite({'enabled':False},lighting_active=False);execute(adapter(),disabled,doc)
            self.assertIs(compositor_output.target(sc),sc)
            self.assertFalse([im for im in bpy.data.images if im.get('bc_compositor_image_id')])
            self.assertFalse([g for g in bpy.data.node_groups if g.get('bc_scene_look_id')==doc.building_id or g.get('bc_prepared_tail_id') in {r['settings']['prepared_tail']['tree_id'] for r in records}])
            (folder/'lifecycle.json').write_text(json.dumps({'passed':True,'parent_raw_preserved_during_frame_preview':True,'source_anchor_unchanged':True,'injected_persist_exact_all_IDs':True,'inactive_asset_edit_blocked_and_preserved':True,'frame_preview_cancel_exact_all_IDs':True,'all_frame_assets_removed_after_delete':True,'UI_and_save_reopen_pending':True},indent=2),encoding='utf8')
        finally:
            for job in jobs:
                if not job.closed:job.cancel();job.cleanup()
            bpy.context.window.scene=next(s for s in bpy.data.scenes if s.as_pointer() in initial)
            added=[value for key,value in _ids().items() if key not in initial]
            if added:bpy.data.batch_remove(added)
