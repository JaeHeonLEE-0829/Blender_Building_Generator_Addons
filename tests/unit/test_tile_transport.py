import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
from building_creator.application.services import tile_transport as wire,disk_cache
from building_creator.application.services.cache import ComponentCache
from building_creator.core.contracts.generation import PlannedComponent,PlanDiffService
from building_creator.core.values import canonical_json,digest
from building_creator.generators.environment import EnvironmentGenerator,hillside


class TileTransportTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.store=disk_cache.ManagedCache(self.temp.name,quota=100*1024**2,reserve=0)
        self.env=hillside(size=32);self.before=self.env.dumps()
        self.expected=EnvironmentGenerator().generate(self.env)

    def cache(self,store=None,namespace='source',max_bytes=64*1024**2):
        cache=ComponentCache(max_bytes);cache.configure_disk(store or self.store,namespace);return cache

    def generate(self,cache):
        generator=EnvironmentGenerator(cache);plan=generator.generate(self.env)
        self.assertEqual(self.expected.hash,plan.hash);self.assertEqual(self.before,self.env.dumps())
        self.assertEqual(PlanDiffService().diff(None,self.expected),PlanDiffService().diff(None,plan))
        self.assertEqual((),PlanDiffService().diff(self.expected,plan).changes)
        self.assertEqual({},cache._pack_data);self.assertEqual(0,cache._pack_bytes)
        self.assertEqual([],list((cache.disk_store.root/'leases').iterdir()))
        return generator

    def test_deterministic_bundle_and_complete_directory_validation(self):
        key,data=wire.pack([('b',b'BBB'),('a',b'AA')])
        self.assertEqual((key,data),wire.pack([('a',b'AA'),('b',b'BBB')]))
        self.assertEqual({'a':b'AA','b':b'BBB'},{k:bytes(v) for k,v in wire.unpack(key,data).items()})
        for broken in (data[:-1],data+b'x',b'x'+data[1:],wire.MAGIC+struct.pack('>I',wire.MAX_HEADER+1)):
            with self.subTest(broken=broken[:20]),self.assertRaises(ValueError):wire.unpack(key,broken)
        for directory in ([['a',1,2],['b',3,3]],[['a',0,2],['b',1,3]],[['a',False,2],['b',2,3]],
                          [['a',0,2],['b',2,-1]],[['wrong',0,2],['b',2,3]]):
            header=canonical_json(directory).encode();broken=wire.MAGIC+struct.pack('>I',len(header))+header+b'AABBB'
            with self.subTest(directory=directory),self.assertRaises(ValueError):wire.unpack(key,broken)
        for items in ([],[('a',b'a'),('a',b'a')],[(str(i),b'') for i in range(257)]):
            with self.assertRaises(ValueError):wire.pack(items)

    def test_one_file_per_bounded_batch_then_disk_ram_and_namespace(self):
        first=self.cache();self.generate(first)
        entries=self.store._read()['entries'];self.assertEqual(1,len(entries))
        self.assertTrue(next(iter(entries)).endswith('.tilepack'))
        disk=self.cache();planner=self.generate(disk)
        self.assertEqual(0,planner.metrics['terrain_generated']);self.assertEqual(1,disk.metrics['pack_reads'])
        self.assertEqual(0,disk.metrics['legacy_reads']);self.assertGreater(disk.metrics['disk_hits'],1)
        reads=disk.metrics['bytes_read'];self.generate(disk);self.assertEqual(reads,disk.metrics['bytes_read'])
        other=self.cache(namespace='other-source');self.assertGreater(self.generate(other).metrics['terrain_generated'],0)

    def test_legacy_single_member_transport_still_reads(self):
        value=self.expected.components[0];cache=self.cache();cache.put('legacy',value)
        other=self.cache();result,mode=other.lookup('legacy')
        self.assertEqual('disk',mode);self.assertEqual(value,result);self.assertEqual(1,other.metrics['legacy_reads'])

    def test_changed_bundle_is_a_miss_and_is_never_repaired_or_evicted(self):
        self.generate(self.cache());relative=next(iter(self.store._read()['entries']));path=self.store.root/relative
        original=path.read_bytes();path.write_bytes(b'X'+original[1:])
        second=self.cache();self.assertGreater(self.generate(second).metrics['terrain_generated'],0)
        self.assertEqual(b'X'+original[1:],path.read_bytes());self.assertGreater(second.metrics['write_skipped'],0)
        self.store.quota=0;self.assertFalse(self.store.collect());self.assertTrue(path.exists())

    def test_bundle_bytes_are_reread_between_sessions(self):
        self.generate(self.cache());cache=self.cache(max_bytes=0);self.generate(cache)
        relative=next(iter(self.store._read()['entries']));path=self.store.root/relative
        path.write_bytes(b'changed after previous planning session')
        self.assertGreater(self.generate(cache).metrics['terrain_generated'],0)
        self.assertEqual(b'changed after previous planning session',path.read_bytes())

    def test_outer_valid_hash_cannot_hide_malformed_member_or_directory(self):
        for bad_directory in (False,True):
            store=disk_cache.ManagedCache(Path(self.temp.name)/str(bad_directory),reserve=0)
            token=digest(['environment-tile-v1','source','bad'])
            value=self.expected.components[0]
            raw=canonical_json({'version':1,'key':token,'component_id':'wrong',
                                'payload':value.canonical_payload,'hash':value.hash}).encode()
            key,data=wire.pack([(token,raw)])
            if bad_directory:data+=b'trailing'
            self.assertTrue(store.write(store.path('tile',key,'.tilepack'),key,'tile',data))
            self.assertEqual((None,'miss'),self.cache(store).lookup('bad'))

    def test_live_bundle_lease_protects_every_member_from_collection(self):
        self.generate(self.cache());cache=self.cache()
        with cache.read_session():
            self.store.quota=0;self.assertFalse(self.store.collect())
            # Both tile categories still come from one verified live bundle.
            for relative,entry in self.store._read()['entries'].items():self.assertTrue((self.store.root/relative).exists())
        self.assertTrue(self.store.collect());self.assertEqual({},self.store._read()['entries'])

    def test_publication_failure_keeps_identical_ram_and_no_partial_ids(self):
        cache=self.cache()
        with patch.object(disk_cache.os,'link',side_effect=OSError('Injected disk-full publication failure')):
            self.generate(cache)
        self.assertGreater(cache.metrics['write_skipped'],0);self.assertEqual({},self.store._read()['entries'])
        self.assertEqual([],list((self.store.root/'tile').iterdir()));self.generate(cache)
        self.assertGreater(cache.metrics['memory_hits'],0)

    def test_pack_migration_full_target_cancel_and_changed_source_combinations(self):
        self.generate(self.cache());relative=next(iter(self.store._read()['entries']));source=self.store.root/relative
        original=source.read_bytes();original_hash=hashlib.sha256(original).hexdigest()
        for quota in (0,100*1024**2):
            target=disk_cache.ManagedCache(Path(self.temp.name)/('target'+str(quota)),quota=quota,reserve=0)
            report=target.migrate_from(self.store.root)
            self.assertEqual(int(quota>0),report['copied']);self.generate(self.cache(target))
            self.assertEqual(original_hash,hashlib.sha256(source.read_bytes()).hexdigest())
        target=disk_cache.ManagedCache(Path(self.temp.name)/'cancelled',reserve=0)
        self.assertTrue(target.migrate_from(self.store.root,cancelled=lambda:True)['cancelled'])
        source.write_bytes(b'user change');report=target.migrate_from(self.store.root)
        self.assertEqual(1,report['changed_or_missing']);self.assertEqual({},target._read()['entries'])
        self.assertEqual(b'user change',source.read_bytes())

    def test_unregistered_bundle_is_preserved_and_never_adopted(self):
        self.generate(self.cache());relative=next(iter(self.store._read()['entries']));source=self.store.root/relative
        marker=self.store.root/'index.json';marker.write_text(json.dumps({'version':1,'entries':{}}))
        source.write_bytes(b'original user file at derived address')
        self.generate(self.cache());self.assertEqual(b'original user file at derived address',source.read_bytes())
        self.assertEqual({},self.store._read()['entries'])

    def test_read_transport_lru_and_one_oversized_bundle_are_bounded(self):
        raw={key:(key.encode()*(size//len(key))) for key,size in [('large',9*1024**2),('first',5*1024**2),('second',5*1024**2)]}
        for token,data in raw.items():
            key,payload=wire.pack([(token,data)])
            self.assertTrue(self.store.write(self.store.path('tile',key,'.tilepack'),key,'tile',payload))
        cache=self.cache(max_bytes=0)
        with cache.read_session():
            for token in ('large','first','second','first'):
                self.assertEqual(raw[token],cache._disk_read(token))
                self.assertTrue(cache._pack_bytes<=8*1024**2 or len(cache._pack_data)==1)
            self.assertEqual(4,cache.metrics['pack_reads'],'Evicted bytes must be reread/reverified')
        self.assertEqual(0,cache._pack_bytes);self.assertFalse(cache.planning)

    def test_planning_observation_remains_active_for_nested_and_failed_sessions(self):
        cache=self.cache();self.assertFalse(cache.planning)
        with self.assertRaisesRegex(RuntimeError,'stop'):
            with cache.read_session():
                self.assertTrue(cache.planning)
                with cache.read_session():self.assertTrue(cache.planning)
                self.assertTrue(cache.planning);raise RuntimeError('stop')
        self.assertFalse(cache.planning)


if __name__=='__main__':unittest.main()
