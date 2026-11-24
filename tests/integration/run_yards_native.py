from pathlib import Path
import sys,json,unittest,os,traceback,tempfile
R=Path(__file__).resolve().parents[2];O=Path(sys.argv[sys.argv.index('--')+1]);status=1
try:
 import bpy
 assert Path(tempfile.gettempdir()).resolve()==(O/'private-temp').resolve()
 sys.path[:0]=[str(Path(bpy.utils.user_resource('SCRIPTS',path='addons'))),str(R/'tests/integration'),str(R/'tests'),str(R/'tests/unit')]
 import building_creator
 assert building_creator.bl_info['version']==(0,8,27)
 from test_yards_native import YardsNative
 names=[n for n in unittest.defaultTestLoader.getTestCaseNames(YardsNative) if n.startswith('test_yard_')]
 selected=sys.argv[sys.argv.index('--')+2:]
 if selected:assert set(selected)<=set(names);names=selected
 result=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(YardsNative(n) for n in names))
 manifest=json.loads((R/'.local/environment-v1/full-goal-20261025/yards-source.json').read_text(encoding='utf8'))
 (O/'result.json').write_text(json.dumps({'passed':result.wasSuccessful(),'count':result.testsRun,'names':names,'source_sha256':manifest['source_sha256'],'loaded_path':building_creator.__file__},indent=2),encoding='utf8');status=0 if result.wasSuccessful() else 1
except BaseException:
 (O/'driver-error.txt').write_text(traceback.format_exc(),encoding='utf8');traceback.print_exc()
finally:
 sys.stdout.flush();sys.stderr.flush();os._exit(status)
