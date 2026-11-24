"""Private requested-frame capture; publication and UI range still separate."""
from pathlib import Path
import hashlib,json,os,time,unittest
import bpy

from test_asset_sources import _ids
from test_compositing_capture import fixture
from building_creator.blender.compositor_capture import Capture,source_facts
from building_creator.core.values import digest


class SequenceCaptureNative(unittest.TestCase):
    def setUp(self):self.ids=_ids()
    def tearDown(self):
        if bpy.context.window.scene.as_pointer() not in self.ids:bpy.context.window.scene=next(s for s in bpy.data.scenes if s.as_pointer() in self.ids)
        added=[value for key,value in _ids().items() if key not in self.ids]
        if added:bpy.data.batch_remove(added)

    def test_invalid_frame_or_nonisolated_request_fails_before_allocation(self):
        sc,vfx=fixture();before=set(_ids());folder=Path(os.environ['BC_COMPOSITOR_EVIDENCE']);files=set(folder.iterdir())
        for frame,isolated in ((True,True),(10**30,True),(2,False)):
            with self.assertRaises(ValueError):Capture(sc,vfx,sc.view_layers[0],directory=folder,isolated=isolated,frame=frame)
            self.assertEqual(before,set(_ids()));self.assertEqual(files,set(folder.iterdir()))

    def test_camera_timeline_evaluates_in_child_and_parent_anchor_is_exact(self):
        sc,vfx=fixture();sc.render.resolution_x=48;sc.render.resolution_y=48
        sc.camera.location=(0,-8,2);sc.camera.keyframe_insert(data_path='location',frame=1)
        sc.camera.location=(1,-8,2);sc.camera.keyframe_insert(data_path='location',frame=3)
        sc.frame_set(1);sc.view_layers[0].update();before=digest(source_facts(sc,vfx,sc.view_layers[0]));ids=set(_ids());seen=[]
        for frame in (1,3):
            job=Capture(sc,vfx,sc.view_layers[0],directory=Path(os.environ['BC_COMPOSITOR_EVIDENCE']),isolated=True,frame=frame)
            try:
                stop=time.monotonic()+240
                while job.poll() is None:
                    if time.monotonic()>stop:self.fail('Explicit frame capture timeout')
                    time.sleep(.1)
                refs,receipt=job.result();self.assertEqual(frame,receipt['frame']);self.assertEqual(0.,receipt['subframe']);self.assertEqual([48,48],receipt['size'])
                libraries=[lib for lib in bpy.data.libraries if lib.as_pointer() not in ids]
                facts=[]
                for lib in libraries:
                    users=bpy.data.user_map(subset={lib}).get(lib,set())
                    facts.append({'name':lib.name_full,'path':lib.filepath,'users':lib.users,'extra':lib.use_extra_user,'fake':lib.use_fake_user,'references':[(type(v).__name__,v.name_full) for v in users],
                                  'returned_groups':[(g.name_full,g.library.name_full if g.library else None) for g in job.prepared.get('groups',[])],
                                  'returned_images':[(im.name_full,im.library.name_full if im.library else None) for im in job.images]})
                if facts:(Path(os.environ['BC_COMPOSITOR_EVIDENCE'])/'library-facts.json').write_text(json.dumps(facts,indent=2),encoding='utf8')
                self.assertEqual(1,sc.frame_current);self.assertEqual((0.,-8.,2.),tuple(sc.camera.location));self.assertEqual(before,digest(source_facts(sc,vfx,sc.view_layers[0])))
                seen.append({'requested_frame':frame,'FULL_sha256':refs['FULL']['sha256'],'receipt':receipt})
            finally:job.cancel();job.cleanup()
            extra={str(key):{'kind':type(value).__name__,'name':value.name_full,'users':value.users} for key,value in _ids().items() if key not in ids}
            if extra:(Path(os.environ['BC_COMPOSITOR_EVIDENCE'])/'cleanup-difference.json').write_text(json.dumps(extra,indent=2),encoding='utf8')
            self.assertEqual(ids,set(_ids()))
        self.assertNotEqual(seen[0]['FULL_sha256'],seen[1]['FULL_sha256'])
        (Path(os.environ['BC_COMPOSITOR_EVIDENCE'])/'frame-evidence.json').write_text(json.dumps({'frames':seen,'parent_anchor_and_all_IDs_exact':True,'source_frame_animation_unchanged':True,'publication_UI_sequence_not_yet_implemented':True},indent=2),encoding='utf8')
