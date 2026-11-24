"""Asynchronous, immutable environment reads for display, never command authority.

Only raw Python strings cross the worker boundary. No native facts are cached.
Exact raw equality (including opaque scalar types/whitespace) owns each result.
"""
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from building_creator.core.environment import EnvironmentDocument


def _immutable(*args, **kwargs):
    raise TypeError('Display data is immutable; reload the authoritative document to edit')


class FrozenDict(dict):
    __setitem__ = __delitem__ = clear = pop = popitem = setdefault = update = __ior__ = _immutable

    def __deepcopy__(self, memo):
        return self


class FrozenList(list):
    __setitem__ = __delitem__ = append = clear = extend = insert = pop = remove = reverse = sort = __iadd__ = __imul__ = _immutable

    def __deepcopy__(self, memo):
        return self


def freeze(value):
    if isinstance(value, dict):
        return FrozenDict((k, freeze(v)) for k, v in value.items())
    if isinstance(value, list):
        return FrozenList(freeze(v) for v in value)
    return value


@dataclass(frozen=True)
class DisplayEnvironment:
    data: FrozenDict
    read_only: bool

    @property
    def building_id(self):
        return self.data['environment_id']


def read(raw):
    document = EnvironmentDocument.loads(raw)
    return DisplayEnvironment(freeze(document.data), document.read_only)


@dataclass(frozen=True)
class ReadState:
    status: str
    view: object = None
    error: str = ''


class DisplayReads:
    """Main-thread-owned slots; workers return values without publishing callbacks.

    Retain at most four scene slots / 32 million raw characters, or one larger input.
    That is a retention bound, not a claim about peak decoded Python memory.
    A changed/deleted slot can never receive a late result from its old future.
    """
    def __init__(self, reader=read, *, max_slots=4, raw_budget=32 * 1024 * 1024):
        self.reader = reader
        self.max_slots = max_slots
        self.raw_budget = raw_budget
        self.slots = OrderedDict()
        self.executor = None

    def request(self, key, raw):
        if raw is None or (isinstance(raw, str) and raw == ''):
            self.discard(key)
            return ReadState('EMPTY')
        if not isinstance(raw, str):
            self.discard(key)
            return ReadState('ERROR', error='환경 문서 원문은 문자열이어야 합니다. 손상된 값을 보존하고 편집을 차단합니다.')
        slot = self.slots.get(key)
        if slot is not None and slot['raw'] == raw:
            self.slots.move_to_end(key)
            return self._state(slot)
        self.discard(key)
        while self.slots and (len(self.slots) >= self.max_slots or
                sum(len(s['raw']) for s in self.slots.values()) + len(raw) > self.raw_budget):
            self.discard(next(iter(self.slots)))
        if self.executor is None:
            self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='bc-display-read')
        slot = {'raw': raw, 'future': self.executor.submit(self.reader, raw), 'state': ReadState('PENDING')}
        self.slots[key] = slot
        return self._state(slot)

    @staticmethod
    def _state(slot):
        future = slot.get('future')
        if future is not None and future.done():
            try:
                slot['state'] = ReadState('READY', future.result())
            except Exception as error:
                slot['state'] = ReadState('ERROR', error=str(error))
            slot['future'] = None
        return slot['state']

    def poll(self):
        changed = False
        for slot in self.slots.values():
            before = slot['state']
            changed |= self._state(slot) is not before
        return changed

    @property
    def pending(self):
        return any(s.get('future') is not None for s in self.slots.values())

    def discard(self, key):
        slot = self.slots.pop(key, None)
        if slot and slot.get('future') is not None:
            slot['future'].cancel()

    def close(self):
        for key in tuple(self.slots):
            self.discard(key)
        if self.executor:
            self.executor.shutdown(wait=False, cancel_futures=True)
            self.executor = None
