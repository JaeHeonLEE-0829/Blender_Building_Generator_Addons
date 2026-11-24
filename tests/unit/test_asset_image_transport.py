"""Immutable Asset input and explicit independent image copies."""
from copy import deepcopy
from pathlib import Path
import unittest,zipfile
from test_assets_sdk import asset_document
from building_creator.application.commands import village_assets,village_textures as textures
from building_creator.application.commands.designs import capture_preset,validate_preset
from building_creator.application.services.building import BuildingService
from building_creator.profiles.authoring import create_blueprint


def fixture(bp=None,path='C:/user/source.png'):
    bp=bp or create_blueprint('HOUSE',parameters={'vegetation.count':0})
    cid=next(k for k,v in bp.to_dict()['components'].items() if 'WINDOW' in v['semantic'])
    asset=asset_document('image-material');asset['semantic']=bp.component(cid)['semantic'];asset['source']={'kind':'MATERIAL','locator':'user material'}
    appearance={'material.style':'PBR','material.surface_version':2,'material.wall_texture':'IMAGE','material.texture_color_image':path}
    geometry={'kind':'MATERIAL','appearance':appearance,'vendor':{'opaque':path}}
    record=village_assets.record(asset,geometry)
    binding={'asset_id':asset['asset_id'],'asset_version':asset['version'],'content_hash':asset['content_hash'],'binding_mode':'EXACT'}
    bp=bp.edited(lambda d:d['asset_bindings'].update({cid:binding}))
    return village_assets.attach(bp,[record],{cid:binding}),cid,record


class AssetImageTransport(unittest.TestCase):
    def test_copy_keeps_immutable_asset_bytes_and_resolves_only_explicit_alias(self):
        bp,cid,record=fixture();raw=bp.dumps();item=textures.image(b'\x89PNG\r\n\x1a\nexample','.png')
        preset=capture_preset(bp,'Image asset',images={'C:/user/source.png':item})
        self.assertEqual(raw,bp.dumps());self.assertEqual('1.2.0',preset['version'])
        portable=validate_preset(preset);d=portable.to_dict()
        self.assertEqual(record,d['extensions'][village_assets.KEY]['records'][0]);self.assertEqual(5,d['generator']['generator_api_version'])
        self.assertEqual(textures.PREFIX+item['name'],d['extensions'][textures.ASSET_IMAGE_KEY]['paths']['C:/user/source.png'])
        resolved=textures.resolve({bp.building_id:portable},preset['texture_resources'],Path('owned-copy'))[bp.building_id]
        self.assertEqual(record,resolved.to_dict()['extensions'][village_assets.KEY]['records'][0])
        _,plan,_=BuildingService(None,None).prepare(resolved)
        self.assertEqual(str(Path('owned-copy')/item['name']),plan.by_id[cid].geometry_value('appearance')['material.texture_color_image'])
        self.assertEqual('C:/user/source.png',record['realization']['vendor']['opaque'])
        with zipfile.ZipFile(Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.126.zip') as z:source=z.read('building_creator/core/blueprint/model.py')
        scope={'__name__':'actual_126_blueprint'};exec(compile(source,'actual_126_blueprint.py','exec'),scope)
        old=scope['BuildingBlueprint'](d);self.assertTrue(old.read_only);self.assertEqual(d,old.to_dict())

    def test_missing_tampered_or_unknown_aliases_are_never_guessed(self):
        bp,cid,record=fixture();item=textures.image(b'\x89PNG\r\n\x1a\nexample','.png')
        with self.assertRaisesRegex(ValueError,'명시적'):capture_preset(bp,'missing',images={})
        preset=capture_preset(bp,'ok',images={'C:/user/source.png':item})
        bad=deepcopy(preset);bad['texture_resources']['images'][0]['sha256']='0'*64
        with self.assertRaises(ValueError):validate_preset(bad)
        doc=deepcopy(preset['blueprint']);doc['extensions'][textures.ASSET_IMAGE_KEY]['version']='2.0.0'
        from building_creator.core.blueprint.model import BuildingBlueprint
        self.assertTrue(BuildingBlueprint(doc).read_only)

    def test_explicit_new_asset_assignment_retains_copied_alias_and_originals(self):
        bp,cid,record=fixture();item=textures.image(b'\x89PNG\r\n\x1a\nexample','.png')
        preset=capture_preset(bp,'image',images={'C:/user/source.png':item});portable=validate_preset(preset)
        resolved=textures.resolve({bp.building_id:portable},preset['texture_resources'],Path('owned'))[bp.building_id]
        old=resolved.dumps();asset=deepcopy(record['asset']);asset['version']='1.0.1';geometry=deepcopy(record['realization']);geometry['appearance']['material.texture_color_image']='C:/user/other.png'
        changed=village_assets.assignment(resolved,cid,asset,geometry);d=changed.to_dict()
        self.assertEqual(old,resolved.dumps());self.assertEqual(5,d['generator']['generator_api_version'])
        self.assertEqual(str(Path('owned')/item['name']),d['extensions'][textures.ASSET_IMAGE_KEY]['paths']['C:/user/source.png'])
        self.assertEqual('C:/user/other.png',d['extensions'][textures.ASSET_IMAGE_KEY]['paths']['C:/user/other.png'])
        self.assertFalse(changed.read_only);BuildingService(None,None).prepare(changed)

    def test_village_copy_rebases_building_identity_not_immutable_asset(self):
        import test_village
        from building_creator.application.commands.village import capture,merge
        from building_creator.core.environment import EnvironmentDocument
        from building_creator.core.city import CityDocument
        case=test_village.VillageTests();case.setUp();e,c,owner=case.group();bp,cid,record=fixture(case.bp)
        original=e.dumps();raw=bp.dumps();item=textures.image(b'\x89PNG\r\n\x1a\nexample','.png')
        bundle=textures.export(capture(e,c,owner,{bp.building_id:bp}),{'C:/user/source.png':item})
        self.assertEqual('1.6.0',bundle['version']);self.assertEqual(original,e.dumps());self.assertEqual(raw,bp.dumps())
        _,_,designs,_=merge(EnvironmentDocument(),CityDocument(),bundle,[150,0,0]);self.assertEqual(1,len(designs))
        design=next(iter(designs.values()));self.assertNotEqual(bp.building_id,design.building_id)
        self.assertEqual(record,design.to_dict()['extensions'][village_assets.KEY]['records'][0])
        resolved=textures.resolve(designs,bundle['payload']['texture_resources'],Path('village-copy'))
        _,plan,_=BuildingService(None,None).prepare(next(iter(resolved.values())))
        self.assertTrue(any(p.geometry_value('appearance').get('material.texture_color_image')==str(Path('village-copy')/item['name']) for p in plan.components))
        self.assertNotIn('C:/user/source.png',textures.references(next(iter(resolved.values())).to_dict()))


if __name__=='__main__':unittest.main()
