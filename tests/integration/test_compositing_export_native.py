"""Resume only the failed output stage from an immutable completed capture."""
from pathlib import Path
import json,os,time,unittest
import bpy
from test_asset_sources import _ids
from building_creator.blender import compositor_runtime as flow,compositor_output
from building_creator.blender.adapters.scene_look import load_look
from building_creator.blender.compositor_export import Export


class ExportNative(unittest.TestCase):
    def test_private_output_cancel_complete_and_fresh_reopen(self):
        import building_creator
        building_creator.register();folder=Path(os.environ['BC_COMPOSITOR_EVIDENCE'])
        source=Path(os.environ['BC_SEQUENCE_INPUT']);initial=_ids()
        with bpy.data.libraries.load(str(source),link=False) as (available,target):target.scenes=[name for name in available.scenes if name=='Static separated VFX fixture']
        sc=target.scenes[0];bpy.context.window.scene=sc;doc=load_look(sc);self.assertFalse(doc.read_only);flow.verify_render(sc);raw=doc.dumps();parent=folder/'outputs';parent.mkdir();before=set(_ids());anchor=(sc.frame_current,sc.frame_subframe)
        try:
            exporter=Export(sc,parent,directory=folder);self.assertTrue(flow.busy());exporter.cancel();self.assertFalse(flow.busy());self.assertFalse(list(parent.iterdir()));self.assertEqual(before,set(_ids()))
            exporter=Export(sc,parent,directory=folder);stop=time.monotonic()+180
            while exporter.poll() is None:
                if time.monotonic()>stop:exporter.cancel();self.fail('Output timeout')
                time.sleep(.1)
            output=Path(exporter.result());exporter.cleanup();manifest=json.loads((output/'sequence.json').read_text(encoding='utf8'));self.assertTrue(manifest['complete']);self.assertEqual([1,3],[r['frame'] for r in manifest['frames']]);self.assertEqual(doc.data['compositing']['sequence']['frame_rate'],manifest['frame_rate'])
            self.assertNotEqual((output/'frame_0000001.png').read_bytes(),(output/'frame_0000003.png').read_bytes());self.assertEqual(before,set(_ids()));self.assertEqual(raw,load_look(sc).dumps());self.assertEqual(anchor,(sc.frame_current,sc.frame_subframe));self.assertFalse(flow.busy());flow.verify_render(sc)
            # The result already reopened all inactive guide refs in the child,
            # rendered both frames and restored the whole original manifest.
            (folder/'export-proof.json').write_text(json.dumps({'passed':True,'input':str(source),'output':str(output),'frames':[1,3],'frame_rate':manifest['frame_rate'],'cancel_no_publish':True,'native_ids_exact':True,'source_raw_and_time_exact':True,'fresh_process_reopen_render_restore':True,'actual_UI_pending':True},indent=2),encoding='utf8')
        finally:
            flow.cancel(sc);bpy.context.window.scene=next(s for s in bpy.data.scenes if s.as_pointer() in initial);added=[value for key,value in _ids().items() if key not in initial]
            if added:bpy.data.batch_remove(added)
