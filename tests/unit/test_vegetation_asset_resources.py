from copy import deepcopy
import unittest
from test_assets_sdk import asset_document
from building_creator.application.commands import vegetation_resources as data,village_assets
from building_creator.core.values import digest,stable_id
from building_creator.application.commands import material_resources
from test_material_resources import graph


def fixture(version=1):
    bindings={};records=[]
    geometry={'kind':'MESH','vertices':[[0,0,0],[1,0,0],[0,1,1]],'faces':[[0,1,2]],'materials':['copied'],'face_materials':[0],'material_resources':{'copied':material_resources.record(graph())}}
    for kind,index in data.slots(version):
        asset=asset_document(kind+str(index));asset['semantic']='ENVIRONMENT.VEGETATION.'+kind;asset['compatibility']['required_capabilities']=[data.CAPABILITY,material_resources.CAPABILITY];asset['extensions'][data.PROTOTYPE]={'version':'1.0.0','matrix':[[1,0,0,.125],[0,1,0,0],[0,0,1,0],[0,0,0,1]],'object_custom':{'future_field':[1,3]},'mesh_custom':{},'object_properties':{},'vendor':{'id_like':'gnd_opaque_original'}}
        record=village_assets.record(asset,geometry);records.append(record);bindings[data.token(kind,index)]={'asset_id':asset['asset_id'],'asset_version':asset['version'],'content_hash':asset['content_hash'],'binding_mode':'EXACT'}
    return data.make(version,4,'ANIME',bindings,records)


class VegetationAssetResources(unittest.TestCase):
    def test_native_normal_bytes_are_exact_bounded_and_corruption_is_blocked(self):
        from array import array
        raw=array('h',[-32768,32767,-1,0]).tobytes();value=data.normal_encoding(raw,2);self.assertEqual(raw,data.normal_bytes(value,2))
        changed=deepcopy(value);changed['sha256']='0'*64
        with self.assertRaises(ValueError):data.normal_bytes(changed,2)
        with self.assertRaises(ValueError):data.normal_bytes(value,3)
        changed=deepcopy(value);changed['payload']+='AAAA'
        with self.assertRaises(ValueError):data.normal_bytes(changed,2)

    def test_existing_asset_transport_and_unknown_metadata_are_independent(self):
        value=fixture();original=deepcopy(value);copy=data.inputs(value);copy['TREE:0']['asset']['extensions'][data.PROTOTYPE]['object_custom']['future_field'].append(5);self.assertEqual(original,value);self.assertEqual('gnd_opaque_original',value['records'][2]['asset']['extensions'][data.PROTOTYPE]['vendor']['id_like'])

    def test_missing_duplicate_modified_assets_and_matrix_are_blocked(self):
        for change in (lambda v:v['bindings'].pop('TREE:0'),lambda v:v['records'].append(deepcopy(v['records'][0])),lambda v:v['records'][0]['realization']['vertices'][0].__setitem__(0,.1),lambda v:v['records'][0]['asset']['extensions'][data.PROTOTYPE]['matrix'][3].__setitem__(0,.1)):
            value=fixture();change(value);value['sha256']=digest({k:v for k,v in value.items() if k!='sha256'})
            with self.subTest(change=change),self.assertRaises(ValueError):data.validate(value)

    def test_explicit_ground_scope_is_independent_without_changing_asset_bytes(self):
        value=fixture();cfg={'resource_version':1,'extensions':{data.KEY:value}};a=data.reference(cfg,'gnd_a','ANIME');b=data.reference(cfg,'gnd_b','ANIME');self.assertNotEqual(data.scoped_key('ANIME',1,4,a['vegetation_resources']),data.scoped_key('ANIME',1,4,b['vegetation_resources']));self.assertEqual(a['vegetation_resources']['sha256'],b['vegetation_resources']['sha256'])
        with self.assertRaisesRegex(ValueError,'표현'):data.reference(cfg,'gnd_a','REALISTIC')

    def test_forward_fields_are_preserved_by_explicit_refresh(self):
        value=fixture();value['vendor_future']={'keep':['opaque',3]};value['sha256']=digest({k:v for k,v in value.items() if k!='sha256'});copy=data.make(1,4,'ANIME',value['bindings'],value['records'],value);self.assertEqual(value,copy)

    def test_reference_does_not_put_asset_payloads_in_each_scatter_tile(self):
        value=fixture();ref=data.reference({'resource_version':1,'extensions':{data.KEY:value}},'gnd_a','ANIME');self.assertEqual({'ground_id','sha256'},set(ref['vegetation_resources']));self.assertNotIn('records',str(ref));self.assertEqual({},data.reference({'resource_version':4},'gnd_a','ANIME'))

    def test_validation_receipt_requires_exact_types_and_returns_independent_inputs(self):
        value=fixture();data.validate(value);first=data.inputs(value);first['TREE:0']['geometry']['vertices'][0][0]=42;self.assertEqual(0,data.inputs(value)['TREE:0']['geometry']['vertices'][0][0]);changed=deepcopy(value);changed['records'][0]['realization']['faces'][0][0]=0.0
        self.assertEqual(digest(value),digest(changed))
        with self.assertRaises(ValueError):data.validate(changed)
        changed=deepcopy(value);changed['source_version']=1.0
        with self.assertRaises(ValueError):data.validate(changed)

    def test_resource_and_environment_canonical_transport_remain_byte_exact(self):
        from building_creator.core.values import canonical_json
        from test_village_vegetation_resources import fixture as environment_fixture
        from building_creator.application.commands.village import group_existing
        value=fixture(6);value['future_numbers']=[-0.0,1.0,1.25,1e-30,9007199254740992.0];value['sha256']=digest({k:v for k,v in value.items() if k!='sha256'});self.assertEqual(canonical_json(value),data.canonical(value))
        env,city,gid=environment_fixture();env,_,_=group_existing(env,city,'Canonical copied resource',pivot=[0,0,0]);copied=data.attach(env,{gid:value});self.assertEqual(canonical_json(copied.data),copied.dumps());self.assertEqual(digest(copied.data),copied.hash)

    def test_document_plan_and_two_imports_preserve_points_assets_and_scope(self):
        from test_village_vegetation_resources import fixture as environment_fixture
        from building_creator.application.commands.village import group_existing,capture,merge
        from building_creator.core.city import CityDocument
        from building_creator.core.environment import EnvironmentDocument
        from building_creator.generators.environment import EnvironmentGenerator
        env,city,gid=environment_fixture();env,city,vid=group_existing(env,city,'Copied vegetation',pivot=[0,0,0]);original=env.dumps();bundle=fixture(6);copied=data.attach(env,{gid:bundle});self.assertEqual(original,env.dumps());self.assertFalse(copied.read_only);self.assertEqual('1.30.0',copied.data['version']);self.assertEqual(env.data['vegetation'][gid]['frozen_points'],copied.data['vegetation'][gid]['frozen_points'])
        plan=EnvironmentGenerator().generate(copied);scatter=[e for e in plan.components if e.geometry_value('kind')=='ENV_SCATTER'];self.assertTrue(scatter);self.assertTrue(all(e.geometry_value('vegetation_resources')=={'ground_id':gid,'sha256':bundle['sha256']} for e in scatter));self.assertTrue(all('records' not in e.geometry_value('vegetation_resources') for e in scatter))
        preset=capture(copied,city,vid,{});a,ac,_,av=merge(EnvironmentDocument(),CityDocument(),preset,[0,0,0]);b,bc,_,bv=merge(a,ac,preset,[100,0,0]);packages=[(g,s['extensions'][data.KEY]) for g,s in b.data['vegetation'].items()];self.assertEqual(2,len(packages));self.assertNotEqual(packages[0][0],packages[1][0]);self.assertTrue(all(v==bundle for _,v in packages));self.assertNotEqual(av,bv)

    def test_previous_environment_reader_preserves_new_copies_read_only(self):
        from pathlib import Path
        import zipfile
        from test_village_vegetation_resources import fixture as environment_fixture
        from building_creator.application.commands.village import group_existing
        env,city,gid=environment_fixture();env,_,_=group_existing(env,city,'Copied',pivot=[0,0,0]);copied=data.attach(env,{gid:fixture(6)});path=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.85.zip'
        if not path.exists():self.skipTest('Historical published reader ZIP unavailable')
        with zipfile.ZipFile(path) as z:source=z.read('building_creator/core/environment.py').decode('utf8')
        namespace={'__name__':'historical_085_environment'};exec(source,namespace);old=namespace['EnvironmentDocument'].loads(copied.dumps());self.assertTrue(old.read_only);self.assertEqual(copied.dumps(),old.dumps())
