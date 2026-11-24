"""Whole three-building village import observations, not a p95/F25 benchmark."""
from pathlib import Path
import sys,json,time,tempfile,hashlib,uuid,os,traceback,statistics
from functools import wraps
ROOT=Path(__file__).resolve().parents[2];DRIVER=Path(__file__).read_bytes()
sys.path.insert(0,str(ROOT/'src'));sys.path.insert(0,str(Path(__file__).parent))
import bpy,building_creator
from performance_support import source_hash,PhaseProbe
SUPPORT_PATH=Path(__file__).with_name('performance_support.py');SUPPORT=SUPPORT_PATH.read_bytes()
from building_creator.blender import runtime,environment_runtime
from building_creator.operators import village as ops
from building_creator.blender.adapters.environment import load_environment,load_environment_plan
from building_creator.blender.adapters.city import load_city
from building_creator.blender.adapters.execution import load_blueprint,load_plan
from building_creator.blender.village_runtime import inventory,cleanup_new_unused
from building_creator.application.services.cache import PlanCache,ComponentCache
from building_creator.application.services.disk_cache import ManagedCache
from building_creator.application.services.building import BuildingService
from building_creator.application.commands import village
CODE=source_hash();NAME=next(s.name for s in bpy.data.scenes if s.get('bc_environment_document'));bpy.context.window.scene=bpy.data.scenes[NAME]
OUT=ROOT/'.local/environment-v1/a-foundation-089';recipe=ROOT/'.local/environment-v1/village-native-084-verified/village-a.bcvillage.json';recipe_hash=hashlib.sha256(recipe.read_bytes()).hexdigest()
probe=PhaseProbe();plan_hits={'hits':0,'misses':0,'puts':0};rows=[];calls=[];timings=[]
for target,name,label in [(BuildingService,'prepare','planning.building'),(village,'merge','planning.village_merge')]:
 original=getattr(target,name)
 def wrap(*a,_original=original,_label=label,**kw):
  start=time.perf_counter();cpu=time.process_time()
  try:return _original(*a,**kw)
  finally:probe.record(_label,start,cpu)
 setattr(target,name,wraps(original)(wrap))
get=PlanCache.get;put=PlanCache.put
@wraps(get)
def get_plan(self,*a,**kw):
 value=get(self,*a,**kw);plan_hits['hits' if value is not None else 'misses']+=1;return value
@wraps(put)
def put_plan(self,*a,**kw):plan_hits['puts']+=1;return put(self,*a,**kw)
PlanCache.get=get_plan;PlanCache.put=put_plan
modal=ops.BC_OT_village.modal
@wraps(modal)
def measured(self,context,event):
 start=time.perf_counter()
 try:return modal(self,context,event)
 finally:
  if event.type=='TIMER':calls.append(time.perf_counter()-start)
ops.BC_OT_village.modal=measured
building_creator.register()

def scene():return bpy.data.scenes[NAME]
def state():return tuple(scene().get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan'))
def counts():return {kind:len(getattr(bpy.data,kind)) for kind in inventory()}
def semantic(document):
 value=document.to_dict();value.pop('revision');return value
def begin(action,**kwargs):
 probe.reset();calls.clear();start=time.perf_counter();cpu=time.process_time();result=bpy.ops.building_creator.village(action=action,**kwargs);calls.append(time.perf_counter()-start)
 assert result=={'RUNNING_MODAL'},(action,result)
 task=next(iter(ops._active))._task
 return start,cpu,task

def end(mark):
 start,cpu,task=mark;snapshot=task.snapshot();assert snapshot['state']=='SUCCESS',snapshot
 assert len(calls)>1,'RNA did not invoke the registered modal instrumentation'
 return {'wall_seconds':time.perf_counter()-start,'process_cpu_seconds':time.process_time()-cpu,'task_timings':snapshot['timings'],'active_calls':probe.snapshot(),'operator_calls':list(calls),'operator_max_seconds':max(calls)}

def journey():
 baseline=state();initial_env=load_environment(scene());initial_city=load_city(scene());initial_components=load_environment_plan(scene()).components;old_designs=set(initial_city.data['designs']);source_counts=sorted(len(load_plan(bid).components) for bid in old_designs)
 assert source_counts==[123,123,139,139,477,477],source_counts
 with tempfile.TemporaryDirectory(prefix='bc-village-cost-',dir=OUT) as folder:
  for mode in ('none','disk','memory'):
   store=ManagedCache(Path(folder)/mode,reserve=0) if mode=='disk' else None
   runtime.plan_cache=PlanCache(max_entries=0 if mode!='memory' else 16);runtime.plan_cache.configure_disk(store,CODE)
   environment_runtime.tile_cache=ComponentCache(max_bytes=0 if mode!='memory' else 64*1024**2);environment_runtime.tile_cache.configure_disk(store,CODE)
   scene().cursor.location=(450,0,0)
   before=state();ids=inventory();mark=begin('IMPORT',filepath=str(recipe))
   while ops._active:yield
   preview=end(mark);assert before==state() and ids==inventory()
   start=time.perf_counter();assert bpy.ops.building_creator.village(action='CANCEL')=={'FINISHED'}
   cancel=time.perf_counter()-start;assert before==state() and ids==inventory()
   for index in range(2):
    before=state();ids=inventory();previous_env=load_environment(scene());previous_city=load_city(scene())
    mark=begin('IMPORT',filepath=str(recipe))
    while ops._active:yield
    prepare=end(mark);assert before==state()
    cache_before=dict(environment_runtime.tile_cache.metrics);hits=dict(plan_hits);resource_before=counts()
    mark=begin('APPLY')
    while ops._active:yield
    apply=end(mark);env=load_environment(scene());city=load_city(scene());added=set(env.data['villages'])-set(initial_env.data['villages']);assert len(added)==1
    vid=next(iter(added));new_designs=set(city.data['designs'])-old_designs
    assert len(new_designs)==3 and new_designs.isdisjoint(old_designs)
    component_counts=sorted(len(load_plan(bid).components) for bid in new_designs);assert component_counts==[123,139,477]
    row={'mode':mode,'observation':'cold' if index==0 else 'second_independent_import','preview':prepare,'apply':apply,
         'cache':{k:environment_runtime.tile_cache.metrics[k]-cache_before[k] for k in cache_before},'building_plan_cache':{k:plan_hits[k]-hits[k] for k in hits},
         'resource_before':resource_before,'resource_after':counts(),'component_counts':component_counts,'new_design_ids':sorted(new_designs),'preview_cancel_seconds':cancel,'first_preview':preview}
    mark=begin('DELETE',village_id=vid,remove_terrain=True)
    while ops._active:yield
    row['delete']=end(mark)
    restored_env=load_environment(scene());restored_city=load_city(scene())
    row['delete_authority_deltas']={name:[k for k in old.to_dict() if old.data[k]!=new.data.get(k)] for name,old,new in [('environment',previous_env,restored_env),('city',previous_city,restored_city)]}
    row['revision_before_after']={'environment':[previous_env.data['revision'],restored_env.data['revision']],'city':[previous_city.data['revision'],restored_city.data['revision']]}
    if semantic(restored_env)!=semantic(initial_env) or semantic(restored_city)!=semantic(initial_city):
     (OUT/'village-delete-failed-authority.json').write_text(json.dumps({'row':row,'original_environment':initial_env.to_dict(),'environment':restored_env.to_dict(),'original_city':initial_city.to_dict(),'city':restored_city.to_dict()},indent=2),encoding='utf8')
    assert semantic(restored_env)==semantic(initial_env) and semantic(restored_city)==semantic(initial_city),row['delete_authority_deltas']
    assert all(end==start+2 for start,end in row['revision_before_after'].values()),row['revision_before_after']
    assert load_environment_plan(scene()).components==initial_components
    # Record production deletion before test-only isolation cleanup.
    row['resource_after_delete']=counts();row['resource_delta_after_delete']={k:row['resource_after_delete'][k]-resource_before[k] for k in resource_before}
    cleanup_new_unused(ids)
    rows.append(row);print('VILLAGE_IMPORT_OBSERVATION',mode,index,prepare['wall_seconds'],apply['wall_seconds'],row['cache'],flush=True)
  assert semantic(load_environment(scene()))==semantic(initial_env) and semantic(load_city(scene()))==semantic(initial_city) and hashlib.sha256(recipe.read_bytes()).hexdigest()==recipe_hash
 assert source_hash()==CODE and Path(__file__).read_bytes()==DRIVER and SUPPORT_PATH.read_bytes()==SUPPORT
 path=OUT/('whole-village-observations-'+CODE[:12]+'-'+time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'-'+uuid.uuid4().hex[:6]+'.json')
 result={'source_sha256':CODE,'driver_sha256':hashlib.sha256(DRIVER).hexdigest(),'support_sha256':hashlib.sha256(SUPPORT).hexdigest(),'fixture_sha256':hashlib.sha256(Path(bpy.data.filepath).read_bytes()).hexdigest(),'recipe_sha256':recipe_hash,'samples':rows,
 'scope':'Functional diagnostic observations only: two independent imports per mode, each whole village has139/123/477 components and original scatter. Six-building/two-village archived base lacks approved facilities. NO p95, F25 or full event-loop claims. Phase probes overlap and must not be summed. Cache namespace shared but imported authority/design IDs intentionally fork each time. Delete/isolation cleanup measured/recorded separately; no render overlaps.'}
 path.with_suffix('.driver.py').write_bytes(DRIVER);path.with_suffix('.support.py').write_bytes(SUPPORT);path.write_text(json.dumps(result,indent=2),encoding='utf8');print('WHOLE_VILLAGE_REPORT',path,flush=True)
steps=journey();deadline=time.monotonic()+1200

def tick():
 try:
  if time.monotonic()>deadline:raise TimeoutError('Village observations')
  next(steps);return .01
 except StopIteration:
  building_creator.unregister();sys.stdout.flush();sys.stderr.flush();os._exit(0)
 except BaseException:
  traceback.print_exc();sys.stdout.flush();sys.stderr.flush();os._exit(1)
bpy.app.timers.register(tick,first_interval=1)
