"""Exact native allocation receipts, scoped to synchronous transaction steps.

Never infer ownership from a global before/after difference or an object name.
The session UID prevents a deleted ID's reused address from adopting user data.
"""
from contextvars import ContextVar
from contextlib import contextmanager
from functools import wraps

_owners=ContextVar('bc_native_allocation_owners',default=())

class ResourceOwner:
    def __init__(self):self.ids={}
    def record(self,kind,value):self.ids.setdefault(kind,set()).add((value.as_pointer(),value.session_uid))
    def owns(self,kind,value):return (value.as_pointer(),value.session_uid) in self.ids.get(kind,())

def created(kind,value):
    for owner in _owners.get():owner.record(kind,value)
    return value

def current_owns(kind,value):return any(owner.owns(kind,value) for owner in _owners.get())

@contextmanager
def scope(owner):
    token=_owners.set((*_owners.get(),owner))
    try:yield
    finally:_owners.reset(token)

def owned_method(method):
    @wraps(method)
    def run(self,*args,**kwargs):
        with scope(self._created_resources):return method(self,*args,**kwargs)
    return run

def owned_steps(method):
    @wraps(method)
    def run(*args,**kwargs):
        owner=ResourceOwner();steps=method(*args,**kwargs)
        try:
            while True:
                with scope(owner):
                    try:item=next(steps)
                    except StopIteration as done:return done.value
                # No allocation owner leaks across a modal yield into another
                # user's action/handler or an unrelated native transaction.
                yield item
        finally:
            with scope(owner):steps.close()
    return run
