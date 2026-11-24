from copy import deepcopy
from pathlib import Path
import unittest,zipfile
from building_creator.application.commands import village_textures as t
from building_creator.application.commands.village import capture,merge
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.city import CityDocument
from building_creator.core.blueprint.model import BuildingBlueprint
import test_village

def fixture():
    case=test_village.VillageTests();case.setUp();e,c,owner=case.group();bp=case.bp.edited(lambda d:d['parameters'].update({'material.surface_version':2,'material.wall_texture':'IMAGE','material.texture_color_image':'C:/original/wall.png','material.texture_roughness_image':'C:/original/wall.png'}));return e,c,owner,bp

class VillageTextures(unittest.TestCase):
    def test_unknown_blueprint_with_packaged_images_is_preserved_and_guarded(self):
        from building_creator.application.commands.village import remove
        from building_creator.application.commands.village_exact_recovery import prepare
        from building_creator.core.values import digest
        e,c,owner,bp=fixture();item=t.image(b'\x89PNG\r\n\x1a\nbytes','.png');bundle=t.export(capture(e,c,owner,{bp.building_id:bp}),{'C:/original/wall.png':item})
        extra=t.image(b'\x89PNG\r\n\x1a\nextra opaque image','.png');bundle['payload']['texture_resources']['images'].append(extra)
        bundle['payload']['blueprints']['opaque_vendor']={'possible_image':t.PREFIX+extra['name'],'opaque':[owner,3]};bundle['sha256']=digest(bundle['payload'])
        empty,town,_=remove(e,c,owner,True);before=(empty.dumps(),town.dumps(),deepcopy(bundle));q=prepare(empty,town,bundle)
        local=t.resolve(q['blueprints'],q['texture_resources'],Path('explicit-copy'),allow_unused=True);path=str(Path('explicit-copy')/item['name'])
        draft=capture(q['environment'],q['city'],owner,local);saved=t.export(draft,{path:item},include_retained=True)
        self.assertEqual(bundle['payload']['blueprints']['opaque_vendor'],saved['payload']['blueprints']['opaque_vendor']);self.assertEqual(bundle['payload']['texture_resources'],saved['payload']['texture_resources']);self.assertEqual(before,(empty.dumps(),town.dumps(),bundle))
        changed=t.image(b'\x89PNG\r\n\x1a\nchanged','.png')
        with self.assertRaisesRegex(ValueError,'이미지'):t.export(draft,{path:changed},include_retained=True)
        with self.assertRaisesRegex(ValueError,'명시적'):t.export(draft,{})
        imported,city,designs,vid=merge(EnvironmentDocument(),CityDocument(),bundle,[150,0,0]);local=t.resolve(designs,bundle['payload']['texture_resources'],Path('new-copy'),allow_unused=True);path2=str(Path('new-copy')/item['name'])
        self.assertEqual(bundle['payload']['blueprints']['opaque_vendor'],t.export(capture(imported,city,vid,local),{path2:item},include_retained=True)['payload']['blueprints']['opaque_vendor'])

    def test_unknown_blueprint_and_image_package_requires_explicit_mapping(self):
        e,c,owner,bp=fixture();item=t.image(b'\x89PNG\r\n\x1a\nbytes','.png');preset=capture(e,c,owner,{bp.building_id:bp});preset['payload']['blueprints']['opaque_vendor']=['unknown']
        with self.assertRaisesRegex(ValueError,'미지 설계'):t.export(preset,{'C:/original/wall.png':item})

    def test_exact_recovery_keeps_ids_and_validates_packaged_images(self):
        from building_creator.application.commands.village import remove
        from building_creator.application.commands.village_exact_recovery import prepare
        e,c,owner,bp=fixture();item=t.image(b'\x89PNG\r\n\x1a\nbytes','.png')
        preset=t.export(capture(e,c,owner,{bp.building_id:bp}),{'C:/original/wall.png':item})
        empty,town,_=remove(e,c,owner,remove_terrain=True);before=(empty.dumps(),town.dumps())
        q=prepare(empty,town,preset);self.assertEqual(before,(empty.dumps(),town.dumps()))
        self.assertEqual(owner,q['village_id']);self.assertEqual(preset['payload']['texture_resources'],q['texture_resources'])
        self.assertTrue(q['blueprints'][bp.building_id].parameters['material.texture_color_image'].startswith(t.PREFIX))
        bad=deepcopy(preset);bad['payload']['texture_resources']['images'][0]['sha256']='0'*64
        from building_creator.core.values import digest
        bad['sha256']=digest(bad['payload'])
        with self.assertRaises(ValueError):prepare(empty,town,bad)
    def test_export_copies_typed_fields_once_and_keeps_original_unknowns_and_seed(self):
        e,c,owner,bp=fixture();bp=bp.edited(lambda d:d['extensions'].update({'vendor':{'path-looking':'C:/original/wall.png','id':bp.building_id}}));p=capture(e,c,owner,{bp.building_id:bp});old=deepcopy(p);item=t.image(b'\x89PNG\r\n\x1a\nactual decoding is a native boundary test','.png');r=t.export(p,{'C:/original/wall.png':item});self.assertEqual(old,p);self.assertEqual('1.4.0',r['version']);self.assertEqual(1,len(r['payload']['texture_resources']['images']));d=r['payload']['blueprints'][bp.building_id];self.assertEqual(bp.to_dict()['extensions']['vendor'],d['extensions']['vendor']);self.assertEqual(bp.to_dict()['parameters']['building.seed'],d['parameters']['building.seed']);t.validate(r['payload']['texture_resources'],r['payload']['blueprints'])
    def test_hash_size_header_path_duplicate_future_and_unused_are_blocked(self):
        e,c,owner,bp=fixture();item=t.image(b'\x89PNG\r\n\x1a\nbytes','.png');p=t.export(capture(e,c,owner,{bp.building_id:bp}),{'C:/original/wall.png':item});resource=p['payload']['texture_resources']
        for mutate in (lambda r:r.update(version='2.0.0'),lambda r:r.update(extra={}),lambda r:r['images'][0].update(size=1),lambda r:r['images'][0].update(base64='!'),lambda r:r['images'][0].update(name='../escape.png'),lambda r:r['images'].append(deepcopy(r['images'][0]))):
            v=deepcopy(resource);mutate(v)
            with self.subTest(mutate=mutate),self.assertRaises(ValueError):t.validate(v,p['payload']['blueprints'])
        with self.assertRaises(ValueError):t.image(b'not PNG','.png')
        with self.assertRaises(ValueError):t.validate(resource,{})
    def test_missing_explicit_copy_and_local_path_in_transport_are_blocked(self):
        e,c,owner,bp=fixture();p=capture(e,c,owner,{bp.building_id:bp})
        with self.assertRaisesRegex(ValueError,'명시적'):t.export(p,{})
        item=t.image(b'\x89PNG\r\n\x1a\nbytes','.png')
        with self.assertRaisesRegex(ValueError,'독립'):t.validate({'version':'1.0.0','images':[item]},p['payload']['blueprints'])
    def test_import_resolves_only_typed_paths_preserves_owner_and_old_reader_rejects_new_bundle(self):
        e,c,owner,bp=fixture();item=t.image(b'\x89PNG\r\n\x1a\nbytes','.png');p=t.export(capture(e,c,owner,{bp.building_id:bp}),{'C:/original/wall.png':item});d,town,designs,vid=merge(EnvironmentDocument(),CityDocument(),p,[150,0,0]);old={k:v.dumps() for k,v in designs.items()};resolved=t.resolve(designs,p['payload']['texture_resources'],Path('explicit-copy'));self.assertEqual(old,{k:v.dumps() for k,v in designs.items()});self.assertEqual(set(designs),set(resolved));self.assertNotIn('texture_resources',d.data['villages'][vid]['extensions']['org.buildingcreator.village.source_documents']['payload_extras']);self.assertTrue(all(str(Path('explicit-copy')/item['name'])==v.parameters['material.texture_color_image'] for v in resolved.values()))
        with zipfile.ZipFile(Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.41.zip') as z:source=z.read('building_creator/application/commands/village.py')
        scope={'__name__':'actual_041_village'};exec(compile(source,'actual_041_village.py','exec'),scope)
        with self.assertRaisesRegex(ValueError,'Unsupported'):scope['merge'](EnvironmentDocument(),CityDocument(),p,[150,0,0])
    def test_active_and_saved_override_surface_fields_are_mapped_without_opaque_rewrite(self):
        e,c,owner,bp=fixture();d=bp.to_dict();cid=next(iter(d['components']));d['components'][cid]['extensions']['org.buildingcreator.override']={'geometry':{'appearance':{'material.texture_height_image':'C:/original/wall.png'},'opaque':'C:/original/wall.png'}};bp=BuildingBlueprint(d);p=capture(e,c,owner,{bp.building_id:bp});item=t.image(b'\x89PNG\r\n\x1a\nbytes','.png');r=t.export(p,{'C:/original/wall.png':item});g=r['payload']['blueprints'][bp.building_id]['components'][cid]['extensions']['org.buildingcreator.override']['geometry'];self.assertEqual('C:/original/wall.png',g['opaque']);self.assertTrue(g['appearance']['material.texture_height_image'].startswith(t.PREFIX))
