"""No rendering: focused partial-range cleanup and failure boundaries."""
from pathlib import Path
from unittest.mock import patch,Mock
import unittest,bpy
from building_creator.blender.compositor_batch import Batch
from building_creator.core.values import new_id


class BatchFailureNative(unittest.TestCase):
    def job(self,frame=1,code=None):
        job=Mock();job.root=Path('private');job.before='same';job.provider=None;job.tail_sources=[];job.prepared={};job.poll.return_value=code;job.cleanup.return_value=[]
        job.result.return_value=({},dict(frame=frame,subframe=0.,engine='BLENDER_EEVEE',layer='ViewLayer',size=[48,48]));return job

    def test_initial_spawn_failure_cleans_exact_created_job(self):
        sc=bpy.context.scene;first=self.job();first.before=Mock(side_effect=RuntimeError('unused'))
        with patch('building_creator.blender.compositor_batch.Capture',side_effect=RuntimeError('injected spawn')):
            with self.assertRaisesRegex(RuntimeError,'spawn'):Batch(sc,sc.collection,sc.view_layers[0],1,3,2,new_id('cset'),new_id('cscene'))

    def test_partial_completion_then_second_spawn_failure_and_cancel(self):
        sc=bpy.context.scene;first=self.job(code=0);first.prepared={'reference':{'keep':'ref'}}
        with patch('building_creator.blender.compositor_batch.Capture',side_effect=[first,RuntimeError('injected second spawn')]):
            batch=Batch(sc,sc.collection,sc.view_layers[0],1,3,2,new_id('cset'),new_id('cscene'))
            with self.assertRaisesRegex(RuntimeError,'second spawn'):batch.poll()
            with self.assertRaisesRegex(ValueError,'완료되지'):batch.result()
            batch.cancel();batch.cleanup();first.cancel.assert_called_once();first.cleanup.assert_called_once()

    def test_cancel_pending_and_failed_worker_never_publish_partial_range(self):
        sc=bpy.context.scene;first=self.job()
        with patch('building_creator.blender.compositor_batch.Capture',return_value=first):
            batch=Batch(sc,sc.collection,sc.view_layers[0],1,3,2,new_id('cset'),new_id('cscene'));self.assertIsNone(batch.poll());batch.cancel();batch.cleanup();first.cancel.assert_called_once()
        failed=self.job(code=7);failed.result.side_effect=ValueError('actual worker failure')
        with patch('building_creator.blender.compositor_batch.Capture',return_value=failed):
            batch=Batch(sc,sc.collection,sc.view_layers[0],1,3,2,new_id('cset'),new_id('cscene'));self.assertEqual(7,batch.poll())
            with self.assertRaisesRegex(ValueError,'actual worker failure'):batch.result()
            batch.cancel();batch.cleanup()
