"""Real archived input: verified sparse reads, mixed formats and local updates.

Pure planning, cold plus20 warm; no Blender edits/render or F acceptance.
"""
from pathlib import Path
import sys,time,json,tempfile,hashlib,uuid,math,statistics,ctypes
ROOT=Path(__file__).resolve().parents[2];DRIVER=Path(__file__).read_bytes()
sys.path.insert(0,str(ROOT/'src'));sys.path.insert(0,str(Path(__file__).parent))
import bpy
from performance_support import source_hash
from building_creator.application.services.cache import ComponentCache
from building_creator.application.services.disk_cache import ManagedCache
from building_creator.application.services import disk_cache,tile_transport
from building_creator.core.values import digest
from building_creator.core.contracts.generation import PlanDiffService
from building_creator.generators.environment import EnvironmentGenerator
from building_creator.application.commands.environment import height_stroke
from building_creator.blender.adapters.environment import load_environment,load_environment_plan
CODE=source_hash();scene=next(s for s in bpy.data.scenes if s.get('bc_environment_document'));env=load_environment(scene);saved=load_environment_plan(scene)
raw=tuple(scene.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan'));before=env.dumps();io={};atomic=disk_cache._atomic;index_read=ManagedCache._read

def memory():
 from ctypes import wintypes
 class Counters(ctypes.Structure):
  _fields_=[('cb',wintypes.DWORD),('faults',wintypes.DWORD)]+[(k,ctypes.c_size_t) for k in ('peak_working_set','working_set','peak_paged','paged','peak_nonpaged','nonpaged','pagefile','peak_pagefile','private')]
 c=Counters();c.cb=ctypes.sizeof(c);handle=ctypes.windll.kernel32.GetCurrentProcess;handle.restype=wintypes.HANDLE
 query=ctypes.windll.psapi.GetProcessMemoryInfo;query.argtypes=[wintypes.HANDLE,ctypes.c_void_p,wintypes.DWORD];query(handle(),ctypes.byref(c),c.cb)
 return {k:getattr(c,k) for k in ('peak_working_set','working_set','private')}
def count_atomic(path,data):
 io['metadata_writes']+=1;io['metadata_write_bytes']+=len(json.dumps(data,sort_keys=True).encode());return atomic(path,data)
def count_index(self):
 io['index_reads']+=1;io['index_read_bytes']+=(self.root/'index.json').stat().st_size;return index_read(self)
disk_cache._atomic=count_atomic;ManagedCache._read=count_index
reports=[]
with tempfile.TemporaryDirectory(prefix='bc-mixed-measure-') as folder:
 io.update(metadata_writes=0,metadata_write_bytes=0,index_reads=0,index_read_bytes=0)
 store=ManagedCache(Path(folder)/'packed',reserve=0);seed=ComponentCache();seed.configure_disk(store,CODE)
 started=time.perf_counter();cpu=time.process_time();plan=EnvironmentGenerator(seed).generate(env)
 assert plan.hash==saved.hash
 setup={'wall_seconds':time.perf_counter()-started,'cpu_seconds':time.process_time()-cpu,'work':dict(seed.metrics)}
 values={k:v for k,(v,_) in seed._entries.items()};keys=list(values)
 by_token={digest(['environment-tile-v1',CODE,k]):k for k in keys};cross=[]
 for relative,entry in store._read()['entries'].items():
  if relative.endswith('.tilepack'):cross.append(by_token[tile_transport.members(entry['key'])[0]])
 mixed_store=ManagedCache(Path(folder)/'mixed',reserve=0);mixed=ComponentCache(max_bytes=0);mixed.configure_disk(mixed_store,CODE)
 with mixed.read_session():
  for key in keys[:3]:mixed.put(key,values[key])
 for key in keys[3:6]:mixed.put(key,values[key])
 def lookup(cache,selected):
  with cache.read_session():
   for key in selected:
    value,mode=cache.lookup(key);assert mode=='disk' and value.hash==values[key].hash
  return {}
 gid=next(iter(env.data['grounds']));desired=height_stroke(env,gid,(8,8),6,.25);desired_raw=desired.dumps();expected=None
 def update(cache,seeded):
  planner=EnvironmentGenerator(cache)
  if seeded:planner.seed(env,saved)
  p=planner.generate(desired)
  return p,dict(planner.metrics)
 for label,owner,selected,seeded in [('sparse-one',store,keys[:1],None),('cross-bundles',store,cross,None),('full-input',store,keys,None),('mixed-three-packed-three-legacy',mixed_store,keys[:6],None),('seeded-local-update',store,None,True),('unseeded-updated-input',store,None,False)]:
  samples=[];cold=None;cache=ComponentCache(max_bytes=0);cache.configure_disk(owner,CODE)
  for i in range(21):
   prior=dict(cache.metrics);before_io=dict(io);mem=memory();start=time.perf_counter();cpu=time.process_time()
   if selected is not None:work=lookup(cache,selected)
   else:
    actual,work=update(cache,seeded)
    if expected is None:expected=actual
    assert actual.hash==expected.hash and PlanDiffService().diff(saved,actual)==PlanDiffService().diff(saved,expected)
   wall=time.perf_counter()-start;used=time.process_time()-cpu;delta={k:cache.metrics[k]-prior[k] for k in prior}
   row={'wall_seconds':wall,'cpu_seconds':used,'cache':delta,'work':work,'memory_before':mem,'memory_after':memory(),'metadata_io':{k:io[k]-before_io[k] for k in io},'read_amplification':delta['bytes_read']/delta['transport_bytes'] if delta['transport_bytes'] else None}
   assert not cache._pack_data and not list((owner.root/'leases').iterdir())
   if i==0:cold=row
   else:samples.append(row)
  stats={k:{'median':statistics.median(s[k] for s in samples),'p95':sorted(s[k] for s in samples)[18],'max':max(s[k] for s in samples)} for k in ('wall_seconds','cpu_seconds')}
  reports.append({'case':label,'samples_per_case':20,'cold':cold,'samples':samples,'statistics':stats});print('CACHE_WORKLOAD',label,stats,flush=True)
 assert env.dumps()==before and desired.dumps()==desired_raw and raw==tuple(scene.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan'))
assert source_hash()==CODE and Path(__file__).read_bytes()==DRIVER
out=ROOT/'.local/environment-v1/a-foundation-089'/('mixed-workloads-'+CODE[:12]+'-'+time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'-'+uuid.uuid4().hex[:6]+'.json')
report={'source_sha256':CODE,'driver_sha256':hashlib.sha256(DRIVER).hexdigest(),'fixture_sha256':hashlib.sha256(Path(bpy.data.filepath).read_bytes()).hexdigest(),'input_hash':env.hash,'plan_hash':saved.hash,'setup':setup,'cases':reports,'scope':'Archived100-site input, incomplete facilities. Pure lookups/full/local planning; no whole import/F latency claims. Cold store population setup separate; cold per case separate from20warm. OS file cache NOT flushed. Verified file bytes versus requested member bytes show read amplification; process memory/CPU, not per-thread UI cost.'}
out.with_suffix('.driver.py').write_bytes(DRIVER);out.write_text(json.dumps(report,indent=2),encoding='utf8');print('MIXED_REPORT',out,flush=True)
