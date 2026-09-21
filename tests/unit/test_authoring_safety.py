"""Regression tests for interactive authoring safety limits."""
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src'))
from building_creator.profiles.authoring import create_blueprint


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


if __name__=='__main__':
    unittest.main()
