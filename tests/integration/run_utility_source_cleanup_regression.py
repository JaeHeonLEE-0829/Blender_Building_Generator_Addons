from pathlib import Path
import sys,json,unittest,os,tempfile,traceback
R=Path(r'D:\blender_background_generator_addon');O=Path(sys.argv[sys.argv.index('--')+1]);status=1
try:
 import bpy
 assert Path(tempfile.gettempdir()).resolve()==(O/'private-temp').resolve()
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path[:0]=[str(installed.parent),str(R/'tests/integration'),str(R/'tests/unit')]
 import building_creator
 assert Path(building_creator.__file__).resolve().is_relative_to(installed)
 from test_village import VillageIntegrationTests
 from test_utility_network_native import UtilityNetworkNative
 specs=[(VillageIntegrationTests,'test_import_failures_leave_no_sources_meshes_or_other_ids'),(UtilityNetworkNative,'test_utility_source_discard_never_purges_preexisting_owned_flag_orphans')];result=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(cls(name) for cls,name in specs));m=json.loads((R/'.local/environment-v1/full-goal-20261025/utility-source.json').read_text());origins={n:m.__file__ for n,m in sys.modules.items() if n.startswith('building_creator') and getattr(m,'__file__',None)};assert all(Path(v).resolve().is_relative_to(installed) for v in origins.values());(O/'result.json').write_text(json.dumps({'passed':result.wasSuccessful(),'count':result.testsRun,'source_sha256':m['source_sha256'],'names':[c.__name__+'.'+n for c,n in specs],'loaded_modules':origins,'scope':'only failed SOURCE cleanup case after adding exact semantic GN allocation receipt, plus source-local deletion/preexisting orphan protection'},indent=2),encoding='utf8');status=0 if result.wasSuccessful() else 1
except BaseException:(O/'driver-error.txt').write_text(traceback.format_exc(),encoding='utf8');traceback.print_exc()
finally:sys.stdout.flush();sys.stderr.flush();os._exit(status)
