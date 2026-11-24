"""Only the boundary left untested by the unsupported autosave-operator probe."""
from pathlib import Path
import bpy, sys, tempfile, json, hashlib, os, traceback

root = Path(sys.argv[sys.argv.index('--') + 1]).resolve()
result = {'scope': 'isolated addon register/unregister; native autosave unverified'}
status = 1
try:
    private = root / 'private-temp'
    assert Path(tempfile.gettempdir()).resolve() == private
    assert Path(bpy.app.tempdir).resolve().is_relative_to(private)
    sentinel = private / 'quit.blend'
    sentinel.write_bytes(b'Private probe sentinel; never a user recovery file.\n')
    before = hashlib.sha256(sentinel.read_bytes()).hexdigest()
    sys.path.insert(0, str(Path(bpy.utils.user_resource('SCRIPTS', path='addons'))))
    import building_creator
    if not building_creator._registered:
        building_creator.register()
    result['loaded_file'] = building_creator.__file__
    result['version'] = list(building_creator.bl_info['version'])
    result['available_autosave_operators'] = [x for x in dir(bpy.ops.wm) if 'autosave' in x]
    building_creator.unregister()
    result.update(sentinel_before=before, sentinel_after=hashlib.sha256(sentinel.read_bytes()).hexdigest())
    assert result['sentinel_after'] == before
    result['passed'] = True
    status = 0
except BaseException:
    result['passed'] = False
    result['error'] = traceback.format_exc()
finally:
    (root / 'unregister-probe.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(status)
