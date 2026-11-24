from pathlib import Path
import sys,os,json,unittest,tempfile,traceback
R=Path(__file__).resolve().parents[2];O=Path(sys.argv[sys.argv.index('--')+1]);status=1
try:
 import bpy
 assert Path(tempfile.gettempdir()).resolve()==(O/'private-temp').resolve()
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path[:0]=[str(installed.parent),str(R/'tests/unit'),str(R/'tests/integration')]
 import building_creator
 assert Path(building_creator.__file__).resolve().is_relative_to(installed) and building_creator.bl_info['version']==(0,8,42);building_creator.register()
 from test_village_textures_native import VillageTexturesNative
 from test_village_lighting_native import VillageLightingNative
 names=[n for n in unittest.defaultTestLoader.getTestCaseNames(VillageTexturesNative) if n.startswith('test_textures_')]; cases=[VillageTexturesNative(n) for n in names]; names2=[n for n in unittest.defaultTestLoader.getTestCaseNames(VillageLightingNative) if n.startswith('test_lighting_')]; cases.extend(VillageLightingNative(n) for n in names2); names+=names2; result=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(cases));m=json.loads((R/'.local/environment-v1/full-goal-20261025/village-textures-source.json').read_text());origins={n:m.__file__ for n,m in sys.modules.items() if n.startswith('building_creator') and getattr(m,'__file__',None)};assert all(Path(v).resolve().is_relative_to(installed) for v in origins.values());(O/'result.json').write_text(json.dumps({'passed':result.wasSuccessful(),'count':result.testsRun,'names':names,'source_sha256':m['source_sha256'],'all_loaded_modules_installed':True,'loaded_modules':origins,'scope':'portable surface image copies, all four existing material channels, source changes, exact atomic image/file/native rollback plus existing lighting Publication regression; SAVE thumbnail enqueue mocked'},indent=2),encoding='utf8');status=0 if result.wasSuccessful() else 1
except BaseException:(O/'driver-error.txt').write_text(traceback.format_exc(),encoding='utf8');traceback.print_exc()
finally:sys.stdout.flush();sys.stderr.flush();os._exit(status)
