"""Additional volume and opening geometry respects explicit local contracts."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src'))
from building_creator.profiles.authoring import create_blueprint
from building_creator.core.blueprint.model import BuildingBlueprint
from building_creator.core.contracts.generation import GenerationContext
from building_creator.core.values import canonical_json,stable_id,Transform
from building_creator.core.semantic.spatial import transform_point
from building_creator.generators.building import BuildingGenerator
from building_creator.generators.geometry import box,combine
from building_creator.validation.plans import validate_plan


class DetailGeometryTests(unittest.TestCase):
    def setUp(self):
        self.blueprint=create_blueprint(parameters={'vegetation.count':0})
        self.generator=BuildingGenerator()

    def test_asset_fixture_scale_matches_ports_and_route(self):
        bp=self.blueprint.edited(lambda doc:doc['parameters'].update({'fixture.scale':2}))
        fixture=next(c for c in bp.to_dict()['components'].values() if c['component_type']=='FIXTURE')
        geometry=combine([box((.5,.2,.4),material='metal')])
        context=GenerationContext(bp,asset_geometry=((fixture['component_id'],canonical_json(geometry)),))
        plan=self.generator.generate(context)
        payload=plan.by_id[fixture['component_id']].payload
        mesh=payload['geometry']; component=payload['component']
        self.assertAlmostEqual(1.,max(v[0] for v in mesh['vertices'])-min(v[0] for v in mesh['vertices']))
        self.assertEqual([0,-.6,0],component['ports'][0]['transform']['position'])
        route=next(c.payload for c in plan.components if c.payload['component']['component_type']=='MEP_ROUTE')
        self.assertEqual(transform_point([0,-.6,0],component['transform']),route['geometry']['evidence']['route_graph']['nodes'][0])
        self.assertEqual(.5,max(v[0] for v in geometry['vertices'])-min(v[0] for v in geometry['vertices']))

    def detail_blueprint(self,enclosed=True):
        doc=self.blueprint.to_dict()
        main=next(c for c in doc['components'].values() if c['semantic']=='BUILDING.MASSING')
        # Sort before the main mass to prove serialization cannot change selection.
        detail=deepcopy(main); cid='cmp_00000000-0000-4000-8000-000000000001'
        detail.update(component_id=cid,semantic='MASSING.PENTHOUSE',slot_key='massing.detail.penthouse',
                      transform=Transform((0,0,14)).to_dict(),
                      parameters={'detail_volume':True,'polygon':[[1,1],[5,1],[5,3],[1,3]],
                                  'floor_count':2,'floor_height_m':2.,'enclosed':enclosed,'massing_family':'PENTHOUSE'})
        detail['anchors']=[]; detail['ports']=[]; detail['clearances']=[]
        doc['components'][cid]=detail
        doc['components'][main['component_id']]['parameters'].update(taper=.4,offset_x=.7)
        return BuildingBlueprint(doc),cid

    def test_detail_volume_uses_own_polygon_levels_and_base_without_main_taper(self):
        bp,cid=self.detail_blueprint()
        plan=self.generator.generate(GenerationContext(bp)); validate_plan(bp,plan)
        payload=plan.by_id[cid].payload; geometry=payload['geometry']
        self.assertEqual([0,2,4],geometry['evidence']['floor_levels'])
        self.assertEqual([14,16,18],geometry['evidence']['building_floor_levels'])
        world=[transform_point(v,payload['component']['transform']) for v in geometry['vertices']]
        self.assertAlmostEqual(1,min(v[0] for v in world)); self.assertAlmostEqual(5,max(v[0] for v in world))
        self.assertAlmostEqual(13.91,min(v[2] for v in world)); self.assertAlmostEqual(18.09,max(v[2] for v in world))
        roundtrip=BuildingBlueprint.loads(bp.dumps())
        self.assertEqual(plan.hash,self.generator.generate(GenerationContext(roundtrip)).hash)
        opened,_=self.detail_blueprint(False)
        open_mesh=self.generator.generate(GenerationContext(opened)).by_id[cid].payload['geometry']
        self.assertGreater(len(geometry['faces']),len(open_mesh['faces']))
        self.assertNotIn('wall',open_mesh['materials'])

    def test_vent_and_louver_have_blades_without_glass_or_interior_proxy(self):
        document=self.blueprint.to_dict()
        opening=deepcopy(next(c for c in document['components'].values() if c['component_type']=='OPENING'))
        for kind in ('VENT','LOUVER'):
            opening['semantic']='OPENING.'+kind
            opening['parameters'].update(louver_count=7,louver_angle_deg=35,louver_depth_m=.2)
            geometry=self.generator.geometry(opening,document)
            self.assertEqual(7,geometry['evidence']['louver_count'])
            self.assertFalse(geometry['evidence']['interior_proxy'])
            self.assertNotIn('glass',geometry['materials']); self.assertNotIn('interior',geometry['materials'])
            self.assertIn('metal',geometry['materials'])
        opening['parameters']['louver_count']=0
        with self.assertRaises(ValueError):
            self.generator.geometry(opening,document)

    def test_custom_opening_parameters_and_canopy_supports(self):
        doc=self.blueprint.to_dict()
        opening=deepcopy(next(c for c in doc['components'].values() if c['component_type']=='OPENING'))
        opening['semantic']='OPENING.CUSTOM'
        opening['parameters'].update(panel_material='custom_panel',panel_depth_m=.15,interior_proxy=False)
        geometry=self.generator.geometry(opening,doc)
        self.assertIn('custom_panel',geometry['materials']); self.assertFalse(geometry['evidence']['interior_proxy'])
        canopy=deepcopy(opening); canopy['component_type']='EXTERIOR_STRUCTURE'; canopy['semantic']='EXTERIOR.CANOPY'
        canopy['parameters']={'width_m':3,'depth_m':1.5,'railing':False,'stairs':False,'canopy':True,'support_height_m':2.4}
        geometry=self.generator.geometry(canopy,doc)
        self.assertEqual(2,geometry['evidence']['support_count'])
        self.assertAlmostEqual(-2.4,min(v[2] for v in geometry['vertices']))
        self.assertIn('structure',geometry['materials'])


if __name__=='__main__':
    unittest.main()
