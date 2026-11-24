"""Private-process cache configuration and real thumbnail cancellation."""
from pathlib import Path
import sys,tempfile,time,unittest
from types import SimpleNamespace
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'src'))
import bpy,building_creator
from building_creator.blender import cache_runtime as cache,thumbnail_jobs as jobs,runtime
from building_creator.blender.persistence import presets
from building_creator.application.commands.designs import capture_preset
from building_creator.profiles.authoring import create_blueprint


class CacheRuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):building_creator.register()
    @classmethod
    def tearDownClass(cls):building_creator.unregister()

    def setUp(self):
        cache.shutdown()
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.prefs=SimpleNamespace(cache_root='',cache_enabled=False,cache_gib=1,reserve_gib=0,cache_setup_dismissed=False)
        self.patch=patch.object(cache,'preferences',return_value=self.prefs);self.patch.start()
        self.addCleanup(self.patch.stop);self.addCleanup(cache.shutdown)

    def test_temporary_default_explicit_persistence_and_unknown_folder_refusal(self):
        original={s.name:s.as_pointer() for s in bpy.data.scenes}
        transient=cache.store().root
        self.assertFalse(cache.status()['persistent']);self.assertTrue(transient.exists())
        chosen=Path(self.temp.name)/'chosen';chosen.mkdir()
        sentinel=chosen/'keep.blend';sentinel.write_bytes(b'original')
        cache.configure(str(chosen))
        self.assertFalse(transient.exists());self.assertTrue(cache.status()['persistent'])
        self.assertEqual(chosen/'managed-v1',cache.store().root)
        unknown=Path(self.temp.name)/'unknown'/'managed-v1';unknown.mkdir(parents=True)
        (unknown/'original.txt').write_text('keep')
        previous=cache.store().root
        with self.assertRaises(ValueError):cache.configure(str(unknown.parent))
        self.assertEqual(previous,cache.store().root)
        cache.configure()
        self.assertFalse(cache.status()['persistent']);self.assertTrue(previous.exists())
        self.assertEqual(b'original',sentinel.read_bytes())
        self.assertEqual(original,{s.name:s.as_pointer() for s in bpy.data.scenes})

    def test_real_thumbnail_worker_cancel_keeps_existing_cover_and_cleans_scratch(self):
        with runtime.MutationGuard():
            bp,plan,_=runtime.service(bpy.context.scene).generate(create_blueprint('HOUSE',parameters={
                'building.floor_count':1,'facade.bays':1,'vegetation.count':0}))
        path=presets.save(capture_preset(bp,'Cache test'),self.temp.name)
        cover=path.with_suffix('.png');cover.write_bytes(b'original-cover')
        output=jobs.preset(path,force=True)
        jobs.tick();self.assertIsNotNone(jobs._process)
        self.assertEqual(b'original-cover',cover.read_bytes())
        jobs.cancel_all()
        self.assertEqual(b'original-cover',cover.read_bytes())
        self.assertEqual([],list(cache.directory('scratch').iterdir()))
        self.assertEqual([],list((cache.store().root/'leases').iterdir()))

    def test_selected_full_cache_uses_session_without_changing_preferences(self):
        chosen=Path(self.temp.name)/'full';cache.configure(str(chosen));primary=cache.store()
        self.prefs.cache_gib=0
        alternative=cache.derived_store(1000)
        self.assertNotEqual(primary.root,alternative.root)
        self.assertEqual(str(chosen.resolve()),self.prefs.cache_root);self.assertTrue(self.prefs.cache_enabled)
        self.assertTrue(cache.status()['persistent']);self.assertTrue(cache.status()['fallback'])
        path=alternative.path('rgba','fallback','.rgba')
        self.assertTrue(alternative.write(path,'fallback','rgba',b'pixels'))
        self.assertEqual(b'pixels',alternative.read(path,'fallback'))
        fallback_root=alternative.root
        cache.shutdown();self.assertFalse(fallback_root.exists());self.assertTrue(primary.root.exists())

    def test_explicit_migration_operator_copies_and_preserves_source(self):
        from building_creator.application.services.disk_cache import ManagedCache
        source=ManagedCache(Path(self.temp.name)/'old',reserve=0)
        path=source.path('tile','sample','.json');source.write(path,'sample','tile',b'verified')
        destination=Path(self.temp.name)/'new';cache.configure(str(destination))
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.cache_migrate(directory=str(source.root.parent)))
        self.assertEqual(b'verified',path.read_bytes())
        copied=cache.store().root/path.relative_to(source.root)
        self.assertEqual(b'verified',cache.store().read(copied,'sample'))

    def test_browser_decode_uses_ram_if_the_selected_store_cannot_write(self):
        from building_creator.blender import preset_browser_index as indexing,city_catalog
        cover=Path(self.temp.name)/'cover.png'
        image=bpy.data.images.new('Cache fallback test',width=16,height=16)
        try:
            image.filepath_raw=str(cover);image.file_format='PNG';image.save()
        finally:bpy.data.images.remove(image)
        root=Path(self.temp.name)/'presets';root.mkdir()
        metadata={'preset:test':{'key':'preset:test','name':'Test','profile':'HOUSE','thumbnail':str(cover)}}
        with patch.object(presets,'directory',return_value=root),patch.object(city_catalog,'entries',return_value=metadata):
            library=indexing.BrowserLibrary('DESIGN',bpy.context.scene)
            library.cache_store.quota=0
            try:
                self.assertTrue(library.poll(),library.error)
                item=next(iter(library.items.values()))
                self.assertIn(item['preview'],library.memory_previews)
                self.assertEqual(256*256*4,len(library.preview_bytes(item['preview'])))
                self.assertFalse((library.cache/item['preview']).exists())
            finally:
                for lease in library.leases:library.cache_store.unpin(lease)

    def test_migration_operator_keeps_verified_tile_bundles_reusable(self):
        import hashlib
        from building_creator.application.services.disk_cache import ManagedCache
        from building_creator.application.services.cache import ComponentCache
        from building_creator.generators.environment import EnvironmentGenerator,hillside
        source=ManagedCache(Path(self.temp.name)/'packed-source',reserve=0)
        env=hillside(size=32);before=env.dumps();tiles=ComponentCache();tiles.configure_disk(source,'test-runtime')
        plan=EnvironmentGenerator(tiles).generate(env)
        files={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in source.root.glob('tile/*.tilepack')}
        self.assertTrue(files)
        cache.configure(str(Path(self.temp.name)/'packed-destination'))
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.cache_migrate(directory=str(source.root.parent)))
        copied=ComponentCache();copied.configure_disk(cache.store(),'test-runtime');planner=EnvironmentGenerator(copied)
        self.assertEqual(plan.hash,planner.generate(env).hash);self.assertEqual(before,env.dumps())
        self.assertEqual(0,planner.metrics['terrain_generated']);self.assertEqual(0,planner.metrics['scatter_generated'])
        self.assertGreater(copied.metrics['pack_reads'],0)
        self.assertTrue(all(p.exists() and hashlib.sha256(p.read_bytes()).hexdigest()==sha for p,sha in files.items()))
        self.assertEqual([],list((source.root/'leases').iterdir()))
        self.assertEqual([],list((cache.store().root/'leases').iterdir()))

    def small_preset(self):
        bp=create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0})
        return presets.save(capture_preset(bp,'Lifecycle test'),self.temp.name)

    def test_immutable_thumbnail_refresh_keeps_leased_and_user_edited_preview(self):
        cache.configure(str(Path(self.temp.name)/'primary'));owner=cache.store();output=owner.path('thumbnail','first','.png')
        self.assertTrue(owner.write(output,'blueprint','thumbnail',b'old-preview'))
        with owner.lease(output):
            fresh=jobs._publish_design(output,'blueprint',b'fresh-preview')
            self.assertNotEqual(output,fresh);self.assertEqual(b'old-preview',output.read_bytes())
            self.assertEqual(b'fresh-preview',owner.read(fresh,'blueprint'))
        output.write_bytes(b'user change')
        self.assertEqual(fresh,jobs._publish_design(output,'blueprint',b'fresh-preview'))
        self.assertEqual(b'user change',output.read_bytes());self.assertIsNone(cache._fallback_store)

    def test_thumbnail_scratch_and_output_hold_leases_in_their_respective_stores(self):
        cache.configure(str(Path(self.temp.name)/'primary'));self.prefs.cache_gib=2/1024
        with runtime.MutationGuard():
            bp,_,_=runtime.service(bpy.context.scene).generate(create_blueprint('HOUSE',parameters={
                'building.floor_count':1,'facade.bays':1,'vegetation.count':0}))
        output=jobs.design(bp.building_id,force=True);self.assertTrue(output.is_relative_to(cache.store().root))
        jobs.tick();self.assertIsNotNone(jobs._process,jobs.error(output))
        owners={owner.root for owner,_ in jobs._leases};self.assertEqual({cache.store().root,cache.temporary_store().root},owners)
        with self.assertRaises(ValueError):cache.configure(str(Path(self.temp.name)/'new'))
        jobs.cancel_all();self.assertFalse(jobs.busy());self.assertEqual([],jobs._leases)
        for root in owners:self.assertEqual([],list((root/'leases').iterdir()))

    def test_both_stores_full_preserves_cover_and_decodes_original_in_ram(self):
        path=self.small_preset();cover=path.with_suffix('.png');cover.write_bytes(b'original cover')
        cache.configure(str(Path(self.temp.name)/'full'));self.prefs.cache_gib=0;fallback=cache.temporary_store();fallback.quota=0
        jobs.preset(path,force=True);jobs.tick()
        self.assertFalse(jobs.busy());self.assertIsNone(jobs._process);self.assertTrue(jobs.error(cover))
        self.assertEqual(b'original cover',cover.read_bytes());self.assertEqual([],jobs._files);self.assertEqual([],jobs._leases)
        for owner in (cache.store(),fallback):self.assertEqual([],list((owner.root/'leases').iterdir()))
        # Existing source images still have the already-supported bounded RAM path.
        from building_creator.blender import preset_browser_index as indexing,city_catalog
        png=Path(self.temp.name)/'source.png';image=bpy.data.images.new('RAM source',width=16,height=16)
        try:image.filepath_raw=str(png);image.file_format='PNG';image.save()
        finally:bpy.data.images.remove(image)
        root=Path(self.temp.name)/'library';root.mkdir()
        metadata={'preset:ram':{'key':'preset:ram','name':'RAM','profile':'HOUSE','thumbnail':str(png)}}
        with patch.object(presets,'directory',return_value=root),patch.object(city_catalog,'entries',return_value=metadata):
            library=indexing.BrowserLibrary('DESIGN',bpy.context.scene)
            try:
                self.assertTrue(library.poll(),library.error);item=next(iter(library.items.values()))
                self.assertIn(item['preview'],library.memory_previews);self.assertEqual(256*256*4,len(library.preview_bytes(item['preview'])))
            finally:
                for token in library.leases:library.cache_store.unpin(token)

    def test_root_switch_refuses_a_still_running_cancelled_planner_without_blocking(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        from building_creator.blender import environment_runtime
        original=cache.store().root;entered=Event();release=Event()
        def work():
            with environment_runtime.tile_cache.read_session():entered.set();release.wait(5)
        with ThreadPoolExecutor(max_workers=1) as pool:
            future=pool.submit(work);self.assertTrue(entered.wait(5))
            try:
                with self.assertRaises(ValueError):cache.configure(str(Path(self.temp.name)/'new'))
                self.assertEqual(original,cache.store().root);self.assertTrue(original.exists())
            finally:release.set();future.result(timeout=5)
        self.assertFalse(environment_runtime.tile_cache.planning)
        cache.configure(str(Path(self.temp.name)/'new'));self.assertFalse(original.exists())

    def test_completed_thumbnail_cancel_and_late_timer_do_not_publish(self):
        path=self.small_preset();cover=path.with_suffix('.png');cover.write_bytes(b'original cover')
        jobs.preset(path,force=True);jobs.tick();process=jobs._process;self.assertIsNotNone(process)
        process.wait(timeout=60)  # Worker has finished; publication has not run.
        jobs.cancel_all();self.assertIsNone(jobs.tick());self.assertEqual(b'original cover',cover.read_bytes())
        self.assertFalse(jobs.busy());self.assertEqual([],jobs._files);self.assertEqual([],jobs._leases)

    def test_migration_finish_is_idempotent_under_cancel_and_late_callback(self):
        from concurrent.futures import Future
        from unittest.mock import Mock
        future=Future();future.set_result({'cancelled':True,'copied':1})
        dummy=SimpleNamespace(_finished=False,_result={'CANCELLED'},_future=future,_timer=None,_pool=Mock(),report=Mock())
        self.assertEqual({'CANCELLED'},cache.BC_OT_cache_migrate._finish(dummy,bpy.context))
        self.assertEqual({'CANCELLED'},cache.BC_OT_cache_migrate._finish(dummy,bpy.context))
        dummy._pool.shutdown.assert_called_once_with(wait=True);dummy.report.assert_called_once()

    def test_z_reload_cancels_child_before_discarding_temporary_store(self):
        from building_creator.blender.village_runtime import inventory
        path=self.small_preset();cover=path.with_suffix('.png');cover.write_bytes(b'original cover')
        before=inventory();jobs.preset(path,force=True);jobs.tick();process=jobs._process;root=cache.store().root
        self.assertIsNotNone(process);building_creator.unregister();self.assertIsNotNone(process.poll())
        self.assertFalse(root.exists());self.assertEqual(b'original cover',cover.read_bytes())
        building_creator.register();self.assertEqual(before,inventory());self.assertFalse(jobs.busy())


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(CacheRuntimeTests))
    if not result.wasSuccessful():raise RuntimeError('Cache runtime validation failed')
