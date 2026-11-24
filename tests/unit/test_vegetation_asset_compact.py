"""Lossless typed transport shrinks authority, retaining full Asset validation."""
from copy import deepcopy
import base64,hashlib,json,zlib,unittest,zipfile
from unittest.mock import patch
from pathlib import Path
from test_vegetation_asset_resources import fixture
from building_creator.application.commands import vegetation_resources as data
from building_creator.core.values import digest


def compact(value):
    return data.make(value['source_version'],value['source_base'],value['expression'],value['bindings'],value['records'],value,compact=True)


def rehash(value):
    value['sha256']=digest({k:v for k,v in value.items() if k!='sha256'})
    return value


class CompactVegetationAssets(unittest.TestCase):
    def test_typed_prototype_survives_asset_canonicalization_and_old_reader(self):
        from building_creator.core.environment import EnvironmentDocument
        from building_creator.application.commands.village import group_existing
        from test_village_vegetation_resources import fixture as environment_fixture
        old=fixture();records=[];bindings=deepcopy(old['bindings'])
        for record in old['records']:
            asset=deepcopy(record['asset']);native=asset['extensions'][data.PROTOTYPE]
            native.update(version='2.0.0',object_custom={'float':1.0,'integer':1,'nested':[-0.0,1.25]},mesh_custom={'float':2.0})
            native['custom_typed_json']=json.dumps({k:native[k] for k in ('object_custom','mesh_custom')},sort_keys=True,separators=(',',':'))
            asset['content_hash']=digest({k:v for k,v in asset.items() if k!='content_hash'})
            rebuilt=deepcopy(record);rebuilt['asset']=asset;rebuilt['document_sha256']=digest(asset);records.append(rebuilt)
            for binding in bindings.values():
                if binding['asset_id']==asset['asset_id']:binding['content_hash']=asset['content_hash']
        package=data.make(1,4,'ANIME',bindings,records,compact=True)
        self.assertEqual(data.TYPED_VERSION,package['version'])
        native=data.inputs(package)['TREE:0']['asset']['extensions'][data.PROTOTYPE]
        actual=data.native_custom(native)
        self.assertIs(type(actual['object_custom']['float']),float)
        self.assertIs(type(actual['object_custom']['integer']),int)
        self.assertIs(type(actual['mesh_custom']['float']),float)
        broken=deepcopy(native);broken['custom_typed_json']='{"object_custom":{"float":2},"mesh_custom":{}}'
        with self.assertRaises(ValueError):data.native_custom(broken)
        broken['custom_typed_json']='{"object_custom":{},"object_custom":{},"mesh_custom":{}}'
        with self.assertRaisesRegex(ValueError,'중복'):data.native_custom(broken)
        env,city,gid=environment_fixture();env,_,_=group_existing(env,city,'Typed prototype',pivot=[0,0,0]);document=data.attach(env,{gid:package})
        self.assertIs(type(data.native_custom(data.inputs(EnvironmentDocument.loads(document.dumps()).data['vegetation'][gid]['extensions'][data.KEY])['TREE:0']['asset']['extensions'][data.PROTOTYPE])['object_custom']['float']),float)
        path=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.87.zip'
        with zipfile.ZipFile(path) as archive:source=archive.read('building_creator/core/environment.py').decode()
        # The historical reader must also resolve its historical supported versions.
        with patch.object(data,'SUPPORTED',(data.VERSION,data.COMPACT_VERSION)):
            namespace={'__name__':'historical_087_environment'};exec(source,namespace);older=namespace['EnvironmentDocument'].loads(document.dumps())
        self.assertTrue(older.read_only);self.assertEqual(document.dumps(),older.dumps())

    def test_compressed_validation_witness_is_exact_and_not_hash_only(self):
        good=fixture();bad=deepcopy(good);bad['source_version']=1.0
        self.assertEqual(digest(good),digest(bad))
        with patch.object(data,'_receipt_key',return_value=b'deliberate-lookup-collision'):
            data.validate(good)
            with self.assertRaises(ValueError):data.validate(bad)
            self.assertEqual(data.inputs(good),data.inputs(fixture()))

    def test_large_legacy_inputs_coexist_within_existing_payload_budget(self):
        first=fixture();second=deepcopy(first);first['vendor_blob']='a'*(data._MAX_RECEIPT_BYTES//2+1024);second['vendor_blob']='b'*len(first['vendor_blob']);rehash(first);rehash(second)
        with patch.object(data,'_validate',wraps=data._validate) as validate:
            data.validate(first);data.validate(second);initial=validate.call_count
            data.validate(first);data.validate(second)
            self.assertEqual(initial,validate.call_count)
        self.assertLessEqual(data._receipt_bytes,data._MAX_RECEIPT_BYTES)
        self.assertEqual(first['vendor_blob'][0],'a');self.assertEqual(second['vendor_blob'][0],'b')

    def test_native_group_properties_retain_exact_types_through_environment_storage(self):
        from test_village_vegetation_resources import fixture as environment_fixture
        from building_creator.application.commands.village import group_existing
        from building_creator.core.environment import EnvironmentDocument
        old=fixture(6);metadata={'collection_custom':{'scale_hint':1.0},'graph_custom':{'not_bool':False,'float_value':1.0},'node_custom':[{'index_float':float(i)} for i in range(7)]}
        encoded=data.make(6,4,'ANIME',old['bindings'],old['records'],metadata=metadata,compact=True)
        env,city,gid=environment_fixture();env,_,_=group_existing(env,city,'Typed native properties',pivot=[0,0,0]);doc=data.attach(env,{gid:encoded});stored=EnvironmentDocument.loads(doc.dumps()).data['vegetation'][gid]['extensions'][data.KEY]
        actual=data.native_metadata(stored);self.assertEqual(json.dumps(metadata,sort_keys=True),json.dumps(actual,sort_keys=True));self.assertIs(type(actual['graph_custom']['float_value']),float)
        self.assertEqual(encoded,data.make(6,4,'ANIME',old['bindings'],old['records'],encoded))
        for nodes in ([{}]*6,[{}]*8,[None]*7):
            with self.subTest(nodes=nodes),self.assertRaises(ValueError):data.make(6,4,'ANIME',old['bindings'],old['records'],metadata={'node_custom':nodes},compact=True)

    def test_exact_records_unknown_metadata_and_native_inputs(self):
        old=fixture();old['vendor_future']={'keep':['opaque-id',-0.0,1.0,True]};rehash(old)
        encoded=compact(old);self.assertEqual('2.0.0',encoded['version']);self.assertNotIn('records',encoded)
        self.assertEqual(json.dumps(old['records'],sort_keys=True),json.dumps(data._decoded_records(encoded),sort_keys=True))
        self.assertEqual(old['vendor_future'],encoded['vendor_future']);self.assertEqual(data.inputs(old),data.inputs(encoded))
        self.assertLess(len(json.dumps(encoded)),len(json.dumps(old)))
        actual=data.inputs(encoded);actual['TREE:0']['asset']['extensions'][data.PROTOTYPE]['object_custom']['future_field'].append(9)
        self.assertEqual(data.inputs(old),data.inputs(encoded))

    def test_damage_mixed_fields_and_bounded_decode_are_rejected(self):
        encoded=compact(fixture())
        for change in (lambda v:v.update(records=[]),lambda v:v.update(records_size=v['records_size']+1),lambda v:v.update(records_size=data.MAX_RECORD_BYTES+1),lambda v:v.update(records_zlib=v['records_zlib']+'AAAA'),lambda v:v.update(records_sha256='0'*64)):
            value=deepcopy(encoded);change(value);rehash(value)
            with self.subTest(change=change),self.assertRaises(ValueError):data.validate(value)
        value=deepcopy(encoded);value.update(records_size=1,records_zlib=base64.b64encode(zlib.compress(b'x'*100000)).decode(),records_sha256=hashlib.sha256(b'x').hexdigest());rehash(value)
        with self.assertRaises(ValueError):data.validate(value)

    def test_decoded_records_still_receive_strict_asset_geometry_validation(self):
        encoded=compact(fixture());records=data._decoded_records(encoded);records[0]['realization']['faces'][0][0]=0.0
        raw=json.dumps(records,sort_keys=True,separators=(',',':')).encode();encoded.update(records_size=len(raw),records_sha256=hashlib.sha256(raw).hexdigest(),records_zlib=base64.b64encode(zlib.compress(raw)).decode());rehash(encoded)
        with self.assertRaises(ValueError):data.validate(encoded)
        encoded=compact(fixture());raw=b'[{"duplicate":0,"duplicate":1}]';encoded.update(records_size=len(raw),records_sha256=hashlib.sha256(raw).hexdigest(),records_zlib=base64.b64encode(zlib.compress(raw)).decode());rehash(encoded)
        with self.assertRaisesRegex(ValueError,'중복'):data.validate(encoded)

    def test_explicit_refresh_is_deterministic_and_preserves_legacy_unknowns(self):
        old=fixture();old['vendor_future']={'keep':[17,31]};rehash(old);encoded=compact(old)
        again=data.make(1,4,'ANIME',old['bindings'],old['records'],encoded)
        self.assertEqual(encoded,again)
        old['records_zlib']='opaque previous extension';rehash(old)
        self.assertEqual(old,data.make(1,4,'ANIME',old['bindings'],old['records'],old))
        with self.assertRaisesRegex(ValueError,'미지'):compact(old)

    def test_086_reader_preserves_new_packet_read_only_and_current_legacy_stays_writable(self):
        from test_village_vegetation_resources import fixture as environment_fixture
        from building_creator.application.commands.village import group_existing
        from building_creator.core.environment import EnvironmentDocument
        env,city,gid=environment_fixture();env,_,_=group_existing(env,city,'Compact compatibility',pivot=[0,0,0]);old=fixture(6);legacy=data.attach(env,{gid:old});new=data.attach(env,{gid:compact(old)})
        self.assertFalse(legacy.read_only);self.assertFalse(new.read_only);self.assertEqual(legacy.data['vegetation'][gid]['frozen_points'],new.data['vegetation'][gid]['frozen_points'])
        path=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.86.zip'
        with zipfile.ZipFile(path) as archive:source=archive.read('building_creator/core/environment.py').decode()
        namespace={'__name__':'historical_086_environment'};exec(source,namespace);older=namespace['EnvironmentDocument'].loads(new.dumps());self.assertTrue(older.read_only);self.assertEqual(new.dumps(),older.dumps())
        self.assertEqual(legacy.dumps(),EnvironmentDocument.loads(legacy.dumps()).dumps())
