"""Per-user diagnostic storage, bounded JSONL rotation and durable open journals.

This adapter does not touch Blender project data. Construction performs no I/O;
the Application collector owns the fail-safe boundary around append/recover.
"""
import json
import os
from pathlib import Path
import shutil
from threading import RLock

from building_creator.core.values import canonical_json, validate_id


def default_log_folder():
    base = os.environ.get('LOCALAPPDATA') or os.environ.get('XDG_STATE_HOME')
    return (Path(base) if base else Path.home() / '.local' / 'state') / 'BuildingCreator' / 'diagnostics'


class RuntimeDiagnosticSink:
    def __init__(self, root=None, max_bytes=2_000_000, segments=4, max_sessions=8,
                 max_pending=256):
        self.root = Path(root) if root is not None else default_log_folder()
        self.root = self.root.resolve()
        for parent in Path(__file__).resolve().parents:
            if (parent / 'ARCHITECTURE.md').is_file() and (parent / 'src').is_dir():
                if self.root == parent or parent in self.root.parents:
                    raise ValueError('Runtime diagnostic storage must be outside the repository')
                break
        if min(max_bytes, segments, max_sessions, max_pending) < 1:
            raise ValueError('Storage limits must be positive')
        self.max_bytes = max_bytes
        self.segments = segments
        self.max_sessions = max_sessions
        self.max_pending = max_pending
        self._lock = RLock()

    def _atomic(self, path, value):
        temporary = path.with_suffix(path.suffix + '.tmp')
        with temporary.open('w', encoding='utf-8', newline='\n') as handle:
            handle.write(canonical_json(value))
            handle.flush()
            os.fsync(handle.fileno())
        temporary.replace(path)

    def _read_pending(self, folder):
        path = folder / 'pending.json'
        return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}

    def _rotate(self, path, incoming):
        if not path.exists() or path.stat().st_size + incoming <= self.max_bytes:
            return
        oldest = path.with_name(path.name + '.' + str(self.segments - 1))
        if oldest.exists():
            oldest.unlink()
        for index in range(self.segments - 2, 0, -1):
            older = path.with_name(path.name + '.' + str(index))
            if older.exists():
                older.replace(path.with_name(path.name + '.' + str(index + 1)))
        if self.segments > 1:
            path.replace(path.with_name(path.name + '.1'))
        else:
            path.unlink()

    def _prune(self, active):
        sessions = self.root / 'sessions'
        folders = sorted((p for p in sessions.iterdir() if p.is_dir() and not p.is_symlink()),
                         key=lambda p: p.stat().st_mtime_ns)
        for folder in [p for p in folders if p != active][:max(0, len(folders) - self.max_sessions)]:
            # Keep an explicit retention accounting record before removing old evidence.
            pending = self._read_pending(folder)
            marker = self.root / 'retention.json'
            counts = json.loads(marker.read_text(encoding='utf-8')) if marker.exists() else {
                'retired_sessions': 0, 'retired_incomplete_transactions': 0}
            counts['retired_sessions'] += 1
            counts['retired_incomplete_transactions'] += len(pending)
            self._atomic(marker, counts)
            resolved = folder.resolve()
            if resolved.parent != sessions.resolve() or not resolved.name.startswith('ses_'):
                raise ValueError('Unsafe session retention target')
            shutil.rmtree(resolved)

    def append(self, record):
        from building_creator.application.services.diagnostics import sanitize

        session = validate_id(record['context']['session_id'], 'ses')
        with self._lock:
            folder = self.root / 'sessions' / session
            folder.mkdir(parents=True, exist_ok=True)
            new_session=not (folder/'session.json').exists()
            if new_session:
                self._atomic(folder / 'session.json', {'session_id': session, 'format_version': '1.0.0'})
            sanitized = sanitize(record)
            payload = (canonical_json(sanitized) + '\n').encode('utf-8')
            if len(payload) > self.max_bytes:
                raise OSError('Record exceeds configured diagnostic segment capacity')
            journal = record['record_type'] == 'TXN_JOURNAL'
            pending = self._read_pending(folder) if journal else None
            if journal and record['state'] == 'BEGIN':
                if len(pending) >= self.max_pending and record['transaction_id'] not in pending:
                    raise OSError('Open-journal storage capacity reached')
                pending[record['transaction_id']] = sanitized
                self._atomic(folder / 'pending.json', pending)
            filename = 'incidents.jsonl' if record['record_type'] == 'INCIDENT' else 'events.jsonl'
            path = folder / filename
            self._rotate(path, len(payload))
            with path.open('ab') as handle:
                handle.write(payload)
                handle.flush()
                # BEGIN is already durable in pending.json before this append.
                # The next terminal journal fsync also flushes this buffered row.
                if (journal and record['state']!='BEGIN') or record.get('severity') in {'ERROR', 'CRITICAL'}:
                    os.fsync(handle.fileno())
            if journal:
                if record['state'] in {'COMMIT', 'ROLLBACK_COMPLETE'}:
                    pending.pop(record['transaction_id'], None)
                elif record['state'] in {'ROLLBACK_BEGIN', 'ROLLBACK_FAILED'}:
                    pending[record['transaction_id']] = sanitized
                if record['state']!='BEGIN':self._atomic(folder / 'pending.json', pending)
            if new_session:self._prune(folder)

    def recover(self):
        """Unfinished transactions only; observation never attempts scene rollback."""
        with self._lock:
            sessions = self.root / 'sessions'
            if not sessions.exists():
                return []
            pending = []
            for folder in sorted(sessions.iterdir()):
                if not folder.is_dir() or folder.is_symlink():
                    continue
                try:
                    pending.extend(self._read_pending(folder).values())
                except (json.JSONDecodeError, UnicodeError):
                    pending.append({'context': {}, 'state': 'UNREADABLE_JOURNAL',
                                    'session_folder': folder.name})
            return pending

    def task_history(self,limit=64,max_read_bytes=8_000_000):
        """Read bounded summaries from the existing journal on explicit user request."""
        result=[]; seen=set(); consumed=0; limited=False
        sessions=self.root/'sessions'
        if not sessions.exists():
            return result,False
        folders=sorted((p for p in sessions.iterdir() if p.is_dir() and not p.is_symlink()),
                       key=lambda p:p.stat().st_mtime_ns,reverse=True)
        for folder in folders[:self.max_sessions]:
            for path in sorted(folder.glob('events.jsonl*'),key=lambda p:p.stat().st_mtime_ns,reverse=True):
                if path.is_symlink() or not path.is_file():
                    continue
                size=path.stat().st_size
                if consumed+size>max_read_bytes:
                    return result,True
                consumed+=size
                # A concurrently appended final line may be incomplete; retain all complete records.
                for line in reversed(path.read_bytes().splitlines()):
                    try:
                        record=json.loads(line)
                    except (ValueError,UnicodeError):
                        limited=True
                        continue
                    if record.get('event_kind')!='TASK.FINISH':
                        continue
                    summary=record.get('details',{})
                    key=summary.get('operation_id')
                    if key and key not in seen and {'title','state','elapsed'}<=summary.keys():
                        result.append(summary); seen.add(key)
                        if len(result)>=limit:
                            return result,True
        return result,limited


DiagnosticStorage = RuntimeDiagnosticSink
