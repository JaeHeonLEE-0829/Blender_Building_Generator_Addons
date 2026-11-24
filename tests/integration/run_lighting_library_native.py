from pathlib import Path
import sys,os,json,unittest,tempfile,traceback
R=Path(__file__).resolve().parents[2];O=Path(sys.argv[sys.argv.index('--')+1]);status=1
try:
 import bpy
 assert Path(tempfile.gettempdir()).resolve()==(O/'private-temp').resolve()
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path[:0]=[str(installed.parent),str(R/'tests/integration')]
 import building_creator
 assert Path(building_creator.__file__).resolve().is_relative_to(installed) and building_creator.bl_info['version']==(0,8,37);building_creator.register()
 from test_lighting_library_native import LightingLibraryNative
 names=sys.argv[sys.argv.index('--')+2:] or [n for n in unittest.defaultTestLoader.getTestCaseNames(LightingLibraryNative) if n.startswith('test_lighting_library_')];result=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(LightingLibraryNative(n) for n in names));manifest=json.loads((R/'.local/environment-v1/full-goal-20261025/lighting-presets-source.json').read_text());origins={n:m.__file__ for n,m in sys.modules.items() if n.startswith('building_creator') and getattr(m,'__file__',None)};assert all(Path(v).resolve().is_relative_to(installed) for v in origins.values());(O/'result.json').write_text(json.dumps({'passed':result.wasSuccessful(),'count':result.testsRun,'names':names,'source_sha256':manifest['source_sha256'],'loaded_path':building_creator.__file__,'all_loaded_modules_installed':True,'loaded_modules':origins,'scope':'lighting preset immutable library/HDRI copy and reference, source/path guards, exact I/O failure cleanup and changed file protection; UI not implemented yet'},indent=2),encoding='utf8');status=0 if result.wasSuccessful() else 1
except BaseException:(O/'driver-error.txt').write_text(traceback.format_exc(),encoding='utf8');traceback.print_exc()
finally:sys.stdout.flush();sys.stderr.flush();os._exit(status)
