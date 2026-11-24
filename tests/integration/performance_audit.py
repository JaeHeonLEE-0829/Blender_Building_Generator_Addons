"""Evaluate immutable raw runs against the user's actual accepted limits."""
from pathlib import Path
from datetime import datetime,timezone
import sys,json,uuid
from performance_support import ROOT,source_hash,GOALS,ACCEPTED,MAIN

folder=ROOT/'.local/environment-v1/performance'
code=source_hash();selected={};cancellation_runs=[]
# The two private runners briefly overlapped; these runs are correctness evidence
# only. Retain the raw files and explicitly exclude their latency statistics.
excluded={
    'move-25-6f3d3d9e9dc5-20261022T231048Z-8b6fbe.json':'Overlapped private village reopening; serial rerun required',
    'move-3-c066d23dff6d-20261021T112907Z-0377b8.json':'Overlapped a private material benchmark; rerun serially',
    'material-3-c066d23dff6d-20261021T112831Z-8f36e2.json':'Overlapped private move/brush benchmarks; rerun serially',
}
expected={'move-3','brush-3','material-3','move-25','brush-25','material-25','move-100','brush-100','material-100','move-400'}
for path in sorted(folder.glob('*.json')):
    label=path.name.split('-'+code[:12]+'-',1)[0]
    # Older cancellation reports also used diagnostic suffixes. Their full
    # source hash and phase counts in the payload remain authoritative.
    if path.name in excluded or (label not in expected and not path.name.startswith('cancel-100-')):
        continue
    d=json.loads(path.read_bytes())
    if not isinstance(d,dict):continue  # Auxiliary invocation/GC trace arrays, not run reports.
    if (d.get('source_sha256')==code and path.name.startswith('cancel-100-') and
            not d.get('profiled') and d.get('samples_per_phase',0)>=20):
        phases={r['phase']:sum(s['phase']==r['phase'] for s in d['samples']) for r in d['samples']}
        complete=phases.get('APPLY',0)>=20 and phases.get('AFTER_MUTATION',0)>=20
        main=d['main_thread']
        cancellation_runs.append({'raw_file':str(path.relative_to(ROOT)),
                                  'samples_per_phase':phases,'main_thread':main,
                                  'passes':complete and main['max']<=.15 and main['p95']<=.15})
    if d.get('source_sha256')!=code or not d.get('formal') or d.get('profiled') or d.get('sample_count',0)<20:continue
    if label in expected:
        selected[label]=(path,d)
rows=[]
for label,(path,d) in sorted(selected.items()):
    failures=[k for k,v in d['statistics'].items() if v['p95']>ACCEPTED[k]]
    if d['main_thread']['p95']>MAIN['accepted_p95']:failures.append('main_thread.p95')
    if d['main_thread']['max']>MAIN['accepted_max']:failures.append('main_thread.max')
    cancellation=[t[-1] if isinstance(t,(list,tuple)) else t for c in d.get('cancellation',[]) for t in c['batches']]
    if max(cancellation,default=0)>MAIN['accepted_max'] and 'main_thread.max' not in failures:
        failures.append('cancellation.main_thread.max')
    rows.append({'label':label,'raw_file':str(path.relative_to(ROOT)),'fixture_sha256':d['fixture_sha256'],
                 'statistics':d['statistics'],'main_thread':d['main_thread'],'failures':failures,
                 'interactive_gate':label!='move-400','passes':not failures and d['correctness_checks_passed'],
                 'cold':{k:d['cold'][k] for k in d['statistics']},'memory_bytes':d['memory_bytes'],
                 'cpu_seconds':d['total_process_cpu_seconds'],'wall_seconds':d['measurement_wall_seconds'],
                 'plant_instances':d.get('plant_instances'),'buildings':d['buildings']})
result={'source_sha256':code,'original_targets':GOALS,'accepted_limits':ACCEPTED,'main_thread_limits':MAIN,
        'missing':sorted(expected-set(selected)),'excluded_raw_runs':excluded,'runs':rows,
        'repeated_cancellation':cancellation_runs,
        'archived_operator_timing_passed':not(expected-set(selected)) and bool(cancellation_runs) and
            all(r['passes'] for r in rows if r['interactive_gate']) and all(r['passes'] for r in cancellation_runs),
        'performance_gate_passed':False,'facility_complete_fixtures_verified':False,
        'scope':'Archived incomplete timing fixtures only. Repeated cancellation failures remain failures even when the normal command runner has one faster cancellation. Complete approved fixed fixtures/event-loop coverage are still absent; the full performance gate stays open.'}
for out in sorted(folder.glob(f'audit-{code[:12]}-*.json'),reverse=True):
    if json.loads(out.read_bytes())==result:
        break
else:
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    out=folder/f'audit-{code[:12]}-{stamp}-{uuid.uuid4().hex[:6]}.json'
    with out.open('x') as handle:json.dump(result,handle,indent=2)
print('PERFORMANCE_AUDIT',out,'PASSED',result['performance_gate_passed'],'MISSING',result['missing'])
for row in rows:print(row['label'],{k:round(v['p95'],3) for k,v in row['statistics'].items()},'main_max_ms',round(row['main_thread']['max']*1000,1),'failed',row['failures'])
