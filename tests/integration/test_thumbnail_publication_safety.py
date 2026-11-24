"""Scheduler publication gate only; controlled completed-worker files, no render."""
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from collections import deque
import tempfile,hashlib,io,unittest
from building_creator.blender import thumbnail_jobs as jobs

class ThumbnailPublicationSafety(unittest.TestCase):
    def completed(self,preset,rendered,cover,expected):
        self.assertFalse(jobs.busy());fields=('_queue','_pending','_process','_job','_task','_log','_files','_leases','_cache');before={k:getattr(jobs,k) for k in fields};outcomes=[]
        try:
            jobs._queue=deque();jobs._pending={str(cover)};jobs._process=SimpleNamespace(poll=lambda:0);jobs._job={'preset':str(preset),'preset_sha256':expected,'output':str(cover),'temporary_output':str(rendered),'epoch':jobs._epoch};jobs._task=SimpleNamespace(cancelled=Event(),finish=lambda *a:outcomes.append(a));jobs._log=io.StringIO();jobs._files=[];jobs._leases=[];jobs._cache=None;jobs.tick();return outcomes
        finally:
            for k,v in before.items():setattr(jobs,k,v)
    def test_thumbnail_completed_worker_never_overwrites_an_existing_cover(self):
        root=Path(tempfile.mkdtemp(prefix='owned-cover-race-',dir=tempfile.gettempdir()));preset=root/'preset.json';preset.write_bytes(b'{"name":"original"}');rendered=root/'worker.png';rendered.write_bytes(b'controlled completed worker output');cover=root/'preset.png';cover.write_bytes(b'user cover modification');self.completed(preset,rendered,cover,hashlib.sha256(preset.read_bytes()).hexdigest());self.assertEqual(b'user cover modification',cover.read_bytes(),'A completed worker silently replaced a cover that now belongs to the user')
    def test_thumbnail_changed_source_rejects_late_output_without_publication(self):
        root=Path(tempfile.mkdtemp(prefix='owned-preset-race-',dir=tempfile.gettempdir()));preset=root/'preset.json';preset.write_bytes(b'{"name":"original"}');expected=hashlib.sha256(preset.read_bytes()).hexdigest();preset.write_bytes(b'{"name":"user changed after enqueue"}');rendered=root/'worker.png';rendered.write_bytes(b'controlled old result');cover=root/'preset.png';self.completed(preset,rendered,cover,expected);self.assertFalse(cover.exists(),'A completed worker published a stale preset result');self.assertEqual(b'{"name":"user changed after enqueue"}',preset.read_bytes())
