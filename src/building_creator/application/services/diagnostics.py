"""Explicit causal collection, bounded evidence, incidents and sanitized export."""
from collections import OrderedDict, deque
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
from threading import RLock
from time import monotonic_ns
from zipfile import ZIP_DEFLATED, ZipFile

from building_creator.core.contracts.diagnostics import DiagnosticContext, FORMAT_VERSION
from building_creator.core.values import canonical_json, digest, new_id
from building_creator.validation.schema import validate


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def sanitize(value):
    """Remove payload classes and absolute paths even inside exception messages."""
    denied = {'extensions', 'plugin_private', 'private_payload', 'blueprint', 'blend',
              'blend_file', 'texture', 'textures', 'source_asset', 'source_assets',
              'vertices', 'faces', 'password', 'token', 'secret', 'api_key',
              'plugin_data', 'plugin_payload', 'payload'}
    if isinstance(value, dict):
        if {'building_id', 'stage_graph', 'parameters', 'components'} <= value.keys():
            return {'building_id': value['building_id'], 'revision': value.get('revision'),
                    'blueprint_hash': digest(value), 'component_count': len(value['components']),
                    'full_blueprint_omitted': True}
        return {sanitize(str(k)): sanitize(v) for k, v in value.items()
                if str(k).lower() not in denied and not str(k).lower().startswith('private_')}
    if isinstance(value, (list, tuple)):
        return [sanitize(v) for v in value]
    if isinstance(value, str):
        value = re.sub(r'(?i)(?:[a-z]:[\\/]|\\\\)[^\r\n\t"<>|]*', '[path removed]', value)
        value = re.sub(r'(?<![a-zA-Z0-9:/])/[a-zA-Z0-9_.~-][^\s,;"\']*', '[path removed]', value)
        return value
    if value is None or type(value) in (bool, int, float):
        return value
    return '[non-JSON evidence omitted]'


def compact(value, depth=0):
    """Bound unstructured evidence before collection without changing caller data."""
    if depth > 8:
        return '[depth limit]'
    if isinstance(value, dict):
        result = {str(k): compact(v, depth + 1) for k, v in list(value.items())[:100]}
        if len(value) > 100:
            result['_omitted_fields'] = len(value) - 100
        return result
    if isinstance(value, (tuple, list)):
        result = [compact(v, depth + 1) for v in value[:100]]
        if len(value) > 100:
            result.append({'omitted_items': len(value) - 100})
        return result
    if isinstance(value, str):
        return value[:4096] + ('[truncated]' if len(value) > 4096 else '')
    if value is None or type(value) in (int, bool, float):
        return value
    raise TypeError('Diagnostic evidence must contain JSON values')


class Diagnostics:
    """Application collector. Sinks implement append(record) and optional recover().

    Critical records have a separate bounded cache, independent of trace eviction.
    Old persisted evidence ages out under explicit retention. Overflow is exposed in
    status/export, including when a failed sink makes some evidence memory-only.
    """

    def __init__(self, sink=None, enabled=True, capacity=512, max_incidents=128, asynchronous_io=False):
        if capacity < 1 or max_incidents < 1:
            raise ValueError('Diagnostic capacities must be positive')
        self.enabled = enabled
        self.session_id = new_id('ses')
        self.started_at = utc_now()
        self.sink = sink
        self._io=None
        self._pending_io=deque()
        if asynchronous_io and sink is not None:
            from concurrent.futures import ThreadPoolExecutor
            self._io=ThreadPoolExecutor(max_workers=1,thread_name_prefix='bc-diagnostic-storage')
        self.capacity = capacity
        self.max_incidents = max_incidents
        self._events = deque(maxlen=capacity)
        self._critical = OrderedDict()
        self._diagnostics = OrderedDict()
        self._incidents = OrderedDict()
        self._fingerprints = {}
        self._causes = {}
        self._sequence = 0
        self._lock = RLock()
        self.sink_failures = 0
        self.retired_evidence = 0
        self.last_operation = None
        self.last_outcome = None
        self.last_receipt = None
        self._counts = {'INFO': 0, 'WARNING': 0, 'ERROR': 0, 'CRITICAL': 0}
        if enabled and sink is not None and hasattr(sink, 'recover'):
            try:
                pending = sink.recover()
            except Exception as exc:  # optional storage boundary; never recursive logging
                self._sink_failed(exc)
                pending = []
            for prior in pending:
                context = self.operation(prior.get('context', {}).get('building_id'))
                did = self.report('BC.TXN.INCOMPLETE_PRIOR_SESSION', context, actual=prior)
                incident = self._incidents[self._causes[did]]
                incident['trigger'] = 'RECOVERY_DETECTED'
                self._persist(incident)

    def _sink_failed(self, exc):
        self.sink_failures += 1
        self.sink_error = type(exc).__name__

    def _persist(self, record):
        if self.sink is not None:
            try:
                self._poll_io()
                if self._io is None:self.sink.append(deepcopy(record))
                elif len(self._pending_io)>=self.capacity*4:
                    raise OSError('Diagnostic storage queue capacity reached')
                else:self._pending_io.append(self._io.submit(self.sink.append,deepcopy(record)))
            except Exception as exc:  # sink isolation is the D2 fail-safe boundary
                self._sink_failed(exc)

    def _poll_io(self):
        while self._pending_io and self._pending_io[0].done():
            future=self._pending_io.popleft()
            try:future.result()
            except Exception as exc:self._sink_failed(exc)

    def flush_steps(self):
        """Wait without holding the collector lock or the UI thread.

        The captured checkpoint preserves BEGIN-before-mutation and terminal
        journal ordering. Concurrent later observations do not extend the wait.
        Storage errors remain observational, exactly as with synchronous sinks.
        """
        with self._lock:
            checkpoint=self._pending_io[-1] if self._pending_io else None
        while checkpoint is not None and not checkpoint.done():yield
        with self._lock:self._poll_io()

    def close(self):
        if self._io is not None:
            self._io.shutdown(wait=True);self._io=None
        with self._lock:self._poll_io()

    def _stamp(self):
        self._sequence += 1
        return dict(sequence=self._sequence, timestamp_utc=utc_now(), monotonic_ns=monotonic_ns())

    def operation(self, building_id=None):
        context = DiagnosticContext(self.session_id, operation_id=new_id('op'), building_id=building_id)
        self.last_operation = context.operation_id
        self.trace('OPERATION.BEGIN', context, {})
        return context

    def job(self, context):
        child = context.child(job_id=new_id('job'), span_id=None, transaction_id=None)
        self.trace('JOB.BEGIN', child, {})
        return child

    def span(self, context, kind='SPAN.BEGIN'):
        child = context.child(span_id=new_id('spn'))
        self.trace(kind, child, {})
        return child

    def _context(self, context):
        value = context.to_dict() if isinstance(context, DiagnosticContext) else deepcopy(context)
        if value['session_id'] != self.session_id:
            raise ValueError('Context belongs to a different session')
        return value

    def emit(self, record):
        if not self.enabled:
            return None
        value = record.to_dict() if hasattr(record, 'to_dict') else deepcopy(record)
        validate(value, 'diagnostic')
        self._context(value['context'])
        with self._lock:
            if 'sequence' in value:
                self._sequence = max(self._sequence, value['sequence'])
            self._events.append(value)
            if value['record_type'] in {'TXN_JOURNAL', 'EXECUTION_RECEIPT'}:
                key = (value['record_type'], value.get('sequence', value.get('transaction_id')))
                self._critical[key] = value
                if len(self._critical) > self.capacity:
                    self._critical.popitem(last=False)
                    self.retired_evidence += 1
            if value['record_type'] == 'EXECUTION_RECEIPT':
                self.last_outcome = value['outcome']
                self.last_receipt = deepcopy(value)
            self._persist(value)
        return deepcopy(value)

    def trace(self, kind, context, details=None):
        if not self.enabled:
            return None
        with self._lock:
            return self.emit(dict(record_type='TRACE_EVENT', format_version=FORMAT_VERSION,
                                  **self._stamp(), event_kind=kind, context=self._context(context),
                                  details=compact(details or {})))

    def journal(self, state, context, details=None):
        if not self.enabled:
            return None
        with self._lock:
            ids = self._context(context)
            return self.emit(dict(record_type='TXN_JOURNAL', format_version=FORMAT_VERSION,
                                  **self._stamp(), state=state, context=ids,
                                  transaction_id=ids['transaction_id'], details=compact(details or {})))

    def report(self, code, context, expected=None, actual=None, severity='ERROR', cause=None, details=None):
        if not self.enabled:
            return None
        with self._lock:
            ids = self._context(context)
            dimensions = {k: v for k, v in ids.items() if k != 'component_id'}
            fingerprint = digest([code, severity, dimensions, cause])
            existing = self._fingerprints.get(fingerprint)
            if existing:
                record = self._diagnostics[existing]
                record['affected_count'] += 1
                record['suppressed_duplicates'] += 1
                sample = record['sample_component_ids']
                component = ids.get('component_id')
                if component and component not in sample and len(sample) < 20:
                    sample.append(component)
                self._counts[severity] += 1
                incident = self._incidents.get(self._causes.get(existing))
                if incident:
                    incident['affected_count'] += 1
                    self._persist(incident)
                self._persist(record)
                return existing
            stamp = self._stamp()
            stamp.pop('monotonic_ns')
            did = new_id('diag')
            record = dict(record_type='DIAGNOSTIC', format_version=FORMAT_VERSION,
                          diagnostic_id=did, **stamp, code=code, severity=severity,
                          result={'INFO': 'PASS', 'WARNING': 'WARN', 'ERROR': 'FAIL', 'CRITICAL': 'FAIL'}[severity],
                          context=ids, message_key=code, cause_diagnostic_id=cause,
                          expected=compact(expected), actual=compact(actual), affected_count=1,
                          sample_component_ids=[ids['component_id']] if 'component_id' in ids else [],
                          suppressed_duplicates=0, fingerprint=fingerprint, details=compact(details or {}))
            validate(record, 'diagnostic')
            self._diagnostics[did] = record
            self._fingerprints[fingerprint] = did
            self._counts[severity] += 1
            if len(self._diagnostics) > self.capacity:
                old_id, old = self._diagnostics.popitem(last=False)
                self._fingerprints.pop(old['fingerprint'], None)
                self._causes.pop(old_id, None)
                self.retired_evidence += 1
            self.emit(record)
            incident_id = self._causes.get(cause)
            if incident_id in self._incidents:
                incident = self._incidents[incident_id]
                if len(incident['diagnostic_ids']) < self.capacity:
                    incident['diagnostic_ids'].append(did)
                else:
                    incident['details']['retired_consequences'] = incident['details'].get('retired_consequences', 0) + 1
                incident['affected_count'] += 1
                ranks = ['INFO', 'WARNING', 'ERROR', 'CRITICAL']
                incident['severity'] = max((incident['severity'], severity), key=ranks.index)
                self._persist(incident)
            else:
                incident_id = self._incident(context, 'AUTO', did, severity)['incident_id']
            self._causes[did] = incident_id
            return did

    def _incident(self, context, trigger, root=None, severity='WARNING', details=None):
        record = dict(record_type='INCIDENT', format_version=FORMAT_VERSION,
                      incident_id=new_id('inc'), trigger=trigger, status='OPEN', severity=severity,
                      opened_at=utc_now(), closed_at=None, context=self._context(context),
                      root_diagnostic_id=root, diagnostic_ids=[root] if root else [],
                      affected_count=1, title_key='BC.INCIDENT.' + trigger, details=details or {})
        validate(record, 'diagnostic')
        self._incidents[record['incident_id']] = record
        if len(self._incidents) > self.max_incidents:
            old, _ = self._incidents.popitem(last=False)
            self._causes = {k: v for k, v in self._causes.items() if v != old}
            self.retired_evidence += 1
        self._persist(record)
        return deepcopy(record)

    def capture(self, context, manifests=None):
        with self._lock:
            return self._incident(context, 'USER_REPORTED', details={
                'recent_events': sanitize(list(self._events)),
                'manifests': sanitize(compact(manifests or {}))})

    def resolve(self, incident_id):
        with self._lock:
            incident = self._incidents[incident_id]
            incident.update(status='RESOLVED', closed_at=utc_now())
            self._persist(incident)

    @property
    def records(self):
        with self._lock:
            unique = OrderedDict()
            for record in [*self._events, *self._critical.values(), *self._diagnostics.values()]:
                key = (record['record_type'], record.get('diagnostic_id',
                       record.get('sequence', record.get('transaction_id'))))
                unique[key] = record
            return deepcopy(sorted(unique.values(), key=lambda r: r.get('sequence', self._sequence + 1)))

    @property
    def incidents(self):
        with self._lock:
            return deepcopy(list(self._incidents.values()))

    @property
    def status(self):
        return dict(session_id=self.session_id, last_operation=self.last_operation,
                    last_outcome=self.last_outcome, counts=dict(self._counts),
                    sink_failures=self.sink_failures, retired_evidence=self.retired_evidence,
                    health='DEGRADED' if self.sink_failures else
                    ('ERROR' if any(i['status'] == 'OPEN' and i['severity'] in {'ERROR', 'CRITICAL'}
                                    for i in self._incidents.values()) else 'OK'))

    def copy_report(self):
        lines = ['Building Creator diagnostic report', 'Session: ' + self.session_id,
                 'Health: ' + self.status['health'], 'Last outcome: ' + str(self.last_outcome),
                 'Sink failures: ' + str(self.sink_failures),
                 'Retired evidence under retention: ' + str(self.retired_evidence)]
        for incident in self.incidents:
            root = self._diagnostics.get(incident['root_diagnostic_id'], {})
            lines.append(f"{incident['severity']} {root.get('code', incident['trigger'])}: "
                         f"{incident['affected_count']} affected ({incident['incident_id']})")
        return '\n'.join(lines)

    def export(self, path, manifests=None, environment=None, addon_version='0.7.8',
               blender_version='unavailable', context=None):
        """Write only generated text evidence, never follow source paths or read assets."""
        entries = []

        def add(role, name, value, text=False):
            cleaned = sanitize(value)
            payload = (cleaned if text else canonical_json(cleaned)).encode('utf-8')
            entries.append((dict(role=role, relative_path=name,
                                 sha256=hashlib.sha256(payload).hexdigest(),
                                 size_bytes=len(payload), sanitized=True), payload))

        with self._lock:
            add('SESSION', 'session.json', dict(self.status, started_at=self.started_at))
            add('EVENTS', 'events.json', self.records)
            add('INCIDENTS', 'incidents.json', self.incidents)
            add('ENVIRONMENT', 'environment.json', compact(environment or {}))
            add('REPORT', 'report.txt', self.copy_report(), text=True)
            if context is not None:
                add('OPERATION', 'operation.json', self._context(context))
            if self.last_receipt is not None:
                add('EXECUTION_RECEIPT', 'receipt.json', self.last_receipt)
            roles = {'blueprint': 'BLUEPRINT_MANIFEST', 'plan': 'PLAN_MANIFEST',
                     'changeset': 'CHANGESET_MANIFEST', 'binding': 'BINDING_MANIFEST'}
            for key, role in roles.items():
                if key in (manifests or {}):
                    add(role, key + '_manifest.json', compact(manifests[key]))
            bundle = dict(
                **{'$schema': 'building-creator://schema/diagnostic-bundle/1.0'},
                bundle_format_version=FORMAT_VERSION, bundle_id=new_id('dbundle'),
                created_at=utc_now(), session_id=self.session_id, privacy_mode='DEFAULT_SANITIZED',
                source=dict(addon_version=addon_version, blender_version=blender_version,
                            diagnostic_schema_id='building-creator://schema/diagnostic/1.0'),
                incident_ids=[i['incident_id'] for i in self._incidents.values()],
                files=[entry for entry, _ in entries],
                redaction=dict(absolute_paths_removed=True, binary_assets_omitted=True,
                               full_blueprint_included=False,
                               notes=['Compact JSON evidence only; private payloads omitted.']),
                extensions={})
            validate(bundle, 'diagnostic-bundle')
        destination = Path(path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        with ZipFile(destination, 'w', compression=ZIP_DEFLATED) as archive:
            archive.writestr('manifest.json', canonical_json(bundle))
            for entry, payload in entries:
                archive.writestr(entry['relative_path'], payload)
        return bundle
