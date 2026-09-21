"""Regression tests for interactive authoring safety limits."""
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src'))
from building_creator.profiles.authoring import create_blueprint
from building_creator.application.services.building import BuildingService
from building_creator.application.services.diagnostics import Diagnostics


class AuthoringSafetyTests(unittest.TestCase):
    def test_large_default_request_hits_component_budget(self):
        with self.assertRaisesRegex(ValueError,'safety budget'):
            create_blueprint('APARTMENT',parameters={
                'building.floor_count':200,
                'facade.bays':100,
                'balcony.enabled':True,
                'vegetation.count':0,
            })

    def test_many_edge_custom_boundary_adapts_bays_and_frames(self):
        polygon=[[math.cos(i*math.tau/16)*5,math.sin(i*math.tau/16)*5] for i in range(16)]
        blueprint=create_blueprint('APARTMENT',parameters={
            'site.polygon':polygon,
            'building.floor_count':2,
            'facade.bays':4,
            'balcony.enabled':False,
            'vegetation.count':0,
        })
        doc=blueprint.to_dict()
        openings=[c for c in doc['components'].values() if c['component_type']=='OPENING']
        self.assertTrue(openings)
        self.assertLess(len(doc['components']),300)
        for component in openings:
            p=component['parameters']
            self.assertGreater(p['width_m'],2*p['frame_m'])
            self.assertGreater(p['height_m'],2*p['frame_m'])

    def test_custom_boundary_plans_mep_without_false_port_collision(self):
        polygon=[[-6,-3],[0,-4],[6,-2],[7,2],[2,4],[-5,3]]
        blueprint=create_blueprint('APARTMENT',parameters={
            'site.polygon':polygon,
            'building.floor_count':2,
            'facade.bays':3,
            'balcony.enabled':False,
            'vegetation.count':0,
        })
        compiled,plan,changes=BuildingService(None,Diagnostics()).prepare(blueprint)
        self.assertEqual(compiled.building_id,plan.building_id)
        self.assertTrue(any(c.payload['component']['component_type']=='MEP_ROUTE' for c in plan.components))
        self.assertTrue(changes.changes)

    def test_guided_entrance_and_structure_settings_compile(self):
        blueprint=create_blueprint('APARTMENT',parameters={
            'building.floor_count':2,
            'facade.bays':4,
            'entrance.facade':'right',
            'entrance.bay':1,
            'structure.columns_enabled':False,
            'vegetation.count':0,
        })
        doc=blueprint.to_dict()
        door=next(c for c in doc['components'].values() if c['semantic']=='OPENING.DOOR.MAIN')
        self.assertIn('facade.right.floor.01.bay.01',door['slot_key'])
        mass=next(c for c in doc['components'].values() if c['component_type']=='MASSING' and not c['parameters'].get('detail_volume'))
        self.assertFalse(mass['parameters']['columns_enabled'])


if __name__=='__main__':
    unittest.main()
