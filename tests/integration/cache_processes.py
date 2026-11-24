"""Coordinated real-process cache safety. Not a latency acceptance benchmark."""
from pathlib import Path
import sys,json,time,os,subprocess,tempfile,hashlib,csv,re,uuid
from contextlib import contextmanager
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'src'));sys.path.insert(0,str(Path(__file__).parent))
from building_creator.application.services import disk_cache
from building_creator.application.services.disk_cache import ManagedCache
from building_creator.application.services import tile_transport
from performance_support import source_hash
DRIVER=Path(__file__).read_bytes();CODE=source_hash()

def wait(path,timeout=30):
 end=time.monotonic()+timeout
 while not path.exists():
  if time.monotonic()>end:raise TimeoutError(str(path))
  time.sleep(.01)

def retry(action):
 end=time.monotonic()+10
 while True:
  try:return action()
  except OSError:
   if time.monotonic()>end:raise
   time.sleep(.01)

def dump(path,data):path.write_text(json.dumps(data,indent=2),encoding='utf8')

if '--worker' in sys.argv:
 folder=Path(sys.argv[2]);mode=sys.argv[3];name=sys.argv[4];start=time.perf_counter();cpu=time.process_time()
 c=ManagedCache(folder/'source',quota=10 if mode in ('publish-hold','new','try-new') else 100000,reserve=0)
 path=c.key_path('tile',name,'.json');result={}
 if mode=='publish-hold':
  original=c._collect_entries
  def pause(*args,**kwargs):
   result=original(*args,**kwargs);(folder/'admission').touch();wait(folder/'publish');return result
  c._collect_entries=pause
  result= c.write_many([(path,name,'tile',b'0123456789')])
  with c.lease(path):
   dump(folder/'held',result);wait(folder/'release')
 elif mode in ('new','try-new'):
  try:result=c.write_many([(path,name,'tile',b'0123456789')])
  except OSError as exc:result={'busy':True,'exception':type(exc).__name__}
 elif mode=='collect':
  c.quota=0
  try:result={'fits':c.collect(),'entries':len(c._read()['entries'])}
  except OSError:result={'busy':True}
 elif mode=='migrate':
  target=ManagedCache(folder/'destination',reserve=0)
  try:result=target.migrate_from(c.root)
  except OSError:result={'busy':True}
 elif mode=='batch':
  with c.read_batch('tile') as read:
   known={r:e for r,e in c._read()['entries'].items()}
   assert all(read(c.root/r,e['key']) is not None for r,e in known.items())
   (folder/'held').touch();wait(folder/'release')
   assert all(read(c.root/r,e['key']) is not None for r,e in known.items())
   result={'verified':len(known)}
 elif mode=='read':
  entries=c._read()['entries'];result={'verified':sum(retry(lambda r=r,e=e:c.read(c.root/r,e['key'])) is not None for r,e in entries.items())}
 elif mode=='change':result={'published':c.write(c.key_path('tile','legacy','.json'),'legacy','tile',b'changed')}
 elif mode=='late':
  wait(folder/'trigger')
  with c.lease(c.key_path('tile','legacy','.json')):(folder/'held').touch();wait(folder/'release')
  result={'released':True}
 elif mode=='uncertain':
  atomic=disk_cache._atomic
  def fail(target,data):
   atomic(target,data)
   if target==c.root/'index.json':raise OSError('Injected exception after atomic commit')
  disk_cache._atomic=fail
  try:c.write(path,name,'tile',b'0123456789')
  except OSError:result={'reported_failure':True,'committed':path.exists() and bool(c._read()['entries'])}
 else:raise ValueError(mode)
 result.update(pid=os.getpid(),wall_seconds=time.perf_counter()-start,process_cpu_seconds=time.process_time()-cpu)
 dump(folder/(mode+'-'+name+'.json'),result);sys.exit()

children=[];cases=[]
def spawn(folder,mode,name='A'):
 p=subprocess.Popen([sys.executable,__file__,'--worker',str(folder),mode,name],creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0));children.append(p);return p

def finish(folder,p,mode,name='A'):
 assert p.wait(timeout=40)==0,(mode,name)
 return json.loads((folder/(mode+'-'+name+'.json')).read_text(encoding='utf8'))

OUT=ROOT/'.local/environment-v1/a-foundation-089';OUT.mkdir(exist_ok=True)
with tempfile.TemporaryDirectory(prefix='process-',dir=OUT) as temp:
 base=Path(temp)
 try:
  folder=base/'admission';folder.mkdir();c=ManagedCache(folder/'source',quota=10,reserve=0)
  a=spawn(folder,'publish-hold');wait(folder/'admission')
  b=finish(folder,spawn(folder,'try-new','B'),'try-new','B');assert b.get('busy'),b
  (folder/'publish').touch();wait(folder/'held')
  held=finish(folder,spawn(folder,'new','B'),'new','B');assert held['skipped']==1,held
  cleaned=finish(folder,spawn(folder,'collect'),'collect');assert not cleaned['fits'] and cleaned['entries']==1
  migrated=finish(folder,spawn(folder,'migrate'),'migrate');assert migrated['protected']==1 and migrated['copied']==0
  (folder/'release').touch();first=finish(folder,a,'publish-hold')
  second=finish(folder,spawn(folder,'new','B'),'new','B');assert second['written']==1
  total=sum(e['size'] for e in c._read()['entries'].values());assert total==10
  cases.append({'case':'atomic_admission_publish_collect_migrate','quota':10,'registered_bytes':total,'busy_writer':b,'held_writer':held,'held_collect':cleaned,'held_migration':migrated,'first':first,'second':second})
  folder=base/'readers';folder.mkdir();c=ManagedCache(folder/'source',reserve=0)
  legacy=c.path('tile','legacy','.json');c.write(legacy,'legacy','tile',b'legacy')
  key,payload=tile_transport.pack([('member',b'payload')]);pack=c.path('tile',key,'.tilepack');c.write(pack,key,'tile',payload)
  user=c.root/'tile'/'user-original.json';user.write_bytes(b'user');outside=folder/'original.bcvillage.json';outside.write_bytes(b'original')
  a=spawn(folder,'batch');wait(folder/'held')
  read=finish(folder,spawn(folder,'read'),'read');assert read['verified']==2
  change=finish(folder,spawn(folder,'change'),'change');assert change['published'] is False
  cleaned=finish(folder,spawn(folder,'collect'),'collect');assert not cleaned['fits'] and cleaned['entries']==2
  migrated=finish(folder,spawn(folder,'migrate'),'migrate');assert migrated['protected']==2 and migrated['copied']==0
  (folder/'release').touch();holder=finish(folder,a,'batch')
  cleaned_after=finish(folder,spawn(folder,'collect'),'collect');assert cleaned_after['fits'] and cleaned_after['entries']==0
  assert user.read_bytes()==b'user' and outside.read_bytes()==b'original'
  cases.append({'case':'mixed_pack_legacy_real_readers','reader':read,'mutation':change,'collect':cleaned,'migration':migrated,'holder':holder,'after_release':cleaned_after,'originals_preserved':True})
  folder=base/'late';folder.mkdir();c=ManagedCache(folder/'source',reserve=0);legacy=c.path('tile','legacy','.json');c.write(legacy,'legacy','tile',b'legacy')
  target=ManagedCache(folder/'destination',reserve=0);a=spawn(folder,'late');original=ManagedCache.verified_read
  @contextmanager
  def late(source,*args,**kwargs):
   if source.root==c.root and kwargs.get('skip_busy'):(folder/'trigger').touch();wait(folder/'held')
   with original(source,*args,**kwargs) as value:yield value
  ManagedCache.verified_read=late
  try:result=target.migrate_from(c.root)
  finally:ManagedCache.verified_read=original;(folder/'release').touch()
  finish(folder,a,'late');assert result['protected']==1 and result['copied']==0
  cases.append({'case':'lease_arrives_after_migration_enumeration','migration':result,'original_preserved':legacy.read_bytes()==b'legacy'})
  folder=base/'uncertain';folder.mkdir();c=ManagedCache(folder/'source',reserve=0)
  uncertain=finish(folder,spawn(folder,'uncertain'),'uncertain');reader=finish(folder,spawn(folder,'read'),'read')
  assert uncertain['committed'] and reader['verified']==1
  assert not list((c.root/'leases').iterdir()) and not (c.root/'.write-lock').exists()
  cases.append({'case':'uncertain_commit_fresh_process_readback','publisher':uncertain,'reader':reader,'leases_remaining':0})
  if os.name=='nt':
   folder=base/'acl';folder.mkdir();c=ManagedCache(folder/'source',reserve=0);path=c.path('tile','denied','.json');directory=path.parent.resolve()
   migration_source=ManagedCache(folder/'migration-input',reserve=0)
   migration_path=migration_source.path('tile','migration','.json');assert migration_source.write(migration_path,'migration','tile',b'verified-derived')
   changed=migration_source.path('tile','changed','.json');assert migration_source.write(changed,'changed','tile',b'old-derived');changed.write_bytes(b'user-modified')
   original=folder/'source-preset.json';original.write_bytes(b'authoritative original')
   assert directory.is_relative_to(base.resolve())
   who=subprocess.check_output(['whoami','/user','/fo','csv','/nh'],text=True).strip();sid=next(v for v in next(csv.reader([who])) if v.startswith('S-1-'))
   def acl(*args):
    result=subprocess.run(['icacls',str(directory),*args],capture_output=True,text=True);assert result.returncode==0,(result.stdout,result.stderr)
   denied=None
   try:
    acl('/deny','*'+sid+':(WD,AD)')
    try:c.write(path,'denied','tile',b'payload')
    except OSError as exc:denied={'exception':type(exc).__name__,'winerror':getattr(exc,'winerror',None),'errno':exc.errno}
    assert denied and denied['exception']=='PermissionError' and denied['errno']==13,('ACL did not deny this process; do not claim success',denied)
    from building_creator.application.services.cache import ComponentCache
    from building_creator.generators.environment import EnvironmentGenerator,hillside
    from building_creator.core.contracts.generation import PlanDiffService
    env=hillside(size=32);raw=env.dumps();expected=EnvironmentGenerator().generate(env)
    tiles=ComponentCache();tiles.configure_disk(c,CODE);actual=EnvironmentGenerator(tiles).generate(env)
    assert actual.hash==expected.hash and env.dumps()==raw and PlanDiffService().diff(None,actual)==PlanDiffService().diff(None,expected)
    assert tiles.metrics['write_skipped']>0
    assert EnvironmentGenerator(tiles).generate(env).hash==expected.hash and tiles.metrics['memory_hits']>0
    migration_denied=False
    try:c.migrate_from(migration_source.root)
    except PermissionError:migration_denied=True
    assert migration_denied and migration_path.read_bytes()==b'verified-derived' and changed.read_bytes()==b'user-modified'
   finally:acl('/remove:d','*'+sid)
   assert not path.exists() and not c._read()['entries'] and not list((c.root/'leases').iterdir()) and not (c.root/'.write-lock').exists()
   assert c.write(path,'denied','tile',b'payload') and c.read(path,'denied')==b'payload'
   c.quota=0;full_migration=c.migrate_from(migration_source.root);assert full_migration['full']==1 and full_migration['changed_or_missing']==1 and full_migration['copied']==0
   c.quota=10*1024**3;restored_migration=c.migrate_from(migration_source.root);assert restored_migration['copied']==1 and restored_migration['changed_or_missing']==1
   assert c.read(c.root/migration_path.relative_to(migration_source.root),'migration')==b'verified-derived'
   assert changed.read_bytes()==b'user-modified' and original.read_bytes()==b'authoritative original'
   assert not list((c.root/'leases').iterdir()) and not list((migration_source.root/'leases').iterdir())
   cases.append({'case':'actual_windows_acl_deny_create','verified':True,'error':denied,'acl_restored':True,'post_restore_write_verified':True,'authority_plan_changeset_and_ram_fallback_verified':True,
                 'migration_under_acl_denied':migration_denied,'migration_after_acl_restore_full':full_migration,'migration_after_space_restored':restored_migration,'changed_and_original_files_preserved':True})
  else:cases.append({'case':'actual_windows_acl_deny_create','verified':False,'reason':'Not Windows'})
 finally:
  for child in children:
   if child.poll() is None:child.terminate();child.wait(timeout=5)
assert source_hash()==CODE and Path(__file__).read_bytes()==DRIVER
report={'source_sha256':CODE,'driver_sha256':hashlib.sha256(DRIVER).hexdigest(),'scope':'Coordinated functional interleavings inside one test. Real child processes and real NTFS ACL denial. Index-commit exception is injected, not a physical device fault. No p95 claims; no concurrent unrelated benchmark/render/test.','cases':cases,'device_removal_verified':False}
path=OUT/('process-safety-'+CODE[:12]+'-'+time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'-'+uuid.uuid4().hex[:6]+'.json');path.with_suffix('.driver.py').write_bytes(DRIVER);dump(path,report);print('PROCESS_SAFETY',path,json.dumps(cases,ensure_ascii=True),flush=True)
