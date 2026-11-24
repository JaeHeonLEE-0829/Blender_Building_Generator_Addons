from pathlib import Path
import sys,json,unittest,os,tempfile,traceback
R=Path(r'D:\blender_background_generator_addon');O=Path(sys.argv[sys.argv.index('--')+1]);status=1
try:
 import bpy
 assert Path(tempfile.gettempdir()).resolve()==(O/'private-temp').resolve()
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path[:0]=[str(installed.parent),str(R/'tests/integration'),str(R/'tests/unit')]
 import building_creator
 assert Path(building_creator.__file__).resolve().is_relative_to(installed)
 from test_utility_curves_native import UtilityCurveNative
 from test_utility_network_native import UtilityNetworkNative
 from test_ground_modes import GroundModesIntegrationTests
 from test_village import VillageIntegrationTests
 specs=[(UtilityCurveNative,'test_native_curve_32_segments_exact_observation_and_frame_data_reuse'),(UtilityCurveNative,'test_curve_corruption_write_cancel_persist_restore_and_user_orphan_preserved'),(GroundModesIntegrationTests,'test_copy_failure_before_after_apply_and_after_persist_restores_every_id'),(GroundModesIntegrationTests,'test_copy_cancel_after_actual_mesh_creation_restores_resources'),(VillageIntegrationTests,'test_import_failures_leave_no_sources_meshes_or_other_ids'),(UtilityNetworkNative,'test_utility_authoring_stage_failure_write_cancel_and_corruption_restore_all_ids'),(UtilityNetworkNative,'test_utility_102_japanese_real_curves_and_road_clearance_rejection')]
 suite=unittest.TestSuite(cls(name) for cls,name in specs);result=unittest.TextTestRunner(verbosity=2).run(suite);m=json.loads((R/'.local/environment-v1/full-goal-20261025/utility-source.json').read_text(encoding='utf8'));origins={n:m.__file__ for n,m in sys.modules.items() if n.startswith('building_creator') and getattr(m,'__file__',None)};assert all(Path(v).resolve().is_relative_to(installed) for v in origins.values());(O/'result.json').write_text(json.dumps({'passed':result.wasSuccessful(),'count':result.testsRun,'names':[cls.__name__+'.'+name for cls,name in specs],'source_sha256':m['source_sha256'],'loaded_path':building_creator.__file__,'all_loaded_modules_installed':True,'loaded_modules':origins,'scope':'changed exact allocation ownership paths, source failure cleanup, native Curve recovery, Japanese ports and actual road clearance; not full historical suite'},indent=2),encoding='utf8');status=0 if result.wasSuccessful() else 1
except BaseException:(O/'driver-error.txt').write_text(traceback.format_exc(),encoding='utf8');traceback.print_exc()
finally:sys.stdout.flush();sys.stderr.flush();os._exit(status)
