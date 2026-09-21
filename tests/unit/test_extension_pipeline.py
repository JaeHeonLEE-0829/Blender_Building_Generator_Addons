"""Public registrations must affect normal Application preparation, not only registries."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src'))
from building_creator.sdk import runtime_registry,runtime_packs,DataPack
from building_creator.core.values import canonical_json,digest,stable_id
from building_creator.application.services.building import BuildingService
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.application.services.extensions import localized_document
from building_creator.profiles.authoring import create_blueprint
from building_creator.assets import AssetRegistry
from building_creator.core.values import Transform
from test_assets_sdk import asset_document


class ExtensionPipelineTests(unittest.TestCase):
    def test_bound_asset_port_changes_route_before_generation(self):
        bp=create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0})
        original=BuildingService(None,Diagnostics()).prepare(bp)[1]
        cid=next(c.component_id for c in original.components if c.payload['component']['component_type']=='FIXTURE')
        source=original.by_id[cid].payload['component']
        asset=asset_document('fixture')
        asset['semantic']=source['semantic']
        asset['ports']=[{'port_id':stable_id('port','asset-drain'),'type':'DRAIN',
                         'transform':Transform((0,-.8,.2),space='ASSET').to_dict(),
                         'direction':[0,-1,0],'required':True,'compatible_route_types':['PIPE']}]
        asset['extensions']['org.buildingcreator.geometry']=original.by_id[cid].payload['geometry']
        assets=AssetRegistry(); assets.register(asset)
        edited=bp.edited(lambda d:d['asset_bindings'].update({cid:{'asset_id':asset['asset_id'],
            'asset_version':'1.0.0','binding_mode':'EXACT','content_hash':asset['content_hash']}}))
        compiled,plan,_=BuildingService(None,Diagnostics(),assets=assets).prepare(edited)
        route=next(c for c in plan.components if c.payload['component']['component_type']=='MEP_ROUTE')
        port=compiled.to_dict()['components'][cid]['ports'][0]
        self.assertNotEqual(asset['ports'][0]['port_id'],port['port_id'])
        self.assertEqual(port['port_id'],route.payload['component']['parameters']['source_port'])
        expected=[source['transform']['position'][i]+[0,-.8,.2][i] for i in range(3)]
        self.assertEqual(expected,route.payload['geometry']['evidence']['route_graph']['nodes'][0])

    def test_pack_rule_reaches_geometry_and_unregister_stops_injection(self):
        rid=stable_id('rule','pack-width')
        rule={'rule_id':rid,'version':'1.0.0','priority':1,'enabled':True,
              'condition':{'literal':True},'actions':[{'op':'SET','target':'window.width','value':.31}]}
        documents={'rules':[rule],'localization':[{'org.test.caption':{'ko':'시험','en':'Test'}}]}
        pack=DataPack(canonical_json({'id':'org.test.pack'}),canonical_json(documents),digest(documents))
        bp=create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0})
        service=BuildingService(None,Diagnostics())
        before=service.prepare(bp)[1]
        runtime_packs.register(pack)
        try:
            compiled,after,_=service.prepare(bp)
            self.assertIn(rid,compiled.to_dict()['rules'])
            self.assertNotEqual(before.hash,after.hash)
            self.assertEqual('시험',localized_document('localization','org.test.caption'))
        finally:
            runtime_packs.unregister('org.test.pack')
        self.assertEqual(before,service.prepare(bp)[1])

    def test_validator_blocks_normal_pipeline_and_unregister_restores_it(self):
        manifest={'id':'org.pipeline','name':'Pipeline','version':'1.0.0','type':'CODE_PLUGIN',
                  'sdk_version':'^1.0.0','entrypoint':'pipeline:register',
                  'requires':{'building_creator':'>=0.7.0 <0.8.0'},'provides':['VALIDATOR'],
                  'requires_capabilities':[],'permissions':[],'extensions':{}}
        class Plugin:
            def register(self,context):
                context.register('VALIDATOR','org.pipeline.validate',self)
            def unregister(self,context):
                self.closed=True
            def validate(self,blueprint):
                return ['explicit test rejection']
        plugin=Plugin(); runtime_registry.register(manifest,plugin)
        bp=create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0})
        try:
            with self.assertRaisesRegex(ValueError,'explicit test rejection'):
                BuildingService(None,Diagnostics()).prepare(bp)
        finally:
            runtime_registry.unregister('org.pipeline')
        self.assertTrue(plugin.closed)
        self.assertTrue(BuildingService(None,Diagnostics()).prepare(bp)[1].components)


if __name__=='__main__':
    unittest.main()
