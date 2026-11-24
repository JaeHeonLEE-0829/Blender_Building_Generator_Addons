"""Plain-value query bridge for pure proposal workers.

The worker owns computation; the caller supplies each native query on its own
thread. There are no native references or callbacks inside queued requests.
Closing/cancelling cannot publish a late response into a completed proposal.
"""
from concurrent.futures import Future, TimeoutError
from queue import Queue, Empty
from threading import Event
from building_creator.application.services.transaction import Cancelled


class MainThreadQueries:
    def __init__(self, cancelled=lambda: False):
        self.cancelled = cancelled
        self.closed = Event()
        self.requests = Queue()

    def check(self):
        if self.closed.is_set() or self.cancelled():
            raise Cancelled('미리보기 계산 취소')

    def many(self, fence, points):
        return self.values(fence['ground_id'],fence['frame_id'],points)

    def values(self, operation, identity, points):
        """Ordered copied-coordinate batches; operation/identity are plain keys."""
        self.check()
        # No mutable fence/document, bpy object or callable crosses this queue.
        request = (operation, identity, tuple(tuple(p) for p in points))
        future = Future()
        self.requests.put((request, future))
        while True:
            self.check()
            try:
                return future.result(timeout=.025)
            except TimeoutError:
                pass

    def __call__(self, fence, point):
        return self.many(fence, [point])[0]

    def drain(self, handler, limit=4):
        """Call on the native-owning thread, keeping original query order/values."""
        for _ in range(limit):
            self.check()
            try:
                request, future = self.requests.get_nowait()
            except Empty:
                return
            try:
                result = handler(*request)
            except BaseException as error:
                future.set_exception(error)
            else:
                future.set_result(result)

    def close(self):
        self.closed.set()
        while True:
            try:
                _, future = self.requests.get_nowait()
            except Empty:
                return
            future.cancel()
