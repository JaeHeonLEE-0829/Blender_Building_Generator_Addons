import hashlib
from pathlib import Path
import tempfile
import unittest
from contextlib import contextmanager
from unittest.mock import patch
from building_creator.application.services import disk_cache
from building_creator.application.services.disk_cache import ManagedCache


class CacheSafetyTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.cache=ManagedCache(self.temp.name,quota=1000,reserve=0)

    def test_single_publication_never_replaces_concurrently_created_user_file(self):
        path=self.cache.path('tile','race','.json');link=disk_cache.os.link
        def create(a,b):
            if Path(b)==path:path.write_bytes(b'user-created-concurrently')
            return link(a,b)
        with patch.object(disk_cache.os,'link',side_effect=create):self.assertFalse(self.cache.write(path,'race','tile',b'derived'))
        self.assertEqual(b'user-created-concurrently',path.read_bytes());self.assertEqual({},self.cache._read()['entries'])

    def test_immutable_payloads_reuse_without_allocating_at_full_quota(self):
        path=self.cache.path('tile','key','.json');self.assertTrue(self.cache.write(path,'key','tile',b'old'))
        with self.cache.lease(path):
            self.cache.quota=0
            self.assertTrue(self.cache.write(path,'key','tile',b'old'))
            self.assertFalse(self.cache.write(path,'key','tile',b'new'))
            self.assertFalse(self.cache.collect())
        self.assertEqual(b'old',path.read_bytes())

    def test_missing_registered_payload_has_net_quota_and_actual_disk_admission(self):
        self.cache.quota=10;path=self.cache.path('tile','key','.json')
        self.assertTrue(self.cache.write(path,'key','tile',b'0123456789'));path.unlink()
        self.assertTrue(self.cache.write(path,'key','tile',b'0123456789'))
        self.assertEqual(10,sum(e['size'] for e in self.cache._read()['entries'].values()))

    def test_failure_before_and_after_manifest_commit_reconciles_owned_payloads(self):
        atomic=disk_cache._atomic
        for committed in (False,True):
            with self.subTest(committed=committed):
                cache=ManagedCache(Path(self.temp.name)/str(committed),reserve=0);path=cache.path('tile','key','.json')
                def fail(target,data):
                    if target==cache.root/'index.json':
                        if committed:atomic(target,data)
                        raise OSError('Injected uncertain manifest commit')
                    return atomic(target,data)
                with patch.object(disk_cache,'_atomic',side_effect=fail):
                    with self.assertRaises(OSError):cache.write(path,'key','tile',b'payload')
                self.assertEqual(committed,path.exists());self.assertEqual(committed,bool(cache._read()['entries']))
                if committed:self.assertEqual(b'payload',cache.read(path,'key'))
                self.assertEqual([],list((cache.root/'leases').iterdir()));self.assertFalse((cache.root/'.write-lock').exists())

    def test_failed_publication_does_not_delete_replacement_with_identical_bytes(self):
        first=self.cache.path('tile','first','.json');second=self.cache.path('tile','second','.json');link=disk_cache.os.link
        identity=[]
        def fail(a,b):
            if Path(b)==second:
                replacement=first.with_name('external-copy');replacement.write_bytes(b'a')
                disk_cache.os.replace(replacement,first);identity.append(first.stat().st_ino)
                raise OSError('Injected second publication failure')
            return link(a,b)
        with patch.object(disk_cache.os,'link',side_effect=fail):
            with self.assertRaises(OSError):self.cache.write_many([(first,'first','tile',b'a'),(second,'second','tile',b'b')])
        self.assertEqual(b'a',first.read_bytes());self.assertEqual(identity[0],first.stat().st_ino)
        self.assertEqual({},self.cache._read()['entries'])

    def test_migration_skips_lease_arriving_after_manifest_enumeration(self):
        path=self.cache.path('tile','key','.json');self.cache.write(path,'key','tile',b'valid')
        target=ManagedCache(Path(self.temp.name)/'target',reserve=0);original=ManagedCache.verified_read;leases=[]
        @contextmanager
        def late_reader(source,*args,**kwargs):
            if source.root==self.cache.root and kwargs.get('skip_busy'):
                leases.append(self.cache.pin([path]))
            with original(source,*args,**kwargs) as value:yield value
        try:
            with patch.object(ManagedCache,'verified_read',late_reader):report=target.migrate_from(self.cache.root)
            self.assertEqual(1,report['protected']);self.assertEqual(0,report['copied'])
            self.assertEqual({},target._read()['entries'])
        finally:
            for token in leases:self.cache.unpin(token)

    def test_migration_rejects_changed_snapshot_even_when_new_manifest_is_valid(self):
        path=self.cache.path('tile','key','.json');self.cache.write(path,'key','tile',b'old')
        target=ManagedCache(Path(self.temp.name)/'target',reserve=0);original=ManagedCache.verified_read
        @contextmanager
        def change(source,*args,**kwargs):
            if source.root==self.cache.root and kwargs.get('skip_busy'):
                path.write_bytes(b'changed');self.cache.record(path,'key','tile')
            with original(source,*args,**kwargs) as value:yield value
        with patch.object(ManagedCache,'verified_read',change):report=target.migrate_from(self.cache.root)
        self.assertEqual(1,report['changed_or_missing']);self.assertEqual(0,report['copied'])
        self.assertEqual(b'changed',path.read_bytes())

    def test_usage_timestamp_change_does_not_invalidate_snapshot(self):
        path=self.cache.path('tile','key','.json');self.cache.write(path,'key','tile',b'valid')
        expected=self.cache._read()['entries'][path.relative_to(self.cache.root).as_posix()]
        self.cache.read(path,'key')
        with self.cache.verified_read(path,'key',expected=expected,skip_busy=True) as (data,busy):
            self.assertEqual(b'valid',data);self.assertFalse(busy)


if __name__=='__main__':unittest.main()
