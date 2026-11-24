"""Frozen-code, non-overwriting benchmark records and explicit acceptance bands."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,math,uuid,statistics,os,time,sys
import inspect
from threading import RLock
from functools import wraps
ROOT=Path(__file__).resolve().parents[2]
GOALS={'apply':.5,'move':1.,'brush':2.,'undo':1.,'redo':1.}
# User explicitly accepted 1.5s end-to-end for large move/material edits on
# 2026-10-21. Original goals are retained independently, without rewriting data.
ACCEPTED={'apply':1.5,'move':1.5,'brush':2.,'undo':1.,'redo':1.}
MAIN={'goal_p95':.1,'goal_max':.15,'accepted_p95':.15,'accepted_max':.15}

class PhaseProbe:
    """Benchmark-only active calls. Nested rows overlap and must not be summed.

    process_time includes all process threads; it is not a per-thread CPU claim.
    No observation is persisted into scene documents or generation inputs.
    """
    def __init__(self):
        self.lock=RLock();self.rows={}
        from building_creator.blender import environment_runtime
        from building_creator.blender.adapters import environment,city,execution
        from building_creator.blender.persistence.diagnostics import RuntimeDiagnosticSink
        for target,name,label in (
            (environment_runtime,'prepare_linked','planning.linked'),
            (environment_runtime,'prepare_environment','planning.environment'),
            (environment,'load_environment_plan','observation.load_plan'),
            (environment,'facts','observation.environment_mesh'),
            (city,'source_facts','observation.building_source'),
            (city,'root_facts','observation.placement'),
            (execution,'observed_facts','observation.building_mesh'),
            (execution,'fingerprint','observation.building_fingerprint'),
            (environment.EnvironmentAdapter,'snapshot','snapshot.environment'),
            (environment.EnvironmentAdapter,'apply','realization.environment'),
            (city.CityAdapter,'apply','realization.city'),
            (execution.BlenderExecutionAdapter,'apply','realization.building'),
            (execution.BlenderExecutionAdapter,'persist_steps','persistence.building'),
            (environment.EnvironmentAdapter,'restore_steps','restoration.environment'),
            (city.CityAdapter,'restore','restoration.city'),
            (environment.EnvironmentAdapter,'persist','persistence.environment'),
            (city.CityAdapter,'persist','persistence.city'),
            (RuntimeDiagnosticSink,'append','io.diagnostics')):
            original=getattr(target,name)
            def measured(*args,_original=original,_label=label,_steps=inspect.isgeneratorfunction(original),**kwargs):
                if _steps:return self.steps(_original(*args,**kwargs),_label)
                start=time.perf_counter();cpu=time.process_time()
                try:return _original(*args,**kwargs)
                finally:
                    self.record(_label,start,cpu)
            setattr(target,name,wraps(original)(measured))
    def record(self,label,start,cpu):
        wall=time.perf_counter()-start;used=time.process_time()-cpu
        with self.lock:
            row=self.rows.setdefault(label,{'calls':0,'wall_seconds':0.,'process_cpu_seconds':0.})
            row['calls']+=1;row['wall_seconds']+=wall;row['process_cpu_seconds']+=used
    def steps(self,iterator,label):
        try:
            while True:
                start=time.perf_counter();cpu=time.process_time()
                try:value=next(iterator)
                except StopIteration as done:return done.value
                finally:self.record(label,start,cpu)
                yield value
        finally:iterator.close()
    def reset(self):
        with self.lock:self.rows={}
    def snapshot(self):
        with self.lock:return {k:dict(v) for k,v in self.rows.items()}

def source_hash(*, sealed=False):
    h=hashlib.sha256()
    paths=(ROOT/'src/building_creator').rglob('*')
    if sealed:
        files=sorted((p for p in paths if p.is_file() and '__pycache__' not in p.parts),
                     key=lambda p:p.relative_to(ROOT).as_posix())
    else:
        files=(p for p in sorted(paths) if p.suffix in ('.py','.json','.png'))
    for p in files:
        h.update(p.relative_to(ROOT).as_posix().encode());h.update(p.read_bytes())
    return h.hexdigest()

class Run:
    def __init__(self,label,quick=False,profiled=False):
        self.sealed='--saved-fixture-run' in sys.argv
        self.hash=source_hash(sealed=self.sealed);self.quick=quick;self.profiled=profiled
        self.started=time.monotonic();self.cpu=time.process_time()
        self.ready_seconds=None
        self.count=3 if quick else 20
        stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        self.fixed=None
        folder=ROOT/'.local/environment-v1/performance'
        if self.sealed:
            folder=Path(sys.argv[sys.argv.index('--saved-fixture-run')+1]).resolve(strict=True)
            self.fixed=json.loads((folder/'case.json').read_bytes())
            assert not quick and not profiled and self.hash==self.fixed['runtime']['source_sha256']
        self.path=folder/f'{label}-{self.hash[:12]}-{stamp}-{uuid.uuid4().hex[:6]}.json'
        self.path.parent.mkdir(parents=True,exist_ok=True)
        self.driver_path=Path(inspect.currentframe().f_back.f_code.co_filename).resolve()
        self.driver_bytes=self.driver_path.read_bytes();self.support_bytes=Path(__file__).read_bytes()
        self.path.with_suffix('.driver.py').write_bytes(self.driver_bytes)
        self.path.with_suffix('.support.py').write_bytes(self.support_bytes)
        self.probe=PhaseProbe()
    def ready(self):
        self.ready_seconds=time.monotonic()-self.started
    def checkpoint(self,index,row):
        if self.fixed is not None:
            with (self.path.parent/'samples.jsonl').open('a',encoding='utf8') as stream:
                stream.write(json.dumps({'index':index,'cold':index==0,'row':row})+'\n')
    def write(self,rows,cold,extra=None):
        assert source_hash(sealed=self.sealed)==self.hash,'Runtime sources changed during benchmark; discard this run'
        assert self.driver_path.read_bytes()==self.driver_bytes and Path(__file__).read_bytes()==self.support_bytes,'Driver changed during benchmark'
        import bpy,building_creator
        timing_keys=[k for k in GOALS if k in rows[0]]
        formal=len(rows)>=20 and not self.profiled and not self.quick
        stats={k:{'min':min(r[k] for r in rows),'median':statistics.median(r[k] for r in rows),
                  'max':max(r[k] for r in rows)} for k in timing_keys}
        if formal:
            for k in timing_keys:stats[k]['p95']=sorted(r[k] for r in rows)[math.ceil(len(rows)*.95)-1]
        command_batches=sorted(t[-1] if isinstance(t,(list,tuple)) else t for r in rows for t in r['batches'])
        cancel_batches=[t[-1] if isinstance(t,(list,tuple)) else t
                        for c in (extra or {}).get('cancellation',[]) for t in c['batches']]
        batches=sorted(command_batches+cancel_batches)
        main={'max':max(batches),'count':len(batches),'over_150ms_fraction':sum(t>.15 for t in batches)/len(batches)}
        if formal:main['p95']=batches[math.ceil(len(batches)*.95)-1]
        main['scope']='Command samples and measured cancellation calls; native Undo/Redo reported separately'
        main['cancellation_max']=max(cancel_batches,default=0.)
        normal_main={'max':max(command_batches),'count':len(command_batches)}
        if formal:normal_main['p95']=command_batches[math.ceil(len(command_batches)*.95)-1]
        target_pass=(all(stats[k]['p95']<=GOALS[k] for k in timing_keys) and main['p95']<=.1 and main['max']<=.15) if formal else None
        acceptable=(all(stats[k]['p95']<=ACCEPTED[k] for k in timing_keys) and main['p95']<=.15 and
                    main['max']<=.15) if formal else None
        memory={}
        if os.name=='nt':
            import ctypes
            from ctypes import wintypes
            class Counters(ctypes.Structure):
                _fields_=[('cb',wintypes.DWORD),('faults',wintypes.DWORD)]+[(k,ctypes.c_size_t) for k in (
                    'peak_working_set','working_set','peak_paged','paged','peak_nonpaged','nonpaged','pagefile','peak_pagefile','private')]
            c=Counters();c.cb=ctypes.sizeof(c)
            handle=ctypes.windll.kernel32.GetCurrentProcess
            handle.restype=wintypes.HANDLE
            query=ctypes.windll.psapi.GetProcessMemoryInfo
            query.argtypes=[wintypes.HANDLE,ctypes.c_void_p,wintypes.DWORD]
            query.restype=wintypes.BOOL
            if query(handle(),ctypes.byref(c),c.cb):
                memory={k:getattr(c,k) for k in ('peak_working_set','working_set','private','peak_pagefile')}
        fixture=Path(bpy.data.filepath)
        fixture_hash=None
        if fixture.is_file():
            with fixture.open('rb') as stream:fixture_hash=hashlib.file_digest(stream,'sha256').hexdigest()
        report={'source_sha256':self.hash,'addon_version':building_creator.bl_info['version'],'blender':bpy.app.version_string,
                'benchmark_script_sha256':hashlib.sha256(self.support_bytes).hexdigest(),
                'driver_sha256':hashlib.sha256(self.driver_bytes).hexdigest(),
                'fixture_contract':'Archived building/terrain/scatter fixture; lacks approved F3/F25/F100 facilities. Timing evidence only.',
                'phase_breakdown':'Active instrumented calls; nested rows overlap. CPU is process-wide. Undo/Redo includes native restoration and validation.',
                'cache_scope':'Persisted scene plans and RAM reuse. This run does not measure configured managed-v1 disk hits or cache exhaustion.',
                'fixture_sha256':fixture_hash,
                'total_process_cpu_seconds':time.process_time()-self.cpu,'measurement_wall_seconds':time.monotonic()-self.started,
                'startup_validation_seconds':self.ready_seconds,'cold_definition':'First command after file-load validation',
                'viewport_shading':[a.spaces.active.shading.type for a in bpy.context.screen.areas if a.type=='VIEW_3D'],
                'render_engine':bpy.context.scene.render.engine,
                'memory_bytes':memory,
                'fixture':bpy.data.filepath,'formal':formal,'profiled':self.profiled,'sample_count':len(rows),
                'cold':cold,'samples':rows,'statistics':stats,'main_thread':main,'original_targets':GOALS,
                'normal_command_main_thread':normal_main,
                'acceptance_bands':ACCEPTED,'main_thread_bands':MAIN,'original_targets_passed':target_pass,
                'accepted':acceptable,'correctness_checks_passed':True,**(extra or {})}
        if self.fixed:
            case=self.fixed
            assert len(rows)==20 and cold and fixture.resolve()==Path(case['private_sample']) and fixture_hash==case['fixture_sha256']
            assert report['buildings']==case['size'] and self.hash==case['runtime']['source_sha256']
            origins={name:str(Path(module.__file__).resolve()) for name,module in sys.modules.copy().items()
                     if name=='building_creator' or name.startswith('building_creator.') if getattr(module,'__file__',None)}
            assert origins and all(Path(p).is_relative_to(Path(case['runtime']['installed'])) for p in origins.values())
            report.update(fixture_contract='Reopened private byte-identical copy of the accepted saved fixture.',
                          case=case,installed_modules=origins,real_ui_verified=False,full_performance_gate_passed=False,
                          stress_only=case['size']==400)
        with self.path.open('x',encoding='utf8') as stream:json.dump(report,stream,indent=2)
        print('PERFORMANCE_REPORT',self.path,stats,main,'ACCEPTED',acceptable,flush=True)
        return report
