"""Actual factory village renders; parent authority/resources remain unchanged."""
from pathlib import Path
import sys,os,json,tempfile,time,traceback,struct,hashlib
R=Path(__file__).resolve().parents[2];O=Path(sys.argv[sys.argv.index('--')+1]);status=1
try:
 import bpy
 assert Path(tempfile.gettempdir()).resolve()==(O/'private-temp').resolve()
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path[:0]=[str(installed.parent),str(R/'tests/unit')]
 import building_creator
 assert Path(building_creator.__file__).resolve().is_relative_to(installed);building_creator.register()
 from building_creator.blender import thumbnail_jobs as jobs
 from building_creator.blender.persistence import villages
 from building_creator.blender.village_runtime import inventory
 from building_creator.application.commands.village import capture
 from test_village import VillageTests
 from test_shared_fences import fixture,create
 root=O/'library';root.mkdir();tests=VillageTests();tests.setUp();e,c,vid=tests.group();first=capture(e,c,vid,{tests.bp.building_id:tests.bp})
 e,c,ids=fixture();e=create(e,c,ids)['environment'];second=capture(e,c,e.data['parcels'][ids[0]]['owner_id'],{})
 rows=[];before=inventory()
 for n,preset in enumerate((first,second)):
  path=villages.write(root/('sample'+str(n)+'.bcvillage.json'),preset);raw=path.read_bytes();out=jobs.village(path);start=time.monotonic()
  while jobs.busy():jobs.tick();time.sleep(.05);assert time.monotonic()-start<180
  assert not jobs.error(out),jobs.error(out);data=out.read_bytes();assert struct.unpack('>II',data[16:24])==(320,320) and len(data)>2000
  assert before==inventory();assert path.read_bytes()==raw;target=O/('village'+str(n)+'.png');target.write_bytes(data)
  jobs.village(path);assert not jobs.busy();rows.append({'source':str(path),'preset_version':preset['version'],'output':str(target),'png_sha256':hashlib.sha256(data).hexdigest(),'cache_hit_no_worker':True})
 m=json.loads((R/'.local/environment-v1/full-goal-20261025/village-bundles-source.json').read_text());(O/'result.json').write_text(json.dumps({'source_sha256':m['source_sha256'],'actual_renders':rows,'raw_and_parent_native_resources_exact':True,'scope':'factory actual one-house village and shared-fence village; not native UI or complete F/W/M'},indent=2),encoding='utf8');status=0
except BaseException:(O/'driver-error.txt').write_text(traceback.format_exc(),encoding='utf8');traceback.print_exc()
finally:
 try:jobs.cancel_all()
 except Exception:pass
 sys.stdout.flush();sys.stderr.flush();os._exit(status)
