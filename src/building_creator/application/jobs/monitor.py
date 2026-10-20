"""Bounded, thread-safe observations of jobs; never part of a Blueprint."""
from collections import deque
from copy import deepcopy
from threading import Event, RLock
from time import monotonic


def observe(callback, stage, **values):
    """An optional observer must never change generation success or output."""
    if callback is not None:
        try:
            callback(stage, **values)
        except Exception:
            pass


class Task:
    def __init__(self, context, title, diagnostics=None, clock=monotonic):
        self.context = context
        self.title = title
        self.diagnostics = diagnostics
        self.clock = clock
        self.cancelled = Event()
        self._lock = RLock()
        self._start = self._stage_start = clock()
        self._updated = self._start
        self._end = None
        self._state = 'RUNNING'
        self._stage = 'QUEUED'
        self._label = ''
        self._completed = self._total = None
        self._timings = {}
        self._slow_calls = deque(maxlen=12)
        self._message = ''
        self._trace('TASK.BEGIN', {'title': title})

    def _trace(self, kind, details):
        if self.diagnostics is not None:
            try:
                self.diagnostics.trace(kind, self.context, details)
            except Exception:
                pass

    def report(self, stage, completed=None, total=None, label=''):
        with self._lock:
            if self._end is not None:
                return
            now = self.clock()
            if stage != self._stage:
                self._timings[self._stage] = self._timings.get(self._stage, 0) + now-self._stage_start
                self._stage_start = now
                self._stage = stage
                self._trace('TASK.STAGE', {'stage': stage})
            self._completed, self._total = completed, total
            self._label = str(label)[:160]
            self._updated = now

    def request_cancel(self):
        with self._lock:
            if self._end is None:
                self.cancelled.set()
                self._state = 'CANCELLING'

    def slow_call(self, label, seconds):
        if seconds >= .1:
            with self._lock:
                self._slow_calls.append({'label': label, 'seconds': round(seconds, 4)})

    def finish(self, state, message=''):
        with self._lock:
            if self._end is not None:
                return
            self._end = self.clock()
            self._timings[self._stage] = self._timings.get(self._stage, 0) + self._end-self._stage_start
            self._state = state
            self._message = str(message)[:1000]
            self._trace('TASK.FINISH', self.snapshot())

    def snapshot(self):
        with self._lock:
            now = self._end if self._end is not None else self.clock()
            timings = dict(self._timings)
            if self._end is None:
                timings[self._stage] = timings.get(self._stage, 0) + now-self._stage_start
            return {'operation_id': self.context.operation_id, 'session_id': self.context.session_id,
                    'building_id': self.context.building_id, 'title': self.title,
                    'state': self._state, 'stage': self._stage, 'label': self._label,
                    'completed': self._completed, 'total': self._total,
                    'elapsed': round(now-self._start, 3),
                    'stage_elapsed': round(now-self._stage_start, 3),
                    'since_update': round(now-self._updated, 3),
                    'timings': {k: round(v, 3) for k, v in timings.items()},
                    'slow_calls': deepcopy(list(self._slow_calls)), 'message': self._message}


class TaskMonitor:
    def __init__(self, capacity=32):
        self._tasks = deque(maxlen=capacity)
        self._lock = RLock()

    def begin(self, context, title, diagnostics=None):
        task = Task(context, title, diagnostics)
        with self._lock:
            self._tasks.append(task)
        return task

    def recent(self):
        with self._lock:
            return [task.snapshot() for task in reversed(self._tasks)]

    def active(self):
        with self._lock:
            return next((t for t in reversed(self._tasks)
                         if t.snapshot()['state'] in ('RUNNING', 'CANCELLING')), None)

    def cancel(self):
        task = self.active()
        if task is not None:
            task.request_cancel()


def format_tasks(records):
    lines = ['Building Creator · 작업 기록 / Task history']
    for item in records:
        lines.extend(['', f"{item['title']} · {item['state']} · {item['elapsed']:.3f}s",
                      'Session: '+str(item.get('session_id', '')),
                      'Operation: '+str(item.get('operation_id', '')),
                      'Building: '+str(item.get('building_id', ''))])
        lines.extend(f"  {stage}: {seconds:.3f}s" for stage, seconds in item.get('timings', {}).items())
        lines.extend(f"  Main-thread call: {call['label']} {call['seconds']:.3f}s"
                     for call in item.get('slow_calls', []))
        if item.get('message'):
            lines.append(item['message'])
    return '\n'.join(lines)
