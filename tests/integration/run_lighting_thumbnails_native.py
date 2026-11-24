"""Actual isolated lighting renderer; no UI and no unrelated tests in parallel."""
from pathlib import Path
from unittest.mock import patch
import sys,os,json,tempfile,time,traceback,struct,hashlib
R=Path(__file__).resolve().parents[2];O=Path(sys.argv[sys.argv.index('--')+1]);status=1
try:
 import bpy
 assert Path(tempfile.gettempdir()).resolve()==(O/'private-temp').resolve()
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path[:0]=[str(installed.parent),str(R/'tests/integration')]
 import building_creator
 assert Path(building_creator.__file__).resolve().is_relative_to(installed);building_creator.register()
 from test_look_preview_native import LookPreviewNative
 from building_creator.blender import look_runtime as look,thumbnail_jobs as jobs
 from building_creator.blender.persistence import lighting_presets as library
 from building_creator.blender.village_runtime import inventory
 case=LookPreviewNative();case.setUp();root=O/'preset-library';root.mkdir();doc=look.desired(case.scene)[1];source=doc.dumps();a=library.save(doc,'Copy HDRI',copy_hdri=True,root=root);b=library.save(doc,'Reference HDRI',root=root);before=inventory();original=case.path.read_bytes();pa,pb=library.read(a),library.read(b);out=jobs.lighting(a);same=jobs.lighting(b);assert out==same and len(jobs._queue)==1;start=time.monotonic()
 while jobs.busy():jobs.tick();time.sleep(.05);assert time.monotonic()-start<150
 assert not jobs.error(out),jobs.error(out);data=out.read_bytes();assert struct.unpack('>II',data[16:24])==(320,320) and len(data)>2000;assert before==inventory();assert source==doc.dumps();assert original==case.path.read_bytes();(O/'lighting-thumbnail.png').write_bytes(data);jobs.lighting(a);assert not jobs.busy();metadata={'paths':[str(a),str(b)],'preview_key_shared_for_same_content_despite_independent_preset_ID_and_URI':True,'two_profiles':{'preset_A':pa.data['preset_id'],'preset_B':pb.data['preset_id']},'png_sha256':hashlib.sha256(data).hexdigest(),'width_height':[320,320],'source_sha256':json.loads((R/'.local/environment-v1/full-goal-20261025/lighting-presets-source.json').read_text())['source_sha256'],'original_raw_scene_resources_HDRI_and_template_exact':True,'scope':'actual neutral-sphere/plane HDRI+independent sun Cycles thumbnail, separate factory worker; not the native browser/UI gate'};(O/'result.json').write_text(json.dumps(metadata,indent=2),encoding='utf8');case.tearDown();status=0
except BaseException:(O/'driver-error.txt').write_text(traceback.format_exc(),encoding='utf8');traceback.print_exc()
finally:
 try:jobs.cancel_all()
 except Exception:pass
 sys.stdout.flush();sys.stderr.flush();os._exit(status)
