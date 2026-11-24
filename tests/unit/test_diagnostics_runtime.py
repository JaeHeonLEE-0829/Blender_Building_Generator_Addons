"""D2 causal, persistence-fault, privacy and observation regressions."""
import hashlib
import json
from pathlib import Path
import random
import sys
import tempfile
from threading import Thread
import unittest
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))

from building_creator.application.services.diagnostics import Diagnostics, sanitize, utc_now
from building_creator.blender.persistence.diagnostics import RuntimeDiagnosticSink
from building_creator.core.contracts.diagnostics import DiagnosticContext, ExecutionReceipt
from building_creator.core.values import digest, new_id, stable_id
from building_creator.validation.schema import validate


class FailingSink:
    def append(self, record):
        raise OSError('Injected storage failure')


class DiagnosticRuntimeTests(unittest.TestCase):
    def test_slow_disk_yields_before_mutation_and_preserves_journal_order(self):
        from threading import Event
        from types import SimpleNamespace
        from time import sleep,monotonic
        from building_creator.application.services.transaction import BuildingTransaction
        from building_creator.core.contracts.generation import GenerationPlan,PlannedComponent,PlanDiffService
        gate=Event();written=[]
        class Sink:
            def append(self,record):
                if record.get('state')=='BEGIN':gate.wait(2)
                written.append(record)
        class Adapter:
            begun=False
            def snapshot(self,owner):return None
            def begin(self,context):
                assert any(r.get('state')=='BEGIN' for r in written)
                self.begun=True
            def apply(self,*args):pass
            def bindings(self,owner):return [{'component_id':part.component_id,'plan_hash':part.hash,'actual_hash':'x','realized_hash':'x'}]
            def persist(self,*args):pass
            def commit(self,*args):pass
        diag=Diagnostics(sink=Sink(),asynchronous_io=True);adapter=Adapter()
        document=SimpleNamespace(building_id=new_id('bldg'),hash=digest('source'))
        part=PlannedComponent.create({'component_id':new_id('cmp'),'state':{'generation':'GENERATED'}},{'kind':'TEST'})
        plan=GenerationPlan(document.building_id,document.hash,(part,));before=plan.hash
        steps=BuildingTransaction(adapter,diag).execute_steps(document,None,plan,PlanDiffService().diff(None,plan),diag.operation())
        try:
            for _ in range(20):
                item=next(steps)
                if item['stage']=='JOURNAL':break
            self.assertFalse(adapter.begun)
            start=monotonic();diag.trace('UI.RESPONSIVE',diag.operation());self.assertLess(monotonic()-start,.2)
            gate.set()
            while True:
                try:next(steps);sleep(.001)
                except StopIteration:break
        finally:gate.set();diag.close()
        self.assertTrue(adapter.begun)
        self.assertEqual(['BEGIN','COMMIT'],[r['state'] for r in written if r['record_type']=='TXN_JOURNAL'])
        self.assertEqual(before,plan.hash)

    def test_asynchronous_storage_failure_remains_observational(self):
        diag=Diagnostics(sink=FailingSink(),asynchronous_io=True)
        diag.trace('TEST',diag.operation());diag.close()
        self.assertGreater(diag.sink_failures,0)
        self.assertEqual('DEGRADED',diag.status['health'])

    def test_explicit_transfer_to_worker_and_main_thread(self):
        diagnostics = Diagnostics()
        operation = diagnostics.operation(new_id('bldg'))
        context = diagnostics.span(diagnostics.job(operation)).child(transaction_id=new_id('txn'))
        copied = DiagnosticContext.from_dict(context.to_dict())
        worker = Thread(target=lambda: diagnostics.trace('JOB.CALCULATED', copied, {'count': 10}))
        worker.start()
        worker.join()
        diagnostics.journal('BEGIN', copied)
        diagnostics.journal('COMMIT', copied)
        records = diagnostics.records
        self.assertEqual(records[-1]['context']['operation_id'], operation.operation_id)
        self.assertEqual(records[-3]['context'], copied.to_dict())
        self.assertEqual([r['sequence'] for r in records], sorted({r['sequence'] for r in records}))
        self.assertNotEqual(operation, context)
        with self.assertRaises(ValueError):
            context.child(session_id=new_id('ses'))

    def test_records_are_readable_by_runtime_validator(self):
        diagnostics = Diagnostics()
        context = diagnostics.operation().child(transaction_id=new_id('txn'))
        diagnostics.journal('BEGIN', context)
        did = diagnostics.report('BC.BINDING.MISSING', context, expected=10, actual=9)
        receipt = ExecutionReceipt(context, 'ROLLED_BACK',
                                   dict(requested=10, applied=9, skipped=0, failed=1),
                                   dict(attempted=True, succeeded=True), utc_now(), utc_now(), 1.5,
                                   diagnostic_ids=[did])
        diagnostics.emit(receipt)
        diagnostics.journal('ROLLBACK_COMPLETE', context)
        for record in [*diagnostics.records, *diagnostics.incidents]:
            validate(record, 'diagnostic')

    def test_receipt_cannot_claim_success_for_partial_apply(self):
        context = DiagnosticContext(new_id('ses'), transaction_id=new_id('txn'))
        with self.assertRaises(ValueError):
            ExecutionReceipt(context, 'SUCCESS', dict(requested=10, applied=9, skipped=0, failed=0),
                             dict(attempted=False, succeeded=None), utc_now(), utc_now(), 0)

    def test_sink_failure_preserves_memory_and_generation_inputs(self):
        source = {'seed': 19, 'components': [stable_id('cmp', 1)]}
        before = digest(source)
        diagnostics = Diagnostics(sink=FailingSink())
        context = diagnostics.operation()
        diagnostics.report('BC.GEN.POSTCONDITION_FAILED', context, actual=source)
        self.assertGreater(diagnostics.sink_failures, 0)
        self.assertTrue(diagnostics.incidents)
        self.assertEqual(digest(source), before)
        self.assertEqual(diagnostics.status['health'], 'DEGRADED')

    def test_diagnostic_storm_keeps_one_root_and_bounded_samples(self):
        diagnostics = Diagnostics(capacity=32)
        context = diagnostics.operation()
        root = diagnostics.report('BC.ASSET.MISSING', context)
        for i in range(500):
            diagnostics.report('BC.BINDING.MISSING', context.child(component_id=stable_id('cmp', i)), cause=root)
        self.assertEqual(len(diagnostics.incidents), 1)
        incident = diagnostics.incidents[0]
        self.assertEqual(incident['root_diagnostic_id'], root)
        self.assertEqual(incident['affected_count'], 501)
        consequences = [r for r in diagnostics.records if r.get('cause_diagnostic_id') == root]
        self.assertEqual(len(consequences), 1)
        self.assertEqual(consequences[0]['affected_count'], 500)
        self.assertEqual(consequences[0]['suppressed_duplicates'], 499)
        self.assertEqual(len(consequences[0]['sample_component_ids']), 20)

    def test_trace_eviction_does_not_erase_root_or_journal(self):
        diagnostics = Diagnostics(capacity=8)
        context = diagnostics.operation().child(transaction_id=new_id('txn'))
        diagnostics.journal('BEGIN', context)
        root = diagnostics.report('BC.TXN.PARTIAL_APPLY', context)
        for _ in range(100):
            diagnostics.trace('WORK.STEP', context)
        self.assertTrue(any(r.get('diagnostic_id') == root for r in diagnostics.records))
        self.assertTrue(any(r.get('state') == 'BEGIN' for r in diagnostics.records))
        self.assertLessEqual(len(diagnostics.records), 24)

    def test_manual_capture_freezes_context_and_does_not_alias(self):
        diagnostics = Diagnostics(capacity=4)
        context = diagnostics.operation()
        manifests = {'plan': {'count': 10}}
        captured = diagnostics.capture(context, manifests)
        manifests['plan']['count'] = 5
        for _ in range(10):
            diagnostics.trace('WORK.STEP', context)
        self.assertEqual(captured['trigger'], 'USER_REPORTED')
        self.assertEqual(captured['details']['manifests']['plan']['count'], 10)
        self.assertEqual(len(captured['details']['recent_events']), 1)
        captured['status'] = 'RESOLVED'
        self.assertEqual(diagnostics.incidents[0]['status'], 'OPEN')

    def test_interruption_survives_segment_rotation_and_recovers(self):
        with tempfile.TemporaryDirectory() as temporary:
            sink = RuntimeDiagnosticSink(temporary, max_bytes=2048, segments=2)
            diagnostics = Diagnostics(sink=sink)
            context = diagnostics.operation().child(transaction_id=new_id('txn'))
            diagnostics.journal('BEGIN', context)
            for i in range(80):
                diagnostics.trace('WORK.STEP', context, {'step': i})
            recovered = Diagnostics(sink=RuntimeDiagnosticSink(temporary))
            self.assertEqual(recovered.incidents[0]['trigger'], 'RECOVERY_DETECTED')
            self.assertEqual(sink.recover()[0]['transaction_id'], context.transaction_id)
            diagnostics.journal('ROLLBACK_COMPLETE', context)
            self.assertEqual(sink.recover(), [])
            folder = Path(temporary) / 'sessions' / context.session_id
            self.assertLessEqual(len(list(folder.glob('events.jsonl*'))), 2)

    def test_failed_rollback_remains_recovery_evidence(self):
        with tempfile.TemporaryDirectory() as temporary:
            sink = RuntimeDiagnosticSink(temporary)
            diagnostics = Diagnostics(sink=sink)
            context = diagnostics.operation().child(transaction_id=new_id('txn'))
            diagnostics.journal('BEGIN', context)
            diagnostics.journal('ROLLBACK_BEGIN', context)
            diagnostics.journal('ROLLBACK_FAILED', context)
            self.assertEqual(sink.recover()[0]['state'], 'ROLLBACK_FAILED')

    def test_committed_journal_is_not_reported_as_incomplete(self):
        with tempfile.TemporaryDirectory() as temporary:
            sink = RuntimeDiagnosticSink(temporary)
            diagnostics = Diagnostics(sink=sink)
            context = diagnostics.operation().child(transaction_id=new_id('txn'))
            diagnostics.journal('BEGIN', context)
            diagnostics.journal('COMMIT', context)
            self.assertEqual(Diagnostics(sink=sink).incidents, [])

    def test_session_retention_is_bounded_and_accounted(self):
        with tempfile.TemporaryDirectory() as temporary:
            sink = RuntimeDiagnosticSink(temporary, max_sessions=2)
            for _ in range(4):
                Diagnostics(sink=sink).operation()
            self.assertEqual(len(list((Path(temporary) / 'sessions').iterdir())), 2)
            retention = json.loads((Path(temporary) / 'retention.json').read_text())
            self.assertEqual(retention['retired_sessions'], 2)

    def test_runtime_location_cannot_be_inside_repository(self):
        with self.assertRaises(ValueError):
            RuntimeDiagnosticSink(Path(__file__).resolve().parents[2] / 'logs')

    def test_sanitized_bundle_contains_no_private_payload_or_source_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            diagnostics = Diagnostics()
            context = diagnostics.operation()
            diagnostics.trace('ASSET.READ', context, {
                'error': r'Failed C:\Users\someone\secret\asset.blend',
                'plugin_private': {'secret': 'DO_NOT_EXPORT'},
                'extensions': {'vendor': 'PRIVATE_EXTENSION'},
                'unix_path': '/home/someone/project/source.png'})
            destination = Path(temporary) / 'bundle.zip'
            bundle = diagnostics.export(destination, manifests={'plan': {'count': 10}})
            validate(bundle, 'diagnostic-bundle')
            with ZipFile(destination) as archive:
                for item in bundle['files']:
                    payload = archive.read(item['relative_path'])
                    self.assertEqual(hashlib.sha256(payload).hexdigest(), item['sha256'])
                    self.assertEqual(len(payload), item['size_bytes'])
                text = '\n'.join(archive.read(name).decode('utf-8') for name in archive.namelist())
                for secret in ('someone', 'DO_NOT_EXPORT', 'PRIVATE_EXTENSION', 'asset.blend', 'source.png'):
                    self.assertNotIn(secret, text)
                self.assertFalse(any(n.endswith(('.blend', '.png')) for n in archive.namelist()))

    def test_observation_preserves_canonical_data_and_random_progression(self):
        def build(enabled):
            random.seed(42)
            source = {'seed': 42, 'profile': 'Apartment'}
            diagnostic = Diagnostics(enabled=enabled)
            context = diagnostic.operation()
            values = []
            for i in range(20):
                values.append((stable_id('cmp', i), random.random()))
                diagnostic.trace('GEN.COMPONENT', context, {'index': i})
            return digest(source), digest(values)
        self.assertEqual(build(False), build(True))

    def test_unknown_or_invalid_record_does_not_get_silently_swallowed(self):
        diagnostics = Diagnostics()
        with self.assertRaises(ValueError):
            diagnostics.emit({'record_type': 'UNKNOWN'})

    def test_raw_blueprint_is_reduced_to_manifest_even_if_passed_as_evidence(self):
        blueprint = {'building_id': new_id('bldg'), 'stage_graph': {},
                     'parameters': {'private_note': 'SENSITIVE'}, 'components': {}}
        sanitized = sanitize(blueprint)
        self.assertTrue(sanitized['full_blueprint_omitted'])
        self.assertNotIn('SENSITIVE', json.dumps(sanitized))
        self.assertEqual(sanitized['blueprint_hash'], digest(blueprint))


if __name__ == '__main__':
    unittest.main()
