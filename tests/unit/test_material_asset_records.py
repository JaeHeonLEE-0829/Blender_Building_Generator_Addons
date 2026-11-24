from copy import deepcopy
from pathlib import Path
import unittest,zipfile
from unittest.mock import patch

from test_material_resources import graph
from test_assets_sdk import asset_document
from building_creator.application.commands import material_resources as material,village_assets as assets
from building_creator.application.services.building import BuildingService
from building_creator.assets import AssetRegistry,AssetResolver
from building_creator.core.blueprint.model import BuildingBlueprint
from building_creator.core.design_identity import imported
from building_creator.core.values import new_id
from building_creator.profiles.authoring import create_blueprint


def fixture():
    bp=create_blueprint('HOUSE',parameters={'vegetation.count':0})
    cid=next(k for k,c in bp.to_dict()['components'].items() if 'WINDOW' in c['semantic'])
    source=asset_document('typed-static-material');source['semantic']=bp.to_dict()['components'][cid]['semantic']
    source['compatibility']['required_capabilities']=[material.CAPABILITY]
    record=material.record(graph())
    geometry={'kind':'MESH','vertices':[[0,0,0],[1,0,0],[0,0,1]],'faces':[[0,1,2]],
              'materials':['user'],'face_materials':[0],'material_resources':{'user':record['sha256']}}
    source['extensions']['org.buildingcreator.geometry']=deepcopy(geometry)
    source['extensions'][material.ASSET_KEY]={record['sha256']:record}
    binding={'asset_id':source['asset_id'],'asset_version':source['version'],'content_hash':source['content_hash'],'binding_mode':'EXACT'}
    return bp.edited(lambda d:d['asset_bindings'].update({cid:binding})),cid,source,geometry,record


class MaterialAssetRecords(unittest.TestCase):
    def test_static_graph_versions_freeze_once_and_plan_has_only_content_references(self):
        bp,cid,asset,geometry,shader=fixture();before=bp.dumps();registry=AssetRegistry();registry.register(asset)
        with patch.dict('sys.modules',{'bpy':None}):compiled,plan,_=BuildingService(None,None,assets=registry).prepare(bp)
        self.assertEqual(before,bp.dumps());self.assertEqual(4,compiled.to_dict()['generator']['generator_api_version'])
        copied=compiled.to_dict()['extensions'][assets.KEY];self.assertEqual('2.0.0',copied['version']);self.assertEqual('2.0.0',copied['records'][0]['version'])
        self.assertEqual({},copied['records'][0]['resources']);self.assertEqual({shader['sha256']:shader},assets.material_pool(copied['records']))
        self.assertEqual({'user':shader['sha256']},plan.by_id[cid].geometry_value('material_resources'))
        self.assertNotIn('material_graph',plan.by_id[cid].payload_json)
        _,again,_=BuildingService(None,None).prepare(compiled)
        self.assertEqual({p.component_id:p.hash for p in plan.components},{p.component_id:p.hash for p in again.components})
        fork=imported(compiled,new_id('bldg'));self.assertEqual(4,fork.to_dict()['generator']['generator_api_version'])
        self.assertEqual(copied,fork.to_dict()['extensions'][assets.KEY]);self.assertFalse(fork.read_only)
    def test_native_snapshot_pool_is_copied_and_missing_capability_or_resource_blocks(self):
        _,_,asset,geometry,shader=fixture();source=deepcopy(asset);source['extensions'].pop('org.buildingcreator.geometry');source['extensions'].pop(material.ASSET_KEY)
        geometry['material_resources']['user']=shader;before=deepcopy([source,geometry]);record=assets.record(source,geometry)
        self.assertEqual(before,[source,geometry]);self.assertEqual(shader,record['resources'][shader['sha256']]);self.assertEqual(shader['sha256'],record['realization']['material_resources']['user'])
        bad=deepcopy(source);bad['compatibility']['required_capabilities']=[]
        with self.assertRaisesRegex(ValueError,'리더'):assets.record(bad,geometry)
        bad=deepcopy(geometry);bad['material_resources']['user']='missing'
        with self.assertRaisesRegex(ValueError,'missing'):assets.record(source,bad)
    def test_actual_044_blueprint_reader_keeps_api4_readonly_and_old_asset_resolver_rejects_capability(self):
        bp,_,asset,geometry,_=fixture();record=assets.record(asset,geometry);compiled=assets.attach(bp,[record],bp.to_dict()['asset_bindings'])
        path=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.44.zip'
        with zipfile.ZipFile(path) as archive:code=archive.read('building_creator/core/blueprint/model.py').decode()
        namespace={'__name__':'old_blueprint_044'};exec(compile(code,str(path),'exec'),namespace)
        old=namespace['BuildingBlueprint'].loads(compiled.dumps());self.assertTrue(old.read_only);self.assertEqual(compiled.dumps(),old.dumps())
        registry=AssetRegistry();registry.register(asset);resolution=AssetResolver(registry).resolve({'semantic':asset['semantic'],'capabilities':[]},binding=bp.to_dict()['asset_bindings'][next(iter(bp.to_dict()['asset_bindings']))])
        self.assertFalse(resolution.ok);self.assertIn('required_capabilities',resolution.reasons)
    def test_resource_observation_ignores_layout_but_preserves_render_edits_and_source_metadata(self):
        record=material.record(graph());layout=deepcopy(record['graph']);layout['trees']['t0']['nodes'][0]['settings']['properties'].update(location=[123,456],location_absolute=[123,456],select=True,label='User label')
        changed=material.record(layout);self.assertNotEqual(record,changed);self.assertEqual(material.semantic_hash(record),material.semantic_hash(changed))
        layout['trees']['t0']['nodes'][0]['settings']['properties']['mute']=True
        self.assertNotEqual(material.semantic_hash(record),material.semantic_hash(material.record(layout)))
    def test_asset_metadata_projection_is_defensive_and_resolution_avoids_full_resource_copies(self):
        _,_,asset,_,_=fixture();registry=AssetRegistry();value=registry.register(asset);selected=value.project('compatibility');selected['compatibility']['required_capabilities'].clear()
        self.assertEqual([material.CAPABILITY],value.project('compatibility')['compatibility']['required_capabilities'])
        self.assertEqual(asset,value.to_dict())
        binding={'asset_id':asset['asset_id'],'asset_version':asset['version'],'content_hash':asset['content_hash'],'binding_mode':'EXACT'}
        with patch.object(type(value),'to_dict',side_effect=AssertionError('Resolver copied full shader resources')):
            for _ in range(10):self.assertTrue(AssetResolver(registry).resolve({'semantic':asset['semantic'],'capabilities':[material.CAPABILITY]},binding=binding).ok)

    def test_blueprint_UI_reads_do_not_copy_unrelated_resource_extensions(self):
        from building_creator.ui.inspectors.report import stage_overview
        bp,cid,asset,geometry,_=fixture();compiled=assets.attach(bp,[assets.record(asset,geometry)],bp.to_dict()['asset_bindings'])
        compiled=compiled.edited(lambda d:d['extensions'].update({'vendor.future':{'unknown':{'values':[1,2,3]}}}))
        before=compiled.dumps();old=stage_overview(compiled)
        with patch.object(compiled,'to_dict',side_effect=AssertionError('UI copied full resource payload')):
            self.assertEqual(old,stage_overview(compiled));projection=compiled.project('metadata','parameters','stage_graph')
            self.assertNotIn('extensions',projection);future=compiled.extension('vendor.future');future['unknown']['values'].clear()
            missing=compiled.extension('vendor.missing',{'values':[]});missing['values'].append(1)
            component=compiled.component(cid);component['parameters']['probe']='private copy';self.assertNotIn('probe',compiled.component(cid)['parameters']);self.assertIsNone(compiled.component('missing'))
        self.assertEqual({'unknown':{'values':[1,2,3]}},compiled.extension('vendor.future'));self.assertEqual({'values':[]},compiled.extension('vendor.missing',{'values':[]}));self.assertEqual(before,compiled.dumps())
