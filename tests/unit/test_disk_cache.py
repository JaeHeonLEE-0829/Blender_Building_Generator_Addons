import json
from pathlib import Path
import tempfile
import unittest
from building_creator.application.services.disk_cache import ManagedCache


class DiskCacheTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.cache = ManagedCache(self.root, quota=30, reserve=0)

    def add(self, category, key, data=b'1234567890'):
        path = self.cache.path(category, key, '.json')
        self.assertTrue(self.cache.write(path, key, category, data))
        return path

    def test_unknown_existing_directory_is_never_adopted(self):
        other = self.root / 'other' / 'managed-v1'
        other.mkdir(parents=True)
        sentinel = other / 'original.blend'
        sentinel.write_bytes(b'keep')
        with self.assertRaises(ValueError):
            ManagedCache(other.parent)
        self.assertEqual(b'keep', sentinel.read_bytes())

    def test_roundtrip_and_corruption_are_verified(self):
        path = self.add('plan', 'source-and-resource-hash')
        reopened = ManagedCache(self.root, quota=30, reserve=0)
        self.assertEqual(b'1234567890', reopened.read(path, 'source-and-resource-hash'))
        self.assertIsNone(reopened.read(path, 'wrong-resource-version'))
        path.write_bytes(b'changed')
        self.assertIsNone(reopened.read(path, 'source-and-resource-hash'))
        reopened.quota = 0
        self.assertFalse(reopened.collect())
        self.assertEqual(b'changed', path.read_bytes())

    def test_eviction_order_and_unregistered_files(self):
        plan = self.add('plan', 'plan')
        rgba = self.add('rgba', 'image')
        scratch = self.add('scratch', 'job')
        sentinel = scratch.parent / 'unrelated.txt'
        sentinel.write_text('do not delete')
        self.cache.quota = 15
        self.assertTrue(self.cache.collect())
        self.assertTrue(plan.exists())
        self.assertFalse(rgba.exists())
        self.assertFalse(scratch.exists())
        self.assertTrue(sentinel.exists())

    def test_live_and_unknown_process_leases_protect_and_dead_release(self):
        path = self.add('tile', 'tile')
        token = self.cache.pin([path])
        self.cache.quota = 0
        self.assertFalse(self.cache.collect())
        self.cache.alive = lambda pid: None
        self.assertFalse(self.cache.collect())
        self.cache.alive = lambda pid: False
        self.assertTrue(self.cache.collect())
        self.assertFalse(path.exists())
        self.assertFalse(token.exists())

    def test_lease_exit_and_write_failure_leave_no_partial_data(self):
        path = self.cache.path('rgba', 'large', '.rgba')
        self.assertFalse(self.cache.write(path, 'large', 'rgba', b'x' * 31))
        self.assertFalse(path.exists())
        self.assertEqual([], list((self.cache.root / 'leases').iterdir()))
        self.assertEqual({}, self.cache._read()['entries'])

    def test_changed_owner_and_path_traversal_are_rejected(self):
        with self.assertRaises(ValueError):
            self.cache._file('../outside/anything.json')
        with self.assertRaises(ValueError):
            self.cache._file('presets/original.json')
        marker = self.cache.root / 'owner.json'
        data = json.loads(marker.read_text())
        data['path'] = 'another-location'
        marker.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            ManagedCache(self.root)

    def test_malformed_lease_blocks_collection(self):
        self.add('scratch', 'job')
        (self.cache.root / 'leases' / 'unknown.json').write_text('{}')
        self.cache.quota = 0
        self.assertFalse(self.cache.collect())

    def test_logical_plan_disk_hit_namespace_and_corruption(self):
        from building_creator.application.services.cache import PlanCache
        from building_creator.core.contracts.generation import GenerationPlan,PlannedComponent
        from building_creator.core.values import new_id,digest
        plan=GenerationPlan(new_id('bldg'),'input',(PlannedComponent.create({'component_id':new_id('cmp')},{'kind':'TEST'}),))
        self.cache.quota=100000
        first=PlanCache();first.configure_disk(self.cache,'source-v1')
        first.put('key',plan)
        second=PlanCache();second.configure_disk(self.cache,'source-v1')
        self.assertEqual(plan.hash,second.get('key').hash)
        second.clear();second.configure_disk(self.cache,'source-v2')
        self.assertIsNone(second.get('key'))
        second.configure_disk(self.cache,'source-v1')
        token=digest(['source-v1','key']);self.cache.path('plan',token,'.json').write_bytes(b'corrupt')
        self.assertIsNone(second.get('key'))

    def test_write_never_replaces_a_changed_or_unregistered_file(self):
        path=self.add('plan','old');path.write_bytes(b'user change')
        self.cache.quota=1000
        self.assertFalse(self.cache.write(path,'old','plan',b'new derived'))
        self.assertEqual(b'user change',path.read_bytes())
        other=self.cache.path('thumbnail','unknown','.png');other.write_bytes(b'user image')
        self.assertFalse(self.cache.write(other,'unknown','thumbnail',b'render'))
        self.assertEqual(b'user image',other.read_bytes())

    def test_batch_reads_still_verify_live_bytes_and_protect_eviction(self):
        self.cache.quota=10000
        first=self.add('tile','first');second=self.add('tile','second')
        with self.cache.read_batch('tile') as read:
            self.assertEqual(b'1234567890',read(first,'first'))
            second.write_bytes(b'user-edit')
            self.assertIsNone(read(second,'second'))
            self.cache.quota=0;self.assertFalse(self.cache.collect())
            self.assertTrue(first.exists());self.assertEqual(b'user-edit',second.read_bytes())
        self.assertEqual([],list((self.cache.root/'leases').iterdir()))

    def test_verified_migration_copies_only_valid_unleased_disposable_entries(self):
        valid=self.add('tile','valid');changed=self.add('tile','changed');changed.write_bytes(b'edited')
        self.cache.quota=10000
        busy=self.add('plan','busy');lease=self.cache.pin([busy]);self.addCleanup(lambda:self.cache.unpin(lease))
        self.add('scratch','job');(self.root/'original.bcvillage.json').write_text('original')
        destination=ManagedCache(self.root/'destination',quota=10000,reserve=0)
        report=destination.migrate_from(self.root)
        self.assertEqual(1,report['copied']);self.assertEqual(1,report['protected'])
        self.assertEqual(1,report['changed_or_missing']);self.assertEqual(1,report['excluded'])
        self.assertEqual(b'1234567890',valid.read_bytes());self.assertEqual(b'edited',changed.read_bytes())
        self.assertEqual('original',(self.root/'original.bcvillage.json').read_text())
        self.assertEqual(1,len(destination._read()['entries']))
        report=destination.migrate_from(self.root,cancelled=lambda:True)
        self.assertTrue(report['cancelled']);self.assertEqual(0,report['copied'])
        with self.assertRaises(ValueError):destination.migrate_from(self.root/'unowned')
        self.assertFalse((self.root/'unowned').exists())

    def test_tile_cache_modes_are_identical_and_full_disk_keeps_ram(self):
        from building_creator.application.services.cache import ComponentCache
        from building_creator.generators.environment import EnvironmentGenerator,hillside
        env=hillside(size=32);expected=EnvironmentGenerator().generate(env)
        self.cache.quota=10000000
        cache=ComponentCache();cache.configure_disk(self.cache,'source')
        first=EnvironmentGenerator(cache);self.assertEqual(expected.hash,first.generate(env).hash)
        disk=ComponentCache();disk.configure_disk(self.cache,'source')
        second=EnvironmentGenerator(disk);self.assertEqual(expected.hash,second.generate(env).hash)
        self.assertEqual(0,second.metrics['terrain_generated']);self.assertGreater(second.metrics['tile_disk_hits'],0)
        memory=EnvironmentGenerator(disk);self.assertEqual(expected.hash,memory.generate(env).hash)
        self.assertGreater(memory.metrics['tile_memory_hits'],0)
        other=ComponentCache();other.configure_disk(self.cache,'different-source')
        self.assertEqual(expected.hash,EnvironmentGenerator(other).generate(env).hash)
        self.assertGreater(other.metrics['misses'],0)
        exhausted=ManagedCache(self.root/'full',quota=0,reserve=0)
        fallback=ComponentCache();fallback.configure_disk(exhausted,'source')
        self.assertEqual(expected.hash,EnvironmentGenerator(fallback).generate(env).hash)
        self.assertGreater(fallback.metrics['write_skipped'],0)
        self.assertEqual(expected.hash,EnvironmentGenerator(fallback).generate(env).hash)
        self.assertGreater(fallback.metrics['memory_hits'],0)

    def test_bulk_publish_has_one_manifest_and_keeps_changed_unknown_files(self):
        from unittest.mock import patch
        from building_creator.application.services import disk_cache as module
        self.cache.quota=100000
        items=[(self.cache.key_path('tile',str(i),'.json'),str(i),'tile',b'payload') for i in range(8)]
        with patch.object(module,'_atomic',wraps=module._atomic) as writes:
            result=self.cache.write_many(items)
        self.assertEqual(8,result['written']);self.assertEqual(2,writes.call_count)
        with patch.object(module,'_atomic',wraps=module._atomic) as writes:
            self.assertTrue(self.cache.collect())
        self.assertEqual(0,writes.call_count,'No eviction must not rewrite the index')
        items[0][0].write_bytes(b'user edit')
        unregistered=self.cache.path('tile','unknown','.json');unregistered.write_bytes(b'original')
        result=self.cache.write_many(items+[(unregistered,'unknown','tile',b'generated')])
        self.assertEqual(2,result['skipped']);self.assertEqual(7,result['reused'])
        self.assertEqual(b'user edit',items[0][0].read_bytes());self.assertEqual(b'original',unregistered.read_bytes())
        self.assertEqual([],list((self.cache.root/'leases').iterdir()))

    def test_bulk_io_failure_removes_only_unchanged_new_unregistered_payloads(self):
        from unittest.mock import patch
        from building_creator.application.services import disk_cache as module
        self.cache.quota=100000
        for edited in (False,True):
            with self.subTest(edited=edited):
                cache=ManagedCache(self.root/str(edited),quota=100000,reserve=0)
                first=cache.key_path('tile','first','.json');second=cache.key_path('tile','second','.json')
                link=module.os.link
                def fail(source,target):
                    if Path(target)==second:
                        if edited:first.write_bytes(b'user edit after creation')
                        raise OSError('Injected payload publication failure')
                    return link(source,target)
                with patch.object(module.os,'link',side_effect=fail):
                    with self.assertRaises(OSError):cache.write_many([(first,'first','tile',b'a'),(second,'second','tile',b'b')])
                self.assertEqual({},cache._read()['entries']);self.assertFalse(second.exists())
                self.assertEqual(edited,first.exists())
                if edited:self.assertEqual(b'user edit after creation',first.read_bytes())
                self.assertEqual([],list((cache.root/'leases').iterdir()))
                self.assertFalse((cache.root/'.write-lock').exists())

    def test_batch_planning_write_exhaustion_leaves_identical_ram_result(self):
        from building_creator.application.services.cache import ComponentCache
        from building_creator.generators.environment import EnvironmentGenerator,hillside
        self.cache.quota=0
        env=hillside(size=32);before=env.dumps();expected=EnvironmentGenerator().generate(env)
        cache=ComponentCache();cache.configure_disk(self.cache,'batch-full')
        plan=EnvironmentGenerator(cache).generate(env)
        self.assertEqual(expected.hash,plan.hash);self.assertEqual(before,env.dumps())
        self.assertGreater(cache.metrics['write_skipped'],0)
        self.assertEqual({},self.cache._read()['entries']);self.assertEqual([],list((self.cache.root/'leases').iterdir()))

    def test_bulk_publication_race_never_overwrites_a_new_user_file(self):
        from unittest.mock import patch
        from building_creator.application.services import disk_cache as module
        self.cache.quota=100000
        path=self.cache.key_path('tile','race','.json')
        def external_creation(source,target):
            Path(target).write_bytes(b'new user file');raise FileExistsError('Created concurrently')
        with patch.object(module.os,'link',side_effect=external_creation):
            result=self.cache.write_many([(path,'race','tile',b'generated')])
        self.assertEqual(1,result['skipped']);self.assertEqual(b'new user file',path.read_bytes())
        self.assertEqual({},self.cache._read()['entries']);self.assertEqual([],list((self.cache.root/'leases').iterdir()))


if __name__ == '__main__':
    unittest.main()
