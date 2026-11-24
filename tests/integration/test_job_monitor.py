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
        from building_creator.blender.preview.sandbox import clear_preview
        clear_preview()
        for obj in list(self.scene.objects):
            bpy.data.objects.remove(obj,do_unlink=True)
        bpy.data.scenes.remove(self.scene)
        for text in list(bpy.data.texts):
            if text.get('bc_building_id'):
                bpy.data.texts.remove(text)

    def run_job(self,*,new=True,cancel_stage=None,boundary=False,legacy_cancel=False,preview=None):
        start=time.monotonic()
        result=(bpy.ops.building_creator.action(action=preview) if preview else
                bpy.ops.building_creator.generate(new_building=new))
        self.assertEqual({'FINISHED'} if preview else {'RUNNING_MODAL'},result)
        self.assertTrue(jobs.generation_running())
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

    def test_preview_is_verified_and_never_persists_or_changes_source(self):
        self.run_job()
        adapter=BlenderExecutionAdapter(self.scene)
        bid=self.scene.bc_settings.building_id
        before=adapter.snapshot_signature(bid)
        user=bpy.data.objects.new('User reference',None)
        self.scene.collection.objects.link(user)
        self.scene.bc_settings.window_width=.7
        task,stages=self.run_job(preview='SANDBOX')
        preview=bpy.context.scene
        self.assertEqual('SUCCESS',task['state'])
        self.assertTrue({'PREVIEW_SETUP','RECONCILE','COMMIT'}<=set(stages))
        self.assertTrue(preview.get('bc_preview_manifest'))
        self.assertIn(user,preview.objects[:])
        self.assertEqual(before,adapter.snapshot_signature(bid))
        self.assertFalse(any(t.get('bc_building_id')==preview['bc_preview_building_id'] for t in bpy.data.texts))
        from building_creator.operators.building import selected_id
        self.assertEqual(bid,selected_id(bpy.context))
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.action(action='RETURN_SOURCE'))

    def test_cancel_preview_keeps_previous_preview_and_exact_source(self):
        self.run_job()
        self.run_job(preview='SANDBOX')
        previous_preview=bpy.context.scene
        before=BlenderExecutionAdapter(self.scene).snapshot_signature(self.scene.bc_settings.building_id)
        self.scene.bc_settings.floors+=1
        task,stages=self.run_job(preview='SANDBOX',cancel_stage='EVALUATE')
        self.assertEqual('CANCELLED',task['state'])
        self.assertIn('ROLLBACK',stages)
        self.assertEqual(previous_preview,bpy.context.scene)
        self.assertEqual([previous_preview],[s for s in bpy.data.scenes if s.get('bc_preview')])
        self.assertEqual(before,BlenderExecutionAdapter(self.scene).snapshot_signature(self.scene.bc_settings.building_id))

    def test_failed_preview_removes_only_new_temporary_scene(self):
        self.run_job()
        self.run_job(preview='SANDBOX')
        previous_preview=bpy.context.scene
        before=BlenderExecutionAdapter(self.scene).snapshot_signature(self.scene.bc_settings.building_id)
        apply=BlenderExecutionAdapter.apply
        def omit_light(adapter,change,context):
            if adapter.scene.get('bc_preview') and change.after.payload['component']['component_type']=='LIGHT':
                return
            return apply(adapter,change,context)
        BlenderExecutionAdapter.apply=omit_light
        try:
            task,_=self.run_job(preview='SANDBOX')
        finally:
            BlenderExecutionAdapter.apply=apply
        self.assertEqual('ROLLED_BACK',task['state'])
        self.assertEqual(previous_preview,bpy.context.scene)
        self.assertEqual([previous_preview],[s for s in bpy.data.scenes if s.get('bc_preview')])
        self.assertEqual(before,BlenderExecutionAdapter(self.scene).snapshot_signature(self.scene.bc_settings.building_id))

    def test_change_preview_is_modal_and_uses_shared_cache_without_mutating(self):
        self.run_job()
        bid=self.scene.bc_settings.building_id
        before=BlenderExecutionAdapter(self.scene).snapshot_signature(bid)
        self.scene.bc_settings.window_width=.7
        first,_=self.run_job(preview='PREVIEW')
        second,_=self.run_job(preview='PREVIEW')
        self.assertEqual('SUCCESS',first['state'])
        self.assertEqual('SUCCESS',second['state'])
        self.assertNotIn('PLAN',second['timings'])
        self.assertGreater(json.loads(self.scene.bc_settings.last_message)['UPDATE'],0)
        self.assertEqual(before,BlenderExecutionAdapter(self.scene).snapshot_signature(bid))
        old=runtime.plan_cache
        runtime.before_load()
        self.assertIsNot(old,runtime.plan_cache)

    def test_cancel_partial_snapshot_releases_backups_without_restoring(self):
        self.run_job()
        bid=self.scene.bc_settings.building_id
        before=BlenderExecutionAdapter(self.scene).snapshot_signature(bid)
        objects={o.as_pointer() for o in bpy.data.objects}
        original=BlenderExecutionAdapter.snapshot_steps
        def slow_snapshot(adapter,bid,time_budget=.012):
            return original(adapter,bid,0)  # Force a boundary after each real backup.
        BlenderExecutionAdapter.snapshot_steps=slow_snapshot
        try:
            # A no-change update legitimately snapshots no physical objects.
            # Exercise cancellation after a real, partially copied change set.
            self.scene.bc_settings.floors+=1
            bpy.ops.building_creator.generate(new_building=False)
            op=next(iter(jobs._active))
            for _ in range(10000):
                op.modal(bpy.context,SimpleNamespace(type='TIMER',timer=op._timer))
                task=runtime.monitor.recent()[0]
                if task['stage']=='SNAPSHOT' and task.get('completed'):
                    runtime.monitor.cancel()
                    break
                time.sleep(.001)
            else:
                self.fail('Snapshot never yielded')
            while jobs._active:
                op.modal(bpy.context,SimpleNamespace(type='TIMER',timer=op._timer))
        finally:
            BlenderExecutionAdapter.snapshot_steps=original
        self.assertEqual('CANCELLED',runtime.monitor.recent()[0]['state'])
        self.assertEqual(objects,{o.as_pointer() for o in bpy.data.objects})
        self.assertEqual(before,BlenderExecutionAdapter(self.scene).snapshot_signature(bid))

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
        self.assertIn(runtime.before_load,bpy.app.handlers.load_pre)
        for name in ('undo_pre','redo_pre'):
            self.assertIn(runtime.before_undo,getattr(bpy.app.handlers,name))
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
