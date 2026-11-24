from copy import deepcopy
import base64,hashlib,unittest
from building_creator.application.commands import village_resources as v
from building_creator.core.scene_look import SceneLookDocument
from building_creator.core.lighting_presets import LightingPreset

def fixture(raw=b'v/1\x01synthetic EXR transport bytes; decoder tested at Blender boundary'):
    doc=SceneLookDocument().controls({'preset':'HDRI','hdri':'environment.exr','hdri_source':{'size':len(raw),'sha256':hashlib.sha256(raw).hexdigest()},'strength':.6})
    doc.data['extensions']['vendor']={'opaque':['keep',{'id':'not-rebased'}]}
    return {'version':'1.0.0','preset':LightingPreset.capture(doc,'Portable lighting').data,'hdri':{'name':'environment.exr','size':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'base64':base64.b64encode(raw).decode('ascii')}}

class VillageLightingResources(unittest.TestCase):
    def test_exact_recovery_preserves_lighting_resource_without_applying_it(self):
        from test_village import VillageTests
        from building_creator.application.commands.village import capture,remove
        from building_creator.application.commands.village_exact_recovery import prepare
        case=VillageTests();case.setUp();e,c,owner=case.group()
        bundle=v.export(capture(e,c,owner,{case.bp.building_id:case.bp}),fixture())
        empty,town,_=remove(e,c,owner,remove_terrain=True);before=(empty.dumps(),town.dumps())
        q=prepare(empty,town,bundle);self.assertEqual(before,(empty.dumps(),town.dumps()))
        self.assertEqual(owner,q['village_id']);self.assertEqual(bundle['payload']['resources'],q['resources'])
        self.assertNotIn(v.KEY,q['environment'].data['villages'][owner].get('extensions',{}))
        bad=deepcopy(bundle);bad['payload']['resources']['lighting']['hdri']['sha256']='0'*64
        from building_creator.core.values import digest
        bad['sha256']=digest(bad['payload'])
        with self.assertRaises(ValueError):prepare(empty,town,bad)
    def test_transport_and_existing_preset_authority_keep_opaque_and_identity_independent(self):
        source=fixture();preset,raw=v.lighting(source);self.assertTrue(raw.startswith(b'v/1\x01'));base=SceneLookDocument();applied=preset.apply(base,resolved_hdri='explicit-copy.exr');self.assertEqual(base.building_id,applied.building_id);self.assertEqual(source['preset']['look']['extensions']['vendor'],applied.data['extensions']['vendor']);self.assertEqual(source,fixture_with_id(source))
    def test_wrong_payload_hash_length_path_future_and_unknown_resources_block(self):
        source=fixture()
        for mutate in (lambda r:r['hdri'].update(size=1),lambda r:r['hdri'].update(sha256='0'*64),lambda r:r['hdri'].update(base64='!'),lambda r:r['hdri'].update(name='../environment.exr'),lambda r:r.update(version='2.0.0'),lambda r:r.update(unknown={'must':'not disappear'}),lambda r:r['preset']['look'].update(version='99.0.0')):
            row=deepcopy(source);mutate(row)
            with self.subTest(row=row.get('version')),self.assertRaises(ValueError):v.lighting(row)
    def test_export_merge_legacy_reader_and_no_world_side_effect(self):
        from test_shared_fences import fixture as parcels,create
        from building_creator.application.commands.village import capture,merge
        from building_creator.core.environment import EnvironmentDocument
        from building_creator.core.city import CityDocument
        e,c,ids=parcels();e=create(e,c,ids)['environment'];owner=e.data['parcels'][ids[0]]['owner_id'];p=capture(e,c,owner,{});old=deepcopy(p);bundled=v.export(p,fixture());self.assertEqual(p,old);self.assertEqual('1.2.0',bundled['version']);d,t,_,vid=merge(EnvironmentDocument(),CityDocument(),bundled,[150,0,0]);self.assertEqual(1,len(d.data['fences']));self.assertNotIn('resources',d.data['villages'][vid]['extensions']['org.buildingcreator.village.source_documents']['payload_extras']);self.assertNotIn(v.KEY,d.data['villages'][vid]['extensions'])
        from pathlib import Path
        import zipfile
        archive=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.39.zip'
        with zipfile.ZipFile(archive) as z:legacy=z.read('building_creator/application/commands/village.py')
        scope={'__name__':'actual_039_village'};exec(compile(legacy,'actual_039_village.py','exec'),scope)
        with self.assertRaisesRegex(ValueError,'Unsupported'):scope['merge'](EnvironmentDocument(),CityDocument(),bundled,[150,0,0])
        self.assertEqual(old['sha256'],v.export(old)['sha256'])

def fixture_with_id(source):
    # A second validated object never mutates the original transport dictionary.
    v.lighting(source);return deepcopy(source)
