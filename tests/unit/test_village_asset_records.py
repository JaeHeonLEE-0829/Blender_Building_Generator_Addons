from copy import deepcopy
import unittest
from test_assets_sdk import asset_document
from building_creator.assets import AssetRegistry
from building_creator.application.commands import village_assets as resources
from building_creator.core.values import digest

def mesh():return {'kind':'MESH','vertices':[[0,0,0],[1,0,0],[0,1,0]],'faces':[[0,1,2]],'materials':['user role'],'face_materials':[0],'smooth_faces':[True],'corner_uvs':[[[0,0],[1,0],[0,1]]],'corner_normals':[[[0,0,1]]*3],'vendor':{'do_not_rewrite':'source:window'}}

class VillageAssetRecords(unittest.TestCase):
    def test_original_metadata_and_snapshot_are_independent_and_unknowns_survive(self):
        asset=asset_document();asset['extensions']['vendor']={'id':asset['asset_id'],'data':[1,{'keep':True}]};geometry=mesh();old=deepcopy([asset,geometry]);record=resources.record(asset,geometry);registry,copied=resources.inputs([record]);self.assertEqual(old,[asset,geometry]);self.assertEqual(asset,registry.get(asset['asset_id'],asset['version']).to_dict());self.assertEqual(geometry,copied[(asset['asset_id'],asset['version'])]);copied[(asset['asset_id'],asset['version'])]['vertices'][0][0]=99;self.assertEqual(old,[asset,geometry]);self.assertEqual(0,record['realization']['vertices'][0][0])
    def test_immutable_provider_conflicts_duplicate_and_modified_payload_fail_closed(self):
        asset=asset_document();registry=AssetRegistry();registry.register(asset,owner='user-provider');r=resources.record(asset,mesh());self.assertEqual(1,len(resources.inputs([r],registry)[0].all()));self.assertEqual(1,len(registry.all()))
        with self.assertRaisesRegex(ValueError,'중복'):resources.inputs([r,r],registry)
        changed=deepcopy(r);changed['asset']['display_name']={'en':'different immutable version'};changed['document_sha256']=digest(changed['asset'])
        with self.assertRaisesRegex(ValueError,'충돌'):resources.inputs([changed],registry)
        changed=deepcopy(r);changed['realization']['vertices'][0][0]=.1
        with self.assertRaisesRegex(ValueError,'해시'):resources.validate(changed)
        self.assertEqual(asset,registry.all()[0].to_dict())
    def test_actual_topology_shading_corner_data_and_inline_contract_are_validated(self):
        for mutate in (lambda g:g.update(faces=[[0,1,999]]),lambda g:g.update(face_materials=[]),lambda g:g.update(smooth_faces=[]),lambda g:g.update(corner_uvs=[[[0,0]]])):
            geometry=mesh();mutate(geometry)
            with self.subTest(mutate=mutate),self.assertRaises(ValueError):resources.record(asset_document(),geometry)
        asset=asset_document();asset['extensions']['org.buildingcreator.geometry']=mesh();resources.record(asset,mesh());changed=mesh();changed['vertices'][0][0]=.25
        with self.assertRaisesRegex(ValueError,'선언'):resources.record(asset,changed)
    def test_copied_source_builds_without_original_provider_and_import_rebase_keeps_asset_data_exact(self):
        from building_creator.profiles.authoring import create_blueprint
        from building_creator.application.services.building import BuildingService
        from building_creator.core.design_identity import imported
        from building_creator.core.values import new_id
        bp=create_blueprint('HOUSE',parameters={'vegetation.count':0});d=bp.to_dict();cid=next(k for k,v in d['components'].items() if 'WINDOW' in v['semantic']);asset=asset_document();asset['semantic']=d['components'][cid]['semantic'];geometry=mesh();geometry['vendor']['owner-looking-opaque']=bp.building_id;record=resources.record(asset,geometry);binding={'asset_id':asset['asset_id'],'asset_version':asset['version'],'content_hash':asset['content_hash'],'binding_mode':'AUTO'};bp=bp.edited(lambda v:v['asset_bindings'].update({cid:binding}));original=bp.dumps();copied=resources.attach(bp,[record],{cid:binding});self.assertFalse(copied.read_only);self.assertEqual(original,bp.dumps());compiled,plan,_=BuildingService(None,None).prepare(copied);self.assertEqual(asset['asset_id'],plan.by_id[cid].geometry_value('asset_binding')['asset_id']);self.assertEqual('EXACT',compiled.to_dict()['asset_bindings'][cid]['binding_mode']);fork=imported(copied,new_id('bldg'));self.assertEqual(3,fork.to_dict()['generator']['generator_api_version']);self.assertEqual(copied.to_dict()['extensions'][resources.KEY],fork.to_dict()['extensions'][resources.KEY]);self.assertFalse(fork.read_only);_,fork_plan,_=BuildingService(None,None).prepare(fork);asset_part=next(p for p in fork_plan.components if p.geometry_value('asset_binding'));self.assertEqual(bp.building_id,asset_part.payload['geometry']['vendor']['owner-looking-opaque'])
    def test_actual_040_reader_keeps_new_generator_contract_readonly(self):
        from pathlib import Path
        import zipfile
        from building_creator.profiles.authoring import create_blueprint
        bp=create_blueprint('HOUSE',parameters={'vegetation.count':0});d=bp.to_dict();d['generator']['generator_api_version']=3;d['extensions'][resources.KEY]={'version':resources.VERSION,'records':[]};d['extensions']['org.buildingcreator.identity_rng']={'version':'1.0.0','building_id':bp.building_id}
        with zipfile.ZipFile(Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.40.zip') as z:s=z.read('building_creator/core/blueprint/model.py')
        scope={'__name__':'actual_040_blueprint'};exec(compile(s,'actual_040_blueprint.py','exec'),scope);old=scope['BuildingBlueprint'](d);self.assertTrue(old.read_only);self.assertEqual(d,old.to_dict())
    def test_explicit_assignment_updates_local_dependencies_and_missing_closure_never_uses_provider_fallback(self):
        from building_creator.profiles.authoring import create_blueprint
        from building_creator.application.services.building import BuildingService
        bp=create_blueprint('HOUSE',parameters={'vegetation.count':0});cid=next(k for k,v in bp.to_dict()['components'].items() if 'WINDOW' in v['semantic']);asset=asset_document();asset['semantic']=bp.to_dict()['components'][cid]['semantic'];binding={'asset_id':asset['asset_id'],'asset_version':asset['version'],'content_hash':asset['content_hash'],'binding_mode':'EXACT'};bp=bp.edited(lambda d:d['asset_bindings'].update({cid:binding}));copied=resources.attach(bp,[resources.record(asset,mesh())],{cid:binding});raw=copied.dumps();new=deepcopy(asset);new['version']='1.0.1';new['adapter_transform']['position']=[.1,0,0];registry=AssetRegistry();registry.register(new)
        broken=copied.edited(lambda d:d['asset_bindings'][cid].update(asset_version='1.0.1'))
        with self.assertRaisesRegex(ValueError,'같은 편집'):BuildingService(None,None,assets=registry,asset_realizations={(new['asset_id'],new['version']):mesh()}).prepare(broken)
        fixed=resources.assignment(copied,cid,new,mesh());self.assertEqual(raw,copied.dumps());self.assertEqual(2,len(fixed.to_dict()['extensions'][resources.KEY]['records']));BuildingService(None,None).prepare(fixed)
