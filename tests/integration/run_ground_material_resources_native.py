from pathlib import Path
import sys,os,json,unittest,tempfile,traceback
R=Path(__file__).resolve().parents[2];O=Path(sys.argv[sys.argv.index('--')+1]);status=1
try:
 import bpy
 assert Path(tempfile.gettempdir()).resolve()==(O/'private-temp').resolve()
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path[:0]=[str(installed.parent),str(R/'tests/integration'),str(R/'tests/unit')]
 import building_creator
 assert Path(building_creator.__file__).resolve().is_relative_to(installed) and building_creator.bl_info['version']==(0,8,46);building_creator.register()
 from test_ground_material_resources_native import GroundMaterialResourcesNative
 from test_material_resources_native import MaterialResourceNative
 cases=[GroundMaterialResourcesNative(n) for n in unittest.defaultTestLoader.getTestCaseNames(GroundMaterialResourcesNative)]
 cases += [MaterialResourceNative(n) for n in ('test_static_image_ramp_and_multiple_output_flags_roundtrip_without_source_changes','test_actual_044_legacy_observation_hash_contract_is_preserved','test_existing_transaction_static_resource_failure_restores_raw_Text_IDs_and_all_native_IDs')]
 wanted=sys.argv[sys.argv.index('--')+2:];cases=[c for c in cases if not wanted or c._testMethodName in wanted]
 result=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(cases));manifest=json.loads((R/'.local/environment-v1/full-goal-20261025/ground-material-resources-source.json').read_text(encoding='utf8'));origins={n:m.__file__ for n,m in sys.modules.items() if n.startswith('building_creator') and getattr(m,'__file__',None)};assert all(Path(p).resolve().is_relative_to(installed) for p in origins.values())
 (O/'result.json').write_text(json.dumps({'passed':result.wasSuccessful(),'count':result.testsRun,'names':[c._testMethodName for c in cases],'source_sha256':manifest['source_sha256'],'all_loaded_modules_installed':True,'loaded_modules':origins,'scope':'Native editable-ground independent image cloning, metadata/interpretation edit detection, exact failure ownership, shared static image codec and legacy observations. No ground bundle or actual UI claim.'},indent=2),encoding='utf8');status=0 if result.wasSuccessful() else 1
except BaseException:(O/'driver-error.txt').write_text(traceback.format_exc(),encoding='utf8');traceback.print_exc()
finally:sys.stdout.flush();sys.stderr.flush();os._exit(status)
