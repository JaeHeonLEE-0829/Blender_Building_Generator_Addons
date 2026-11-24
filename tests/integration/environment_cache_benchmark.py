"""Identical archived environment input: no cache / verified disk / RAM, 20 each.

Pure planning transport benchmark, not an interactive or complete F acceptance.
OS page cache is not flushed. Persistent roots here are private temporary roots.
"""
from pathlib import Path
import sys,tempfile,time,json,math,hashlib,uuid,statistics,ctypes
from contextlib import ExitStack,contextmanager
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
DRIVER_BYTES=Path(__file__).read_bytes();DRIVER_HASH=hashlib.sha256(DRIVER_BYTES).hexdigest()
sys.path.insert(0,str(ROOT/'src'));sys.path.insert(0,str(Path(__file__).parent))
import bpy
from building_creator.blender.adapters.environment import load_environment,load_environment_plan
from building_creator.generators.environment import EnvironmentGenerator,scatter_candidate
from building_creator.application.services.cache import ComponentCache
from building_creator.application.services import disk_cache
from performance_support import source_hash
CODE=source_hash();scene=next(s for s in bpy.data.scenes if s.get('bc_environment_document'))
modes=[sys.argv[sys.argv.index('--mode')+1]] if '--mode' in sys.argv else ['none','disk','memory']
env=load_environment(scene);saved=load_environment_plan(scene);before=env.dumps()
def option(name,default):return sys.argv[sys.argv.index(name)+1] if name in sys.argv else default
layout=option('--layout','packs');scenario=option('--scenario','healthy')
assert layout in ('files','packs')
assert scenario in ('healthy','full','io-failure','migrated','migrated-full','migrated-changed','migration-cancel')
count=3 if scenario in ('full','io-failure','migrated-full') else 20
# Controlled layout comparison on identical current code; production writes packs.
def legacy_flush(self):
    if not self._writes:return
    batch=self._writes;self._writes=[];self._write_bytes=0
    items=[(self.disk_store.key_path('tile',token,'.json'),token,'tile',data) for token,data in batch]
    try:
        result=self.disk_store.write_many(items)
        self.metrics['bytes_written']+=result['bytes_written'];self.metrics['write_skipped']+=result['skipped']
        self.metrics['files_written']+=result['written']
    except (OSError,ValueError):self.metrics['write_skipped']+=len(batch)
if layout=='files':ComponentCache._flush_writes=legacy_flush
def memory():
    from ctypes import wintypes
    class Counters(ctypes.Structure):
        _fields_=[('cb',wintypes.DWORD),('faults',wintypes.DWORD)]+[(k,ctypes.c_size_t) for k in (
            'peak_working_set','working_set','peak_paged','paged','peak_nonpaged','nonpaged','pagefile','peak_pagefile','private')]
    c=Counters();c.cb=ctypes.sizeof(c);handle=ctypes.windll.kernel32.GetCurrentProcess;handle.restype=wintypes.HANDLE
    query=ctypes.windll.psapi.GetProcessMemoryInfo;query.argtypes=[wintypes.HANDLE,ctypes.c_void_p,wintypes.DWORD]
    if not query(handle(),ctypes.byref(c),c.cb):return {}
    return {k:getattr(c,k) for k in ('peak_working_set','working_set','private')}
io={};original_atomic=disk_cache._atomic;original_read=disk_cache.ManagedCache._read
original_payload_read=Path.read_bytes;original_payload_write=Path.write_bytes
def is_payload(path):
    return 'managed-v1' in path.parts and path.parts[path.parts.index('managed-v1')+1:path.parts.index('managed-v1')+2]==('tile',)
def counted_payload_read(path):
    if is_payload(path):io['payload_read_attempts']+=1
    data=original_payload_read(path)
    if is_payload(path):io['payload_read_bytes']+=len(data);io['payload_reads']+=1
    return data
def counted_payload_write(path,data):
    if is_payload(path):io['payload_write_attempts']+=1
    size=original_payload_write(path,data)
    if is_payload(path):io['payload_write_bytes']+=size;io['payload_writes']+=1
    return size
def counted_atomic(path,data):
    io['metadata_write_bytes']+=len(json.dumps(data,sort_keys=True).encode('utf8'));io['metadata_writes']+=1
    return original_atomic(path,data)
def counted_read(self):
    io['index_read_bytes']+=(self.root/'index.json').stat().st_size;io['index_reads']+=1
    return original_read(self)
disk_cache._atomic=counted_atomic;disk_cache.ManagedCache._read=counted_read
Path.read_bytes=counted_payload_read;Path.write_bytes=counted_payload_write
rows=[];cold=[];setup=[]
with tempfile.TemporaryDirectory(prefix='bc-tile-measure-') as folder,ExitStack() as faults:
    for mode in modes:
        io.update(metadata_write_bytes=0,metadata_writes=0,index_read_bytes=0,index_reads=0,
                  payload_read_attempts=0,payload_read_bytes=0,payload_reads=0,
                  payload_write_attempts=0,payload_write_bytes=0,payload_writes=0)
        cache=None if mode=='none' else ComponentCache()
        if mode=='disk':
            store=disk_cache.ManagedCache(Path(folder)/'target',reserve=0)
            if scenario.startswith('migrat'):
                source=disk_cache.ManagedCache(Path(folder)/'source',reserve=0)
                seed=ComponentCache();seed.configure_disk(source,CODE);assert EnvironmentGenerator(seed).generate(env).hash==saved.hash
                if scenario=='migrated-changed':
                    first=next(iter(source._read()['entries']));file=source.root/first;data=file.read_bytes();file.write_bytes(b'X'+data[1:])
                protected={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in source.root.rglob('*') if p.is_file() and p.name not in ('index.json','owner.json')}
                if scenario=='migrated-full':store.quota=0
                calls=[0]
                def cancel():calls[0]+=1;return scenario=='migration-cancel' and calls[0]>1
                started=time.perf_counter();cpu=time.process_time();report=store.migrate_from(source.root,cancelled=cancel)
                setup.append({'mode':mode,'migration':report,'wall_seconds':time.perf_counter()-started,'cpu_seconds':time.process_time()-cpu})
                assert all(Path(p).exists() and hashlib.sha256(Path(p).read_bytes()).hexdigest()==sha for p,sha in protected.items())
            if scenario=='full':store.quota=0
            if scenario=='io-failure':
                @contextmanager
                def failed_session(*args):
                    raise OSError('Injected read-session filesystem failure')
                    yield
                faults.enter_context(patch.object(store,'read_batch',side_effect=failed_session))
                for name in ('read','write_many'):faults.enter_context(patch.object(store,name,side_effect=OSError('Injected cache I/O failure')))
            cache.configure_disk(store,CODE)
        elif cache:cache.configure_disk(None,CODE)
        for i in range(count+1):
            if mode=='disk':cache.clear()
            scatter_candidate.cache_clear()
            io_before=dict(io);metrics=dict(cache.metrics) if cache else {};mem_before=memory()
            started=time.perf_counter();cpu=time.process_time();planner=EnvironmentGenerator(cache);plan=planner.generate(env)
            row={'mode':mode,'wall_seconds':time.perf_counter()-started,'cpu_seconds':time.process_time()-cpu,
                 'work':dict(planner.metrics),'memory_before':mem_before,'memory_after':memory(),
                 'cache':{k:cache.metrics[k]-metrics[k] for k in metrics} if cache else {},
                 'metadata_io':{k:io[k]-io_before[k] for k in io}}
            assert plan.hash==saved.hash and env.dumps()==before,'Cache altered authoritative input/output'
            if cache and mode=='disk':assert not list((store.root/'leases').iterdir())
            (cold if i==0 else rows).append(row)
            print('CACHE_SAMPLE',mode,i,round(row['wall_seconds'],4),flush=True)
        if mode=='disk' and scenario.startswith('migrat'):
            assert all(Path(p).exists() and hashlib.sha256(Path(p).read_bytes()).hexdigest()==sha for p,sha in protected.items())
        print('CACHE_MODE',mode,rows[-1]['work'],flush=True)
assert source_hash()==CODE
stats={}
for mode in modes:
    samples=[r for r in rows if r['mode']==mode]
    stats[mode]={k:{'median':statistics.median(r[k] for r in samples),**({'p95':sorted(r[k] for r in samples)[18]} if count==20 else {}),
                    'max':max(r[k] for r in samples)} for k in ('wall_seconds','cpu_seconds')}
report={'source_sha256':CODE,'fixture_sha256':hashlib.sha256(Path(bpy.data.filepath).read_bytes()).hexdigest(),
        'driver_sha256':DRIVER_HASH,'fixture':bpy.data.filepath,
        'fixture_inventory':{'sites':len(env.data['sites']),'roads':len(env.data['roads']),'plan_components':len(saved.components),
                             'vegetation_instances':sum(sum(len(rows) for rows in (c.geometry_value('groups') or {}).values())
                                                       for c in saved.components if c.geometry_value('kind')=='ENV_SCATTER')},
        'layout':layout,'scenario':scenario,'setup':setup,
        'input_hash':env.hash,'plan_hash':saved.hash,'samples_per_mode':count,'formal':count==20,'cold':cold,'samples':rows,'statistics':stats,
        'scope':'Archived incomplete fixture, pure full-plan rebuilding; not F or village import. Healthy/migrated modes: cold + 20 warm. Full/io-failure/migrated-full are cold + 3 functional checks, NO p95 acceptance. Candidate RNG LUT cleared per sample; OS page cache NOT flushed. Metadata I/O separate from verified file payload bytes and decoded member transport. Files layout is a benchmark-only control; production uses packs. io-failure is injected, not an OS ACL test. Migration setup excluded from cold/warm plan times. No Blender scene mutation or render.'}
path=ROOT/'.local/environment-v1/performance'/('cache-'+('-'.join(modes))+'-'+layout+'-'+scenario+'-'+Path(bpy.data.filepath).stem+'-'+CODE[:12]+'-'+time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'-'+uuid.uuid4().hex[:6]+'.json')
path.with_suffix('.driver.py').write_bytes(DRIVER_BYTES)
path.write_text(json.dumps(report,indent=2),encoding='utf8');print('CACHE_REPORT',path,stats,flush=True)
