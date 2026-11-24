"""Stable-identity and content evidence; never silently repair scene state."""
from collections import Counter
from time import perf_counter


def reconcile(plan, bindings):
    steps=reconcile_steps(plan,bindings)
    while True:
        try:next(steps)
        except StopIteration as done:return done.value


def reconcile_steps(plan,bindings,time_budget=.006):
    """Same evidence and order, with cooperative pauses between components.

    Time affects scheduling only. No plan, input, identity or diagnostic changes.
    Callers must discard the iterator if the observed scene changes.
    """
    issues=[]
    expected=plan.by_id
    counts=Counter(b['component_id'] for b in bindings)
    states={}; hashes={};started=perf_counter()
    for key in sorted(expected):
        c=expected[key].component
        states[key]=c['state']['generation']
        if c['state']['generation']=='DETACHED':
            continue
        hashes[key]=expected[key].hash
        if counts[key]==0:
            issues.append(('BC.BINDING.MISSING',key,1,0))
        elif counts[key]>1:
            issues.append(('BC.BINDING.DUPLICATE',key,1,counts[key]))
        if perf_counter()-started>=time_budget:
            yield
            started=perf_counter()
    for b in bindings:
        key=b['component_id']
        if key not in expected:
            if not b.get('detached'):
                issues.append(('BC.BINDING.ORPHAN',key,0,1))
        elif states[key]!='DETACHED':
            if b.get('plan_hash') != hashes[key]:
                issues.append(('BC.BINDING.STALE',key,hashes[key],b.get('plan_hash')))
            if b.get('actual_hash') != b.get('realized_hash'):
                issues.append(('BC.EXTERNAL_EDIT.CONFLICT',key,b.get('realized_hash'),b.get('actual_hash')))
        if perf_counter()-started>=time_budget:
            yield
            started=perf_counter()
    return issues
