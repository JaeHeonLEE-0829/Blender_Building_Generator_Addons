from pathlib import Path
import sys,os,json,unittest,tempfile,traceback
R=Path(__file__).resolve().parents[2];O=Path(sys.argv[sys.argv.index('--')+1]);status=1
try:
 import bpy
 assert Path(tempfile.gettempdir()).resolve()==(O/'private-temp').resolve()
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path[:0]=[str(installed.parent),str(R/'tests/integration'),str(R/'tests/unit')]
 import building_creator
 assert Path(building_creator.__file__).resolve().is_relative_to(installed) and building_creator.bl_info['version']==(0,8,44);building_creator.register()
 from test_asset_surface_native import AssetSurfaceNative
 from test_asset_sources import AssetSourceTests
 import importlib.util
 spec=importlib.util.spec_from_file_location('test_village',R/'tests/unit/test_village.py');unit_village=importlib.util.module_from_spec(spec);spec.loader.exec_module(unit_village);sys.modules['test_village']=unit_village
 from test_village_assets_native import VillageAssetsNative
 names=unittest.defaultTestLoader.getTestCaseNames(AssetSourceTests);fresh=[n for n in unittest.defaultTestLoader.getTestCaseNames(AssetSurfaceNative) if n.startswith('test_surface_')];portable=[n for n in unittest.defaultTestLoader.getTestCaseNames(VillageAssetsNative) if n.startswith('test_assets_')];cases=[AssetSourceTests(n) for n in names]+[AssetSurfaceNative(n) for n in fresh]+[VillageAssetsNative(n) for n in portable];names+=fresh+portable;chosen=sys.argv[sys.argv.index('--')+2:];cases=[c for c in cases if not chosen or c._testMethodName in chosen];names=[c._testMethodName for c in cases];result=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(cases));m=json.loads((R/'.local/environment-v1/full-goal-20261025/asset-surface-source.json').read_text());origins={n:m.__file__ for n,m in sys.modules.items() if n.startswith('building_creator') and getattr(m,'__file__',None)};assert all(Path(v).resolve().is_relative_to(installed) for v in origins.values());(O/'result.json').write_text(json.dumps({'passed':result.wasSuccessful(),'count':result.testsRun,'names':names,'source_sha256':m['source_sha256'],'all_loaded_modules_installed':True,'loaded_modules':origins,'scope':'Native evaluated source UV/shading/custom normal preservation, adapter reflection inverse-transpose, actual bound realization and UV edit detection; existing external/GN/native Asset and portable-copy recovery regression; thumbnail enqueue mocked in existing portable tests'},indent=2),encoding='utf8');status=0 if result.wasSuccessful() else 1
except BaseException:(O/'driver-error.txt').write_text(traceback.format_exc(),encoding='utf8');traceback.print_exc()
finally:sys.stdout.flush();sys.stderr.flush();os._exit(status)
