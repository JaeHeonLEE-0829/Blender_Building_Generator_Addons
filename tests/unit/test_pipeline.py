"""Universal logical plans and frozen schemas exercised through application preparation."""
import json
from pathlib import Path
import sys
import unittest
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
from building_creator.application.services.building import BuildingService
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.core.blueprint.model import BuildingBlueprint
from building_creator.core.contracts.generation import GenerationContext
from building_creator.core.values import digest,stable_id,Transform
from building_creator.generators.building import BuildingGenerator
from building_creator.generators.mep.routing import route,blocked
from building_creator.generators.roof.drainage import solve_drainage
from building_creator.generators.site.footprint import validate_polygon,setback
from building_creator.profiles.authoring import create_blueprint
from building_creator.validation.schema import validate
from building_creator.validation.plans import validate_plan


class PipelineTests(unittest.TestCase):
    def test_future_version_domains_remain_lossless_read_only(self):
        bp=create_blueprint('HOUSE')
        for key,value in [('generator_api_version',2),('asset_schema_version','2.0.0'),
                          ('plugin_sdk_version','2.0.0'),('addon_version','0.8.0')]:
            document=bp.to_dict(); document['generator'][key]=value
            future=BuildingBlueprint(document)
            self.assertTrue(future.read_only)
            self.assertEqual(document,future.to_dict())
            with self.assertRaises(ValueError):
                future.edited(lambda d:d['parameters'].update({'building.floor_count':5}))

    def test_oversized_setback_cannot_invert_footprint(self):
        with self.assertRaisesRegex(ValueError,'collapses'):
            setback([[0,0],[4,0],[4,4],[0,4]],3)

    def test_golden_runtime_plans_and_observer_noninterference(self):
        for name in ('apartment','house','factory'):
            blueprint=BuildingBlueprint.loads((ROOT/'tests/golden'/name/'blueprint.json').read_text())
            expected=json.loads((ROOT/'tests/golden'/name/'expected.json').read_text())
            self.assertEqual(expected['canonical_sha256'],blueprint.hash)
            on=BuildingService(None,Diagnostics()).prepare(blueprint)[1]
            off=BuildingService(None,Diagnostics(enabled=False)).prepare(blueprint)[1]
            self.assertEqual(on,off)
            self.assertEqual(expected['expected_component_ids'],sorted(on.by_id))
            self.assertEqual(expected['canonical_sha256'],blueprint.hash)
            self.assertGreater(validate_plan(blueprint,on)['vertices'],0)

    def test_builtin_profiles_schema_and_dag(self):
        for name in ('APARTMENT','HOUSE','FACTORY','TRADITIONAL','CUSTOM'):
            blueprint=create_blueprint(name,parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0})
            validate(blueprint.to_dict(),'blueprint')
            plan=BuildingService(None,Diagnostics()).prepare(blueprint)[1]
            self.assertTrue(plan.components)

    def test_rules_change_window_geometry(self):
        blueprint=create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0})
        before=BuildingService(None,Diagnostics()).prepare(blueprint)[1]
        rid=stable_id('rule','narrow-window')
        def edit(doc):
            doc['rules'][rid]={'rule_id':rid,'version':'1.0.0','priority':1,'enabled':True,
                              'condition':{'literal':True},'actions':[{'op':'SET','target':'window.width','value':.3}]}
        after=BuildingService(None,Diagnostics()).prepare(blueprint.edited(edit))[1]
        self.assertNotEqual(before.hash,after.hash)
        for c in after.components:
            if 'WINDOW' in c.payload['component']['semantic']:
                self.assertEqual(.3,c.payload['component']['parameters']['width_m'])

    def test_missing_exact_asset_is_not_silently_ignored(self):
        blueprint=create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0})
        cid=next(iter(blueprint.to_dict()['components']))
        edited=blueprint.edited(lambda d:d['asset_bindings'].update({cid:{'asset_id':stable_id('ast','missing'),
            'asset_version':'1.0.0','binding_mode':'EXACT','content_hash':'0'*64}}))
        with self.assertRaisesRegex(ValueError,'Asset resolution failed'):
            BuildingService(None,Diagnostics()).prepare(edited)

    def test_unknown_future_blueprint_roundtrip(self):
        doc=create_blueprint().to_dict(); doc['schema_version']='2.0.0'; doc['future']={'payload':[1,2,3]}
        bp=BuildingBlueprint(doc)
        self.assertTrue(bp.read_only); self.assertEqual(doc,bp.to_dict())
        with self.assertRaises(ValueError):
            bp.edited(lambda d:d.update(revision=2))

    def test_routing_respects_obstacles_and_pins(self):
        obstacles=[([1,-1,-1],[2,1,1])]
        points=route([0,0,0],[3,0,0],obstacles,pins=[[0,2,0]])
        self.assertIn((0,2,0),points)
        self.assertTrue(all(not blocked(a,b,obstacles,.05) for a,b in zip(points,points[1:])))

    def test_roof_solver_has_real_downhill_evidence(self):
        result=solve_drainage([[0,0,0],[1,0,.1],[1,1,.2],[0,1,.1]],[[0,1],[1,2],[2,3],[3,0]])
        self.assertEqual([[0,0,0]],result['low_points'])
        self.assertFalse(result['overflow_evidence'][0]['unserved'])

    def test_polygon_and_packaged_schema_fidelity(self):
        with self.assertRaises(ValueError):
            validate_polygon([[0,0],[1,1],[0,1],[1,0]])
        self.assertEqual([[-4,-4],[4,-4],[4,4],[-4,4]],setback([[-5,-5],[5,-5],[5,5],[-5,5]],1))
        for source in (ROOT/'schemas').glob('*.schema.json'):
            packaged=ROOT/'src/building_creator/resources/schemas'/source.name
            self.assertEqual(json.loads(source.read_text()),json.loads(packaged.read_text()))


if __name__=='__main__':
    unittest.main()
