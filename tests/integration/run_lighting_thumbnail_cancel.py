from pathlib import Path
import sys,os,json,unittest,tempfile,traceback
R=Path(__file__).resolve().parents[2];O=Path(sys.argv[sys.argv.index('--')+1]);status=1
try:
 import bpy
 assert Path(tempfile.gettempdir()).resolve()==(O/'private-temp').resolve()
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path[:0]=[str(installed.parent),str(R/'tests/integration')]
 import building_creator
 assert Path(building_creator.__file__).resolve().is_relative_to(installed);building_creator.register()
 from test_lighting_thumbnail_lifecycle import LightingThumbnailLifecycle
 result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromName('test_running_lighting_worker_cancel_preserves_sources_and_unrelated_private_file',LightingThumbnailLifecycle));m=json.loads((R/'.local/environment-v1/full-goal-20261025/lighting-presets-source.json').read_text());(O/'result.json').write_text(json.dumps({'passed':result.wasSuccessful(),'count':result.testsRun,'source_sha256':m['source_sha256'],'scope':'actual lighting worker cancellation and post-render source edit; not the full cache/failure matrix'},indent=2),encoding='utf8');status=0 if result.wasSuccessful() else 1
except BaseException:(O/'driver-error.txt').write_text(traceback.format_exc(),encoding='utf8');traceback.print_exc()
finally:sys.stdout.flush();sys.stderr.flush();os._exit(status)
