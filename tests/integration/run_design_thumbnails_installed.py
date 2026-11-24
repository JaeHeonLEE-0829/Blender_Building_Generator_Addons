from pathlib import Path
import sys,os,json,tempfile,traceback,runpy
R=Path(__file__).resolve().parents[2];O=Path(sys.argv[sys.argv.index('--')+1]);status=1
try:
 import bpy
 assert Path(tempfile.gettempdir()).resolve()==(O/'private-temp').resolve()
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path.insert(0,str(installed.parent))
 import building_creator
 assert Path(building_creator.__file__).resolve().is_relative_to(installed)
 runpy.run_path(str(R/'tests/integration/test_design_thumbnails.py'),run_name='installed_design_thumbnail_regression')
 origins={n:m.__file__ for n,m in sys.modules.items() if n.startswith('building_creator') and getattr(m,'__file__',None)};assert all(Path(v).resolve().is_relative_to(installed) for v in origins.values());m=json.loads((R/'.local/environment-v1/full-goal-20261025/lighting-presets-source.json').read_text());(O/'result.json').write_text(json.dumps({'passed':True,'source_sha256':m['source_sha256'],'scope':'existing actual off-process building preset/source Cycles thumbnails, identical output, source scene preserved, dedupe/cache/cancel; not lighting thumbnail proof','all_loaded_modules_installed':True,'loaded_modules':origins},indent=2),encoding='utf8');status=0
except BaseException:(O/'driver-error.txt').write_text(traceback.format_exc(),encoding='utf8');traceback.print_exc()
finally:sys.stdout.flush();sys.stderr.flush();os._exit(status)
