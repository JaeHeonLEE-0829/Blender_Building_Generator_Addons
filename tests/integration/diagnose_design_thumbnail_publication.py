"""Only the failing source-design thumbnail path; observe cache publication."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import sys,os,json,time,tempfile,traceback
R=Path(__file__).resolve().parents[2];O=Path(sys.argv[sys.argv.index('--')+1]);status=1
try:
 import bpy
 assert Path(tempfile.gettempdir()).resolve()==(O/'private-temp').resolve()
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path.insert(0,str(installed.parent))
 import building_creator
 assert Path(building_creator.__file__).resolve().is_relative_to(installed);building_creator.register()
 from building_creator.blender import cache_runtime,runtime,thumbnail_jobs as jobs
 from building_creator.application.services.disk_cache import ManagedCache
 from building_creator.profiles.authoring import create_blueprint
 original=ManagedCache.write_many;calls=[]
 def observed(store,items):
  items=list(items);row={'root':str(store.root),'root_exists':store.root.exists(),'paths':[str(x[0]) for x in items],'parents_before':[Path(x[0]).parent.exists() for x in items]}
  try:return original(store,items)
  except BaseException:row['error']=traceback.format_exc();raise
  finally:
   row['parents_after']=[Path(x[0]).parent.exists() for x in items];row['root_children']=[p.name for p in store.root.iterdir()] if store.root.exists() else [];calls.append(row);(O/'publication-observations.json').write_text(json.dumps(calls,indent=2),encoding='utf8')
 with patch.object(cache_runtime,'preferences',return_value=SimpleNamespace(cache_root='',cache_enabled=False,cache_gib=1,reserve_gib=0,cache_setup_dismissed=False)),patch.object(ManagedCache,'write_many',observed):
  cache_runtime.shutdown();scene=bpy.context.scene
  with runtime.MutationGuard():bp,plan,_=runtime.service(scene).generate(create_blueprint('HOUSE',parameters={'building.style':'TOKYO_SHOWA','building.archetype':'U','vegetation.count':0}))
  signature=runtime.service(scene).adapter.snapshot_signature(bp.building_id);output=jobs.design(bp.building_id);start=time.monotonic()
  while jobs.busy():jobs.tick();time.sleep(.05);assert time.monotonic()-start<150
  result={'source_sha256':json.loads((R/'.local/environment-v1/full-goal-20261025/lighting-presets-source.json').read_text())['source_sha256'],'output':str(output),'published':output.exists(),'error':jobs.error(output),'scene_signature_exact':signature==runtime.service(scene).adapter.snapshot_signature(bp.building_id),'scope':'one actual source-design render; cache publication diagnostics, not p95'};(O/'result.json').write_text(json.dumps(result,indent=2),encoding='utf8');assert not result['error'],result;status=0
except BaseException:(O/'driver-error.txt').write_text(traceback.format_exc(),encoding='utf8');traceback.print_exc()
finally:
 try:jobs.cancel_all()
 except Exception:pass
 sys.stdout.flush();sys.stderr.flush();os._exit(status)
