from pathlib import Path
import sys,os,json,unittest,tempfile,traceback
R=Path(__file__).resolve().parents[2];O=Path(sys.argv[sys.argv.index('--')+1]);status=1
try:
 import bpy
 assert Path(tempfile.gettempdir()).resolve()==(O/'private-temp').resolve()
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path[:0]=[str(installed.parent),str(R/'tests/integration')]
 import building_creator
 assert Path(building_creator.__file__).resolve().is_relative_to(installed);building_creator.register()
 from test_scene_look import LookTests
 sys.path[:]=[p for p in sys.path if Path(p or '.').resolve()!=(R/'src').resolve()]
 result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(LookTests));m=json.loads((R/'.local/environment-v1/full-goal-20261025/look-source.json').read_text());origins={n:m.__file__ for n,m in sys.modules.items() if n.startswith('building_creator') and getattr(m,'__file__',None)};assert all(Path(v).resolve().is_relative_to(installed) for v in origins.values());(O/'result.json').write_text(json.dumps({'passed':result.wasSuccessful(),'count':result.testsRun,'source_sha256':m['source_sha256'],'scope':'existing scene look day/night/release/World edit rejection/persistence failure/composite input guard','all_loaded_modules_installed':True,'loaded_modules':origins},indent=2),encoding='utf8');status=0 if result.wasSuccessful() else 1
except BaseException:(O/'driver-error.txt').write_text(traceback.format_exc(),encoding='utf8');traceback.print_exc()
finally:sys.stdout.flush();sys.stderr.flush();os._exit(status)
