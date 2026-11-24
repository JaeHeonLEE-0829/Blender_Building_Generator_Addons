"""Native cancellation, real post-mutation rollback and resource-inventory timing.

Archived 100-building terrain/scatter scene; not the approved facility-complete F100.
--profile is diagnostic only. Default is cold + 20 repetitions per phase.
"""
from pathlib import Path
import sys,time,json,os,traceback,uuid,math,cProfile,pstats
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'));sys.path.insert(0,str(Path(__file__).parent))
import bpy,building_creator
from building_creator.blender import runtime
from building_creator.operators import city as operations
from building_creator.blender.adapters.city import load_city,CityAdapter
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.environment_city import EnvironmentCityAdapter
from building_creator.blender.village_runtime import inventory
from building_creator.validation.reconciliation import reconcile
from performance_support import source_hash,PhaseProbe
CODE=source_hash();DRIVER=Path(__file__).read_bytes();profiled='--profile' in sys.argv;count=3 if profiled else 20
OUT=ROOT/'.local/environment-v1/performance';OUT.mkdir(parents=True,exist_ok=True)
path=OUT/('cancel-100-'+CODE[:12]+'-'+time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'-'+uuid.uuid4().hex[:6]+'.json')
probe=PhaseProbe();profiler=cProfile.Profile();batches=[];requested=False;mutation=False;request_clock=None
request_seconds=0.;ack_seconds=None
request_active={};request_cpu=0.
line_times={};line_active={}
def line_trace(frame,event,arg):
    file=frame.f_code.co_filename.replace('\\','/')
    if not ((file.endswith('/adapters/environment.py') and frame.f_code.co_name=='restore_steps') or
            (file.endswith('/adapters/city.py') and frame.f_code.co_name=='restore')):return None
    key=id(frame);now=time.perf_counter()
    if key in line_active:
        line,started=line_active[key];entry=line_times.setdefault(file+':'+str(line),{'seconds':0.,'max':0.,'calls':0})
        elapsed=now-started;entry['seconds']+=elapsed;entry['max']=max(entry['max'],elapsed);entry['calls']+=1
    if event=='return':line_active.pop(key,None)
    else:line_active[key]=(frame.f_lineno,now)
    return line_trace
modal=operations.BC_OT_city_change.modal;apply=EnvironmentAdapter.apply;begin=EnvironmentAdapter.begin

def request():
    global requested,request_clock,request_seconds,request_active,request_cpu
    request_active=probe.snapshot();request_cpu=time.process_time()
    request_clock=time.perf_counter();requested=True;next(iter(operations._changing))._task.request_cancel()
    request_seconds=time.perf_counter()-request_clock

def observed_begin(self,context):
    result=begin(self,context)
    if not mutation and not requested:request()
    return result
EnvironmentAdapter.begin=observed_begin

for target,name,label in ((EnvironmentAdapter,'snapshot_signature','validation.rollback_environment'),
                          (CityAdapter,'snapshot_signature','validation.rollback_city'),
                          (EnvironmentAdapter,'_release','cleanup.environment_snapshot'),
                          (CityAdapter,'_release','cleanup.city_snapshot')):
    original=getattr(target,name)
    def active(*args,_original=original,_label=label,**kwargs):
        start=time.perf_counter();cpu=time.process_time()
        try:return _original(*args,**kwargs)
        finally:probe.record(_label,start,cpu)
    setattr(target,name,active)
def observed_apply(self,change,context):
    global mutation,requested,request_clock
    result=apply(self,change,context)
    if mutation and not requested:
        request()
    return result
EnvironmentAdapter.apply=observed_apply
def measured(self,context,event):
    global ack_seconds
    start=time.perf_counter();stage=self._task.snapshot()['stage']
    if profiled and requested:profiler.enable();sys.settrace(line_trace)
    try:return modal(self,context,event)
    finally:
        if profiled:sys.settrace(None);profiler.disable()
        if requested and ack_seconds is None and self._task.snapshot()['stage']=='ROLLBACK':
            ack_seconds=time.perf_counter()-request_clock
        if event.type=='TIMER':batches.append({'stage':stage,'after':self._task.snapshot()['stage'],'seconds':time.perf_counter()-start})
operations.BC_OT_city_change.modal=measured
building_creator.register();NAME=next(s.name for s in bpy.data.scenes if s.get('bc_environment_document'))
bpy.context.window.scene=bpy.data.scenes[NAME]
def scene():return bpy.data.scenes[NAME]
def state():return tuple(scene().get(k) for k in ('bc_city_document','bc_environment_document','bc_environment_plan'))
def drain():
    while runtime._inspection is not None or runtime._pending or runtime._pending_cities or runtime._pending_environments:runtime.inspect_pending()
rows=[];cold=[]
def journey():
    global requested,mutation,request_clock,ack_seconds
    runtime.lifecycle();drain()
    city=load_city(scene());pid=min(city.data['placements'],key=lambda k:sum(v*v for v in city.data['placements'][k]['position'][:2]))
    for phase in ('APPLY','AFTER_MUTATION'):
        for i in range(count+1):
            before=state();resources=inventory();env=load_environment(scene());plan=load_environment_plan(scene());city=load_city(scene())
            p=city.data['placements'][pid];requested=False;request_clock=None;ack_seconds=None;mutation=phase=='AFTER_MUTATION';batches.clear();probe.reset()
            started=time.perf_counter();cpu=time.process_time()
            assert bpy.ops.building_creator.city_change(action='MOVE',placement_id=pid,position=(p['position'][0]+.2,*p['position'][1:]),yaw=p['yaw'])=={'RUNNING_MODAL'}
            job=next(iter(operations._changing));task=job._task
            while operations._changing and not requested:
                yield
            received=request_clock
            while operations._changing:yield
            restored=time.perf_counter();assert requested and state()==before and task.snapshot()['state']=='CANCELLED',(phase,task.snapshot())
            restored_active=probe.snapshot();restore_cpu=time.process_time()-request_cpu
            rollback_active={k:{field:v[field]-request_active.get(k,{}).get(field,0) for field in v}
                             for k,v in restored_active.items()}
            inventory_start=time.perf_counter();assert resources==inventory(),'Rollback resource residue'
            inventory_seconds=time.perf_counter()-inventory_start;validation_start=time.perf_counter()
            assert not reconcile(plan,EnvironmentAdapter(scene()).bindings(env.building_id))
            assert not reconcile(city.plan(env.data.get('frames')),CityAdapter(scene()).bindings(city.building_id))
            row={'phase':phase,'request_api_seconds':request_seconds,'request_to_rollback_stage':ack_seconds,
                 'request_to_restored':restored-received,'external_inventory_seconds':inventory_seconds,
                 'restore_cpu_seconds':restore_cpu,'rollback_active_calls':rollback_active,
                 'active_calls_through_restoration':restored_active,
                 'external_reconciliation_seconds':time.perf_counter()-validation_start,
                 'request_to_external_verification':time.perf_counter()-received,'total':restored-started,'cpu_seconds':time.process_time()-cpu,
                 'batches':list(batches),'active_calls':probe.snapshot(),'resource_counts':{k:len(v) for k,v in resources.items()},'task':task.snapshot()}
            (cold if i==0 else rows).append(row)
            print('CANCEL_SAMPLE',phase,i,row['request_to_restored'],max(b['seconds'] for b in batches),flush=True)
    assert source_hash()==CODE
    values=sorted(b['seconds'] for r in rows for b in r['batches'])
    result={'source_sha256':CODE,'benchmark_script_sha256':__import__('hashlib').sha256(DRIVER).hexdigest(),
            'profiled':profiled,'samples_per_phase':count,'cold':cold,'samples':rows,
            'fixture_sha256':__import__('hashlib').sha256(Path(bpy.data.filepath).read_bytes()).hexdigest(),
            'scope':'Archived 100-building scene, no approved facilities; operator calls only; actual resource inventory and reconciliation checked.',
            'main_thread':{'max':max(values),'p95':values[math.ceil(len(values)*.95)-1] if not profiled else None},
            'diagnostic_line_times':line_times if profiled else {}}
    path.write_text(json.dumps(result,indent=2),encoding='utf8')
    path.with_suffix('.driver.py').write_bytes(DRIVER)
    if profiled:
        with path.with_suffix('.profile.txt').open('w') as stream:pstats.Stats(profiler,stream=stream).sort_stats('cumtime').print_stats(65)
    print('CANCEL_REPORT',path,result['main_thread'],flush=True)
steps=journey()
def tick():
    try:next(steps);return .008
    except StopIteration:os._exit(0)
    except Exception:
        error=traceback.format_exc();path.with_suffix('.error.txt').write_text(error);print(error,flush=True);os._exit(1)
bpy.app.timers.register(tick,first_interval=.5)
