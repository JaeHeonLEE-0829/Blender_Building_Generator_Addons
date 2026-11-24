import unittest
from copy import deepcopy
from test_fences import fixture,create
from test_fence_asset_candidates import fixture as asset_fixture
from building_creator.application.commands.fence_asset_replace import propose as replace
from building_creator.application.commands.fences import propose as fence
from building_creator.application.commands.village import capture
from building_creator.application.commands.village_backup_review import compare
from building_creator.core.values import digest

class VillageBackupReviewTests(unittest.TestCase):
    def test_internal_wires_and_explicit_lighting_are_compared_without_mutation(self):
        from test_utility_connections import fixture as utility_fixture
        from test_utility_document import document
        from test_village_lighting_resources import fixture as lighting_fixture
        from building_creator.core.utility_connections import create as wire
        from building_creator.application.commands.village_resources import export
        e,c,ids=utility_fixture();span=wire(e.data,*ids);e=document(e,[span]);owner=next(iter(e.data['villages']))
        lighting=lighting_fixture();bundle=export(capture(e,c,owner,{},include_connections=True),lighting);before=(e.dumps(),c.dumps(),deepcopy(bundle))
        result=compare(e,c,owner,{},bundle,lighting=lighting)
        self.assertTrue(result['documents_equal'],result);self.assertEqual(['resources.lighting'],result['tested_resources']);self.assertFalse(result['deletion_authorized']);self.assertEqual(before,(e.dumps(),c.dumps(),bundle))
        changed=deepcopy(lighting);changed['preset']['name']='Different lighting';result=compare(e,c,owner,{},bundle,lighting=changed)
        self.assertIn('resources.lighting',result['different_fields']);self.assertFalse(result['deletion_authorized'])

    def test_exact_and_stale_authority_never_authorize_delete(self):
        e,c,p,s=fixture();q=create(e,c,p,s);e=q['environment'];fid=q['report']['fence_id'];part=next(x for x in q['report']['parts'] if x['role']=='PANEL');asset,_=asset_fixture(part['length'])
        e=replace(e,c,fid,part['part_id'],asset)['environment'];e=fence(e,c,p,'REMOVE')['environment'];owner=e.data['parcels'][p]['owner_id'];before=e.dumps();bundle=capture(e,c,owner,{})
        result=compare(e,c,owner,{},bundle);self.assertTrue(result['documents_equal']);self.assertFalse(result['deletion_authorized']);self.assertEqual(before,e.dumps())
        changed=e.edited(lambda d:d['villages'][owner].update(name='changed'));review=compare(changed,c,owner,{},bundle);self.assertEqual(['environment'],review['different_fields']);self.assertFalse(review['deletion_authorized'])
        damaged=deepcopy(bundle);damaged['payload']['environment']['seed']+=1
        with self.assertRaisesRegex(ValueError,'해시'):compare(e,c,owner,{},damaged)
        package=deepcopy(bundle);package['payload']['future_resource']={'unknown':True};package['sha256']=digest(package['payload']);review=compare(e,c,owner,{},package);self.assertEqual(['future_resource'],review['resource_packages']);self.assertFalse(review['deletion_authorized'])

    def test_explicit_texture_bytes_reproduce_portable_blueprint(self):
        from test_village_textures import fixture
        from building_creator.application.commands.village_textures import image,export
        e,c,owner,bp=fixture();item=image(b'\x89PNG\r\n\x1a\ntexture-bytes','.png');textures={'C:/original/wall.png':item}
        bundle=export(capture(e,c,owner,{bp.building_id:bp}),textures)
        old=compare(e,c,owner,{bp.building_id:bp},bundle);self.assertFalse(old['documents_equal'])
        checked=compare(e,c,owner,{bp.building_id:bp},bundle,textures=textures);self.assertTrue(checked['documents_equal'],checked);self.assertEqual(['texture_resources'],checked['tested_resources']);self.assertFalse(checked['deletion_authorized'])
        changed={'C:/original/wall.png':image(b'\x89PNG\r\n\x1a\nchanged','.png')};result=compare(e,c,owner,{bp.building_id:bp},bundle,textures=changed);self.assertFalse(result['documents_equal']);self.assertIn('texture_resources',result['different_fields'])

if __name__=='__main__':unittest.main()
