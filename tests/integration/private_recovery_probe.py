"""Reproduce native file boundaries only inside a verified isolated temp root."""
from pathlib import Path
import bpy,sys,tempfile,json,hashlib,os
O=Path(sys.argv[sys.argv.index('--')+1]).resolve();R=Path(__file__).resolve().parents[2];root=O/'private-temp';sentinel=root/'quit.blend';wanted=hashlib.sha256(sentinel.read_bytes()).hexdigest()
assert Path(tempfile.gettempdir()).resolve()==root and Path(bpy.app.tempdir).resolve().is_relative_to(root)
sys.path.insert(0,str(Path(bpy.utils.user_resource('SCRIPTS',path='addons'))));import building_creator
if not building_creator._registered:building_creator.register()
states=[]
def observe(at):
 states.append({'at':at,'exists':sentinel.exists(),'sha256':hashlib.sha256(sentinel.read_bytes()).hexdigest() if sentinel.exists() else None});(O/'recovery-boundaries.json').write_text(json.dumps({'expected_sha256':wanted,'steps':states},indent=2),encoding='utf8')
observe('initial');bpy.ops.wm.open_mainfile(filepath=str(R/'.local/environment-v1/full-goal-20261025/ui-regions/Untitled.blend'));observe('native open')
bpy.ops.wm.save_as_mainfile(filepath=str(O/'private-copy.blend'));observe('native save')
bpy.ops.wm.save_autosave();observe('native autosave');building_creator.unregister();observe('addon unregister')
assert all(x['sha256']==wanted for x in states),states
sys.stdout.flush();sys.stderr.flush();os._exit(0)
