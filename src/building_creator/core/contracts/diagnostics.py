"""Version 1.0 observational values; no domain state or concrete sinks."""
from dataclasses import asdict, dataclass, replace
import json

from building_creator.core.values import canonical_json, validate_id


FORMAT_VERSION = '1.0.0'
OUTCOMES = frozenset(('SUCCESS', 'NO_CHANGE', 'DEGRADED', 'FAILED', 'CANCELLED',
                      'ROLLED_BACK', 'RECOVERED'))


@dataclass(frozen=True)
class DiagnosticContext:
    session_id: str
    operation_id: str = None
    job_id: str = None
    span_id: str = None
    transaction_id: str = None
    building_id: str = None
    stage_id: str = None
    component_id: str = None

    def __post_init__(self):
        prefixes = ('ses', 'op', 'job', 'spn', 'txn', 'bldg', 'stg', 'cmp')
        for (key, value), prefix in zip(asdict(self).items(), prefixes):
            if value is not None or key == 'session_id':
                validate_id(value, prefix)

    def child(self, **ids):
        if 'session_id' in ids and ids['session_id'] != self.session_id:
            raise ValueError('A child must retain its session')
        return replace(self, **ids)

    def to_dict(self):
        return {key: value for key, value in asdict(self).items() if value is not None}

    @classmethod
    def from_dict(cls, value):
        return cls(**value)


@dataclass(frozen=True, init=False)
class DiagnosticValue:
    """Immutable JSON value; copied on access to prevent observer aliasing."""
    _json: str
    RECORD_TYPE = None

    def __init__(self, **fields):
        context = fields.get('context')
        if isinstance(context, DiagnosticContext):
            fields['context'] = context.to_dict()
        if self.RECORD_TYPE:
            fields['record_type'] = self.RECORD_TYPE
            fields.setdefault('format_version', FORMAT_VERSION)
        object.__setattr__(self, '_json', canonical_json(fields))

    def to_dict(self):
        return json.loads(self._json)


class TraceEvent(DiagnosticValue):
    RECORD_TYPE = 'TRACE_EVENT'


class DiagnosticRecord(DiagnosticValue):
    RECORD_TYPE = 'DIAGNOSTIC'


class Incident(DiagnosticValue):
    RECORD_TYPE = 'INCIDENT'


class TransactionJournalEvent(DiagnosticValue):
    RECORD_TYPE = 'TXN_JOURNAL'


class DiagnosticBundle(DiagnosticValue):
    """Schema-compatible diagnostic bundle manifest value."""


class ExecutionReceipt(DiagnosticValue):
    RECORD_TYPE = 'EXECUTION_RECEIPT'

    def __init__(self, context, outcome, changes, rollback, started_at, finished_at,
                 duration_ms, diagnostic_ids=(), sample_component_ids=(), **fields):
        if outcome not in OUTCOMES:
            raise ValueError('Unknown transaction outcome')
        context_data = context.to_dict() if isinstance(context, DiagnosticContext) else context
        if not context_data.get('transaction_id'):
            raise ValueError('Receipt requires transaction context')
        if set(changes) != {'requested', 'applied', 'skipped', 'failed'}:
            raise ValueError('Receipt requires complete accounting')
        if any(type(n) is not int or n < 0 for n in changes.values()):
            raise ValueError('Receipt counts must be nonnegative integers')
        if changes['applied'] + changes['skipped'] + changes['failed'] != changes['requested']:
            raise ValueError('Receipt does not account for requested changes')
        if outcome in {'SUCCESS', 'NO_CHANGE'} and changes['failed']:
            raise ValueError('Failed changes cannot produce a successful receipt')
        super().__init__(context=context_data, transaction_id=context_data['transaction_id'],
                         outcome=outcome, changes=changes, rollback=rollback,
                         started_at=started_at, finished_at=finished_at, duration_ms=duration_ms,
                         diagnostic_ids=list(dict.fromkeys(diagnostic_ids)),
                         sample_component_ids=list(dict.fromkeys(sample_component_ids))[:50],
                         **fields)
