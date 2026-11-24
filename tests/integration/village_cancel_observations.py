"""Two whole-village cancellation diagnostics; no performance acceptance/p95."""
from pathlib import Path
import sys,time,os,json,hashlib,traceback,uuid
ROOT=Path(__file__).resolve().parents[2];DRIVER=Path(__file__).read_bytes()
sys.path.insert(0,str(ROOT/'src'));sys.path.insert(0,str(Path(__file__).parent))
import bpy,building_creator
from performance_support import source_hash,PhaseProbe
SUPPORT=Path(__file__).with_name('performance_support.py').read_bytes();CODE=source_hash()
from building_creator.blender import runtime
from building_creator.blender.adapters.environment import EnvironmentAdapter,load_environment,load_environment_plan
from building_creator.blender.adapters.city import CityAdapter,load_city
from building_creator.blender.adapters.execution import load_plan
from building_creator.blender.village_runtime import inventory
from building_creator.operators import village as ops
from building_creator.validation.reconciliation import reconcile
OUT=ROOT/'.local/environment-v1/a-foundation-089'
NAME=next(s.name for s in bpy.data.scenes if s.get('bc_environment_document'));bpy.context.window.scene=bpy.data.scenes[NAME]
recipe=ROOT/'.local/environment-v1/village-native-084-verified/village-a.bcvillage.json'
probe=PhaseProbe();rows=[];calls=[];callback_rows=[];phase='';requested=None;request_api=None;request_cpu=None;request_active={};environment_before=set()
def scene():return bpy.data.scenes[NAME]
def state():return tuple(scene().get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan'))
def request():
 global requested,request_api,request_cpu,request_active
 request_active=probe.snapshot();requested=time.perf_counter();request_cpu=time.process_time();next(iter(ops._active))._task.request_cancel();request_api=time.perf_counter()-requested
original_apply=EnvironmentAdapter.apply
def applied(self,*a,**kw):
 result=original_apply(self,*a,**kw)
 if phase=='AFTER_ENVIRONMENT_MUTATION' and requested is None and any(o.get('bc_environment_component') and o.as_pointer() not in environment_before for o in scene().objects):request()
 return result
EnvironmentAdapter.apply=applied
original_modal=ops.BC_OT_village.modal
def modal(self,context,event):
 start=time.perf_counter()
 try:return original_modal(self,context,event)
 finally:
  if event.type=='TIMER':
   seconds=time.perf_counter()-start;calls.append(seconds);callback_rows.append({'callback':'modal','seconds':seconds})
ops.BC_OT_village.modal=modal
original_cancel=ops.BC_OT_village.cancel
def native_cancel(self,context):
 start=time.perf_counter()
 try:return original_cancel(self,context)
 finally:
  seconds=time.perf_counter()-start;calls.append(seconds);callback_rows.append({'callback':'cancel','seconds':seconds})
ops.BC_OT_village.cancel=native_cancel
from building_creator.blender import village_runtime
for target,name,label in ((village_runtime,'cleanup_new_unused','cleanup.import_resources'),(village_runtime,'discard_source','cleanup.building_sources'),(EnvironmentAdapter,'snapshot_signature','validation.rollback_environment'),(CityAdapter,'snapshot_signature','validation.rollback_city')):
 original=getattr(target,name)
 def observed(*a,_original=original,_label=label,**kw):
  start=time.perf_counter();cpu=time.process_time()
  try:return _original(*a,**kw)
  finally:probe.record(_label,start,cpu)
 setattr(target,name,observed)
building_creator.register()
def journey():
 global phase,requested,environment_before
 city=load_city(scene());assert sorted(len(load_plan(bid).components) for bid in city.data['designs'])==[123,123,139,139,477,477]
 scene().cursor.location=(450,0,0)
 for selected in ('BEFORE_APPLY','AFTER_ENVIRONMENT_MUTATION'):
  phase='';before=state();resources=inventory();env=load_environment(scene());plan=load_environment_plan(scene());city=load_city(scene())
  assert bpy.ops.building_creator.village(action='IMPORT',filepath=str(recipe))=={'RUNNING_MODAL'}
  while ops._active:yield
  assert state()==before and inventory()==resources
  phase=selected;requested=None;environment_before={o.as_pointer() for o in scene().objects if o.get('bc_environment_component')};calls.clear();callback_rows.clear();probe.reset();start=time.perf_counter()
  assert bpy.ops.building_creator.village(action='APPLY')=={'RUNNING_MODAL'}
  calls.append(time.perf_counter()-start);callback_rows.append({'callback':'invoke','seconds':calls[-1]});task=next(iter(ops._active))._task
  if phase=='BEFORE_APPLY':request()
  while ops._active:yield
  restored=time.perf_counter();active=probe.snapshot();cpu=time.process_time()-request_cpu
  if phase=='AFTER_ENVIRONMENT_MUTATION':assert len(calls)>1,'No callbacks observed after actual environment mutation'
  assert requested is not None and task.snapshot()['state']=='CANCELLED',task.snapshot()
  assert state()==before,'Exact raw authority/plan restoration failed'
  external=time.perf_counter();assert inventory()==resources,'Blender resource residue';inventory_seconds=time.perf_counter()-external
  external=time.perf_counter()
  assert not reconcile(plan,EnvironmentAdapter(scene()).bindings(env.building_id))
  assert not reconcile(city.plan(env.data.get('frames')),CityAdapter(scene()).bindings(city.building_id))
  reconciliation_seconds=time.perf_counter()-external
  rows.append({'phase':phase,'total_seconds':restored-start,'request_api_seconds':request_api,'request_to_restored':restored-requested,
   'restore_process_cpu_seconds':cpu,'external_inventory_seconds':inventory_seconds,'external_reconciliation_seconds':reconciliation_seconds,
   'request_to_external_verification':time.perf_counter()-requested,'active_calls':active,'rollback_active_calls':{k:{f:v[f]-request_active.get(k,{}).get(f,0) for f in v} for k,v in active.items()},'operator_calls':list(calls),'callback_rows':list(callback_rows),'operator_max_seconds':max(calls),
   'callback_coverage':{label:sum(r['callback']==label for r in callback_rows) for label in ('invoke','modal','cancel')},
   'resource_counts':{k:len(v) for k,v in resources.items()},'task':task.snapshot(),'exact_raw_and_all_resource_inventory_restored':True})
  assert bpy.ops.building_creator.village(action='CANCEL')=={'FINISHED'}
  assert state()==before and inventory()==resources
  print('VILLAGE_CANCEL',phase,rows[-1]['request_to_restored'],rows[-1]['operator_max_seconds'],flush=True)
 assert source_hash()==CODE and Path(__file__).read_bytes()==DRIVER and Path(__file__).with_name('performance_support.py').read_bytes()==SUPPORT
 path=OUT/('whole-village-cancel-'+CODE[:12]+'-'+time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'-'+uuid.uuid4().hex[:6]+'.json')
 report={'source_sha256':CODE,'driver_sha256':hashlib.sha256(DRIVER).hexdigest(),'support_sha256':hashlib.sha256(SUPPORT).hexdigest(),
  'fixture_sha256':hashlib.sha256(Path(bpy.data.filepath).read_bytes()).hexdigest(),'samples':rows,
  'scope':'Two functional diagnostic cancellations, one before apply and one after actual environment mutation following three complete building sources. NOT cold/20-repetition p95 or F25. Exact raw documents/plans, every resource ID, actual environment/city reconciliation. Invocation/modal/cancel hooks are installed, with actual callback coverage reported per row. Early cancellation may finish before any measured TIMER/cancel hook; observed maxima are NOT an all-callback/event-loop bound. Source disposal active calls may exceed these observed hooks; no150ms acceptance claim. Nested callback/active times overlap. Earlier drivers had no native cancel hook. Process CPU is not per-thread. No render/other test overlap.'}
 path.with_suffix('.driver.py').write_bytes(DRIVER);path.with_suffix('.support.py').write_bytes(SUPPORT);path.write_text(json.dumps(report,indent=2),encoding='utf8');print('VILLAGE_CANCEL_REPORT',path,flush=True)
steps=journey();deadline=time.monotonic()+600
def tick():
 try:
  if time.monotonic()>deadline:raise TimeoutError('Village cancellation diagnostic')
  next(steps);return .01
 except StopIteration:
  building_creator.unregister();sys.stdout.flush();sys.stderr.flush();os._exit(0)
 except BaseException:
  traceback.print_exc();sys.stdout.flush();sys.stderr.flush();os._exit(1)
bpy.app.timers.register(tick,first_interval=1)
