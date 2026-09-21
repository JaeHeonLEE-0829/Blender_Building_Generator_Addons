"""Explicit subscriptions; event payloads are copied at delivery boundaries."""
from collections import defaultdict
from copy import deepcopy


class EventBus:
    def __init__(self):
        self._subscribers=defaultdict(list)

    def subscribe(self, event, callback):
        self._subscribers[event].append(callback)
        def unsubscribe():
            self._subscribers[event].remove(callback)
        return unsubscribe

    def publish(self, event, payload):
        for callback in tuple(self._subscribers[event]):
            callback(deepcopy(payload))
