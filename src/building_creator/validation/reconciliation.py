"""Stable-identity and content evidence; never silently repair scene state."""
from collections import Counter


def reconcile(plan, bindings):
    issues=[]
    expected=plan.by_id
    counts=Counter(b['component_id'] for b in bindings)
    for key in sorted(expected):
        c=expected[key].payload['component']
        if c['state']['generation']=='DETACHED':
            continue
        if counts[key]==0:
            issues.append(('BC.BINDING.MISSING',key,1,0))
        elif counts[key]>1:
            issues.append(('BC.BINDING.DUPLICATE',key,1,counts[key]))
    for b in bindings:
        key=b['component_id']
        if key not in expected:
            if not b.get('detached'):
                issues.append(('BC.BINDING.ORPHAN',key,0,1))
        elif expected[key].payload['component']['state']['generation']!='DETACHED':
            if b.get('plan_hash') != expected[key].hash:
                issues.append(('BC.BINDING.STALE',key,expected[key].hash,b.get('plan_hash')))
            if b.get('actual_hash') != b.get('realized_hash'):
                issues.append(('BC.EXTERNAL_EDIT.CONFLICT',key,b.get('realized_hash'),b.get('actual_hash')))
    return issues
