"""Real off-process preset/source previews, deduplication, and untouched scene."""
from pathlib import Path
import sys,tempfile,time,json,struct
from unittest.mock import patch
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'src'))
import bpy,building_creator
from building_creator.blender import runtime,thumbnail_jobs as jobs,cache_runtime,preset_browser_index as indexing
from building_creator.blender.persistence import presets
from building_creator.profiles.authoring import create_blueprint
from building_creator.application.commands.designs import capture_preset

building_creator.register()
try:
    with tempfile.TemporaryDirectory() as folder,patch.object(cache_runtime,'preferences',return_value=SimpleNamespace(
            cache_root='',cache_enabled=False,cache_gib=1,reserve_gib=0,cache_setup_dismissed=False)),patch.object(presets,'directory',return_value=Path(folder)/'presets'):
        cache_runtime.shutdown();root=Path(folder)/'presets';root.mkdir()
        scene=bpy.context.scene
        with runtime.MutationGuard():
            bp,plan,_=runtime.service(scene).generate(create_blueprint('HOUSE',parameters={
                'building.style':'TOKYO_SHOWA','building.archetype':'U','vegetation.count':0}))
        signature=runtime.service(scene).adapter.snapshot_signature(bp.building_id)
        before={s.name:[o.as_pointer() for o in s.objects] for s in bpy.data.scenes}
        path=presets.save(capture_preset(bp,'Showa house'),root)
        library=indexing.get_library('DESIGN',scene);library.poll()
        from building_creator.core.preset_groups import ALL
        assert len(library.store.items(library.items,ALL,'Showa house'))==1
        assert not library.store.items(library.items,ALL,'does not exist')
        # Native TIMER/search/click/input ownership is covered by browser_native.py.
        png=jobs.preset(path);jobs.preset(path)
        source=jobs.design(bp.building_id);jobs.design(bp.building_id)
        assert len(jobs._queue)==2
        start=time.monotonic()
        while jobs.busy():
            jobs.tick();time.sleep(.05)
            assert time.monotonic()-start<150,'Thumbnail worker timeout'
        for image in (png,source):
            assert not jobs.error(image),jobs.error(image)
            data=image.read_bytes();assert struct.unpack('>II',data[16:24])==(320,320)
            assert len(data)>2000
        assert png.read_bytes()==source.read_bytes(),'Preset and saved realization preview should agree'
        assert signature==runtime.service(scene).adapter.snapshot_signature(bp.building_id)
        assert before=={s.name:[o.as_pointer() for o in s.objects] for s in bpy.data.scenes}
        jobs.preset(path);assert not jobs.busy(),'Finished thumbnails must be cached'
        jobs.preset(path,force=True);jobs.tick();assert jobs._process
        jobs.cancel_all();assert not jobs.busy()
        print('PASS: preset/source rendered, identical pixels, queue deduplicated/cached/cancelled; scene preserved')
finally:
    jobs.cancel_all();building_creator.unregister()
