"""Progress must be truthful, bounded, and independent of generated data."""
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src'))
from building_creator.application.jobs.monitor import Task,TaskMonitor,observe
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.application.services.building import BuildingService
from building_creator.application.services.transaction import Cancelled
from building_creator.blender.persistence.diagnostics import RuntimeDiagnosticSink
from building_creator.profiles.authoring import create_blueprint


class MonitorTests(unittest.TestCase):
    def test_cancellation_is_a_request_until_job_finishes(self):
        now=[0.]
        diagnostics=Diagnostics()
        task=Task(diagnostics.job(diagnostics.operation()),'Test',diagnostics,clock=lambda:now[0])
        now[0]=1; task.report('APPLY',2,10)
        now[0]=3; task.request_cancel()
        self.assertEqual('CANCELLING',task.snapshot()['state'])
        self.assertTrue(task.cancelled.is_set())
        task.report('ROLLBACK')
        now[0]=4; task.finish('CANCELLED')
        self.assertEqual('CANCELLED',task.snapshot()['state'])
        self.assertEqual(2,task.snapshot()['timings']['APPLY'])
        self.assertEqual(1,task.snapshot()['timings']['ROLLBACK'])
        task.finish('SUCCESS')
        task.report('APPLY',10,10)
        self.assertEqual('CANCELLED',task.snapshot()['state'])

    def test_observer_on_off_or_failure_does_not_change_plan(self):
        bp=create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0})
        before=bp.hash; service=BuildingService(None,Diagnostics(enabled=False))
        expected=service.prepare(bp)
        stages=[]
        actual=service.prepare(bp,progress=lambda stage,**values:stages.append(stage))
        def broken(*args,**kwargs):
            raise OSError('Observer unavailable')
        failure=service.prepare(bp,progress=broken)
        self.assertEqual(expected[0].hash,actual[0].hash)
        self.assertEqual(expected[0].hash,failure[0].hash)
        self.assertEqual(expected[1:],actual[1:])
        self.assertEqual(expected[1:],failure[1:])
        self.assertEqual(before,bp.hash)
        self.assertIn('DIFF',stages)
        with self.assertRaises(Cancelled):
            service.prepare(bp,cancelled=lambda:True)

    def test_bounded_history_is_persisted_and_readable_after_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            sink=RuntimeDiagnosticSink(folder)
            diag=Diagnostics(sink=sink); monitor=TaskMonitor(capacity=2)
            for i in range(3):
                task=monitor.begin(diag.job(diag.operation()),str(i),diag)
                task.report('PERSIST'); task.finish('SUCCESS')
            self.assertEqual(2,len(monitor.recent()))
            records,limited=RuntimeDiagnosticSink(folder).task_history()
            self.assertFalse(limited)
            self.assertEqual(['2','1','0'],[r['title'] for r in records])
            self.assertTrue(all(r['state']=='SUCCESS' for r in records))

    def test_failed_sink_does_not_break_job_monitor(self):
        class Broken:
            def append(self,record):
                raise OSError('Disk full')
        diag=Diagnostics(sink=Broken())
        task=Task(diag.job(diag.operation()),'Test',diag)
        for i in range(1000):
            task.report('APPLY',i,1000)
        task.finish('SUCCESS')
        self.assertEqual('SUCCESS',task.snapshot()['state'])
        self.assertLess(len(diag.records),10)


if __name__=='__main__':
    unittest.main()
