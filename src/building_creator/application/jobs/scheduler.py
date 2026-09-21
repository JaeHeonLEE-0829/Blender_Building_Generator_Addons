"""Copied-data jobs with explicit causal context and main-thread mutation queue."""
from concurrent.futures import ThreadPoolExecutor
from queue import Queue, Empty
import threading
from building_creator.core.values import new_id


class JobScheduler:
    def __init__(self, workers=2):
        self.pool=ThreadPoolExecutor(max_workers=workers,thread_name_prefix='bc-pure')
        self.queue=Queue()
        self.closed=False

    def submit(self, context, compute, apply):
        if self.closed:
            raise RuntimeError('Scheduler is closed')
        ctx=context.child(job_id=new_id('job'),span_id=new_id('spn'))
        future=self.pool.submit(compute,ctx)
        future.add_done_callback(lambda done:self.queue.put((ctx,done,apply)))
        return future

    def drain(self, budget=4):
        if threading.current_thread() is not threading.main_thread():
            raise RuntimeError('Apply requires main thread')
        for _ in range(budget):
            try:
                ctx,future,apply=self.queue.get_nowait()
            except Empty:
                break
            apply(ctx,future)

    def close(self):
        self.closed=True
        self.pool.shutdown(wait=False,cancel_futures=True)
