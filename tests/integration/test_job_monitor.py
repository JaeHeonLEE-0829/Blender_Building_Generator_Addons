"""Real Blender job lifecycle, persistence, and cancellation regression checks."""
from pathlib import Path
import json
import sys
import time
from types import SimpleNamespace
import unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
import bpy
import building_creator
from building_creator.blender import runtime
from building_creator.operators import jobs
from building_creator.blender.adapters.execution import BlenderExecutionAdapter,load_blueprint,load_plan
from building_creator.application.jobs.monitor import TaskMonitor
from building_creator.application.jobs.monitor import format_tasks


class JobMonitorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        building_creator.register()

    @classmethod
    def tearDownClass(cls):
        building_creator.unregister()

    def setUp(self):
        self.original=bpy.context.window.scene
        self.scene=bpy.data.scenes.new('Job regression')
        bpy.context.window.scene=self.scene
        self.scene.bc_settings.profile='HOUSE'
        runtime.monitor=TaskMonitor()

    def tearDown(self):
        jobs.cancel_all()
        bpy.context.window.scene=self.original
        for obj in list(self.scene.objects):
            bpy.data.objects.remove(obj,do_unlink=True)
        bpy.data.scenes.remove(self.scene)
        for text in list(bpy.data.texts):
            if text.get('bc_building_id'):
                bpy.data.texts.remove(text)

    def run_job(self,*,new=True,cancel_stage=None,boundary=False,legacy_cancel=False):
        start=time.monotonic()
        result=bpy.ops.building_creator.generate(new_building=new)
        self.assertEqual({'RUNNING_MODAL'},result)
        self.assertTrue(self.scene.bc_settings.job_running)
        self.assertLess(time.monotonic()-start,2)
        op=next(iter(jobs._active))
        states=[]
        while jobs._active:
            snapshot=runtime.monitor.recent()[0]; states.append(snapshot['stage'])
            if cancel_stage==snapshot['stage']:
                if boundary:
                    runtime.before_load()
                    break
                if legacy_cancel:
                    bpy.ops.building_creator.cancel_job()
                else:
                    bpy.ops.building_creator.task_cancel()
                cancel_stage=None
            op.modal(bpy.context,SimpleNamespace(type='TIMER',timer=op._timer))
            if time.monotonic()-start>40:
                self.fail('Modal job did not finish in time')
            time.sleep(.001)
        self.assertFalse(self.scene.bc_settings.job_running)
        return runtime.monitor.recent()[0],states

    def test_success_only_after_verify_and_persist_and_legacy_json_loads(self):
        task,stages=self.run_job()
        self.assertEqual('SUCCESS',task['state'])
        self.assertEqual(1,self.scene.bc_settings.job_progress)
        self.assertLess(stages.index('RECONCILE'),stages.index('PERSIST'))
        self.assertLess(stages.index('PERSIST'),stages.index('COMMIT'))
        bid=self.scene.bc_settings.building_id
        bp,plan=load_blueprint(bid),load_plan(bid)
        self.assertEqual(bp.hash,plan.input_hash)
        self.assertEqual([],runtime.service(self.scene).health(bp,plan))
        text=next(t for t in bpy.data.texts if t.get('bc_role')=='blueprint')
        # Compatibility with files saved by the previous single-line writer.
        text.from_string(json.dumps(json.loads(text.as_string()),separators=(',',':')))
        self.assertEqual(bp.hash,load_blueprint(bid).hash)
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.task_copy())
        self.assertIn(task['operation_id'],format_tasks(runtime.monitor.recent()))
        if not bpy.app.background:
            self.assertIn(task['operation_id'],bpy.context.window_manager.clipboard)

    def test_cancel_before_inputs_leaves_no_generated_objects(self):
        task,_=self.run_job(cancel_stage='INPUT',legacy_cancel=True)
        self.assertEqual('CANCELLED',task['state'])
        self.assertEqual(0,len(self.scene.objects))

    def test_export_and_asset_capture_wait_for_active_generation(self):
        self.assertEqual({'RUNNING_MODAL'},bpy.ops.building_creator.generate(new_building=True))
        self.assertEqual({'CANCELLED'},bpy.ops.building_creator.export(filepath='uncommitted.glb'))
        self.assertEqual({'CANCELLED'},bpy.ops.building_creator.register_asset())
        jobs.cancel_all()
        self.assertEqual(0,len(self.scene.objects))

    def test_cancel_during_apply_restores_empty_scene(self):
        task,stages=self.run_job(cancel_stage='EVALUATE')
        self.assertEqual('CANCELLED',task['state'])
        self.assertIn('ROLLBACK',stages)
        self.assertEqual(0,len(self.scene.objects))
        self.assertFalse(any(t.get('bc_building_id')==task['building_id'] for t in bpy.data.texts))

    def test_cancel_after_persistence_restores_existing_building(self):
        self.run_job()
        bid=self.scene.bc_settings.building_id
        adapter=BlenderExecutionAdapter(self.scene)
        before=adapter.snapshot_signature(bid)
        self.scene.bc_settings.floors+=1
        task,stages=self.run_job(new=False,cancel_stage='COMMIT')
        self.assertEqual('CANCELLED',task['state'])
        self.assertIn('ROLLBACK',stages)
        self.assertEqual(before,adapter.snapshot_signature(bid))

    def test_load_and_undo_boundary_cancels_before_blender_releases_objects(self):
        for name in ('load_pre','undo_pre','redo_pre'):
            self.assertIn(runtime.before_load,getattr(bpy.app.handlers,name))
        task,_=self.run_job(cancel_stage='EVALUATE',boundary=True)
        self.assertEqual('CANCELLED',task['state'])
        self.assertFalse(jobs.generation_running())
        self.assertEqual(0,len(self.scene.objects))
        self.assertEqual(0,runtime._busy)

    def test_history_read_cleans_up_at_lifecycle_boundary(self):
        from building_creator.ui.panels import tasks
        self.assertEqual({'RUNNING_MODAL'},bpy.ops.building_creator.task_archive())
        job=next(iter(tasks._archive_jobs))
        runtime.before_load()
        self.assertFalse(tasks._archive_jobs)
        self.assertIsNone(job._timer)

    def test_silent_partial_apply_is_failed_and_rolled_back(self):
        apply=BlenderExecutionAdapter.apply
        def omit_light(adapter,change,context):
            if change.after and change.after.payload['component']['component_type']=='LIGHT':
                return
            return apply(adapter,change,context)
        BlenderExecutionAdapter.apply=omit_light
        try:
            task,stages=self.run_job()
        finally:
            BlenderExecutionAdapter.apply=apply
        self.assertEqual('ROLLED_BACK',task['state'])
        self.assertIn('ROLLBACK',stages)
        self.assertEqual(0,len(self.scene.objects))


if __name__=='__main__':
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(JobMonitorTests)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
