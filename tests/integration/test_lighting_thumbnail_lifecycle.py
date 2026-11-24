"""Actual worker lifecycle, isolated own HDRI and cache; no mock renderer."""
from pathlib import Path
import time,unittest,hashlib,tempfile
from unittest.mock import patch
from test_look_preview_native import LookPreviewNative
from building_creator.blender import thumbnail_jobs as jobs,look_runtime as look
from building_creator.blender.persistence import lighting_presets as library
from building_creator.blender.village_runtime import inventory

class LightingThumbnailLifecycle(unittest.TestCase):
    def setUp(self):
        self.fixture=LookPreviewNative();self.fixture.setUp()
        self.root=Path(tempfile.mkdtemp(prefix='lifecycle-library-',dir=self.fixture.path.parent))
        self.doc=look.desired(self.fixture.scene)[1]
        self.preset=library.save(self.doc,'Lifecycle',root=self.root)
        self.raw=self.doc.dumps();self.original=self.fixture.path.read_bytes()
        self.before=inventory()
    def tearDown(self):
        jobs.cancel_all();self.fixture.path.write_bytes(self.original);self.fixture.tearDown()
    def unchanged(self):
        self.assertEqual(self.before,inventory());self.assertEqual(self.raw,self.doc.dumps())
        self.assertTrue(self.preset.is_file())
        self.assertFalse(jobs.busy());self.assertFalse(jobs._files);self.assertFalse(jobs._leases)
    def test_running_lighting_worker_cancel_preserves_sources_and_unrelated_private_file(self):
        output=jobs.lighting(self.preset,force=True);jobs.tick()
        self.assertIsNotNone(jobs._process);process=jobs._process
        extra=Path(jobs._job['private_directories'][0])/'unrelated-user-note.txt';extra.write_text('preserve',encoding='utf8')
        jobs.cancel_all();self.assertIsNotNone(process.poll());self.assertFalse(output.exists())
        self.assertEqual('preserve',extra.read_text(encoding='utf8'));extra.unlink();extra.parent.rmdir()
        self.assertEqual(self.original,self.fixture.path.read_bytes());self.unchanged()
        jobs.tick();self.assertFalse(output.exists(),'Cancelled worker published after cancellation')
    def test_completed_lighting_worker_rejects_later_HDRI_change(self):
        output=jobs.lighting(self.preset,force=True);jobs.tick();process=jobs._process
        self.assertIsNotNone(process);start=time.monotonic()
        while process.poll() is None:
            time.sleep(.05);self.assertLess(time.monotonic()-start,150)
        self.assertEqual(0,process.returncode,'Actual worker must finish before changing the source')
        self.assertTrue(Path(jobs._job['temporary_output']).is_file())
        self.fixture.path.write_bytes(self.original+b'USER EDIT AFTER WORKER FINISHED')
        jobs.tick();self.assertFalse(output.exists());self.assertTrue(jobs.error(output))
        self.assertEqual(self.original+b'USER EDIT AFTER WORKER FINISHED',self.fixture.path.read_bytes())
        self.unchanged()
