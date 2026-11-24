from pathlib import Path
import sys,json,unittest,os,traceback,tempfile
R=Path(r'C:\blender_background_generator_addon');O=Path(sys.argv[sys.argv.index('--')+1]);status=1
try:
 import bpy
 assert Path(tempfile.gettempdir()).resolve()==(O/'private-temp').resolve()
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'));sys.path[:0]=[str(installed),str(R/'tests/integration'),str(R/'tests'),str(R/'tests/unit')]
 import building_creator
 assert building_creator.bl_info['version']==(0,8,32)
 from test_road_crossings_native import RoadCrossingsNative
 names=[n for n in unittest.defaultTestLoader.getTestCaseNames(RoadCrossingsNative) if n.startswith('test_crossing_')];selected=sys.argv[sys.argv.index('--')+2:]
 if selected:assert set(selected)<=set(names);names=selected
 result=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(RoadCrossingsNative(n) for n in names));manifest=json.loads((R/'.local/environment-v1/full-goal-20261025/crossings-source.json').read_text(encoding='utf8'));origins={n:m.__file__ for n,m in sys.modules.items() if n.startswith('building_creator') and getattr(m,'__file__',None)};assert all(Path(p).resolve().is_relative_to(installed/'building_creator') for p in origins.values());(O/'result.json').write_text(json.dumps({'passed':result.wasSuccessful(),'count':result.testsRun,'names':names,'source_sha256':manifest['source_sha256'],'loaded_path':building_creator.__file__,'all_loaded_modules_installed':True,'loaded_modules':origins},indent=2),encoding='utf8');status=0 if result.wasSuccessful() else 1
except BaseException:
 (O/'driver-error.txt').write_text(traceback.format_exc(),encoding='utf8');traceback.print_exc()
finally:
 sys.stdout.flush();sys.stderr.flush();os._exit(status)
