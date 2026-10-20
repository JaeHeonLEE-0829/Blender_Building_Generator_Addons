"""Bounded immutable logical-plan cache; no Blender references or canonical writes."""
from collections import OrderedDict
from threading import RLock


class PlanCache:
    def __init__(self,max_entries=16,max_components=100000):
        self.max_entries=max_entries; self.max_components=max_components; self._entries=OrderedDict()
        self._lock=RLock()

    def get(self,key):
        with self._lock:
            value=self._entries.get(key)
            if value is not None:
                self._entries.move_to_end(key)
            return value

    def put(self,key,plan):
        with self._lock:
            if len(plan.components)>self.max_components:
                return
            self._entries[key]=plan; self._entries.move_to_end(key)
            while len(self._entries)>self.max_entries or sum(len(v.components) for v in self._entries.values())>self.max_components:
                self._entries.popitem(last=False)

    def clear(self):
        with self._lock:
            self._entries.clear()
