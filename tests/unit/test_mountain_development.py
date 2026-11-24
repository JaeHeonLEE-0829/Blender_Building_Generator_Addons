import unittest
from building_creator.generators.mountain import mountain
from building_creator.generators.environment import EnvironmentGenerator,raw_height
from building_creator.core.environment import EnvironmentDocument


class MountainDevelopmentTests(unittest.TestCase):
    def test_real_ridge_contour_road_and_altitude_belts(self):
        e=mountain(size=96);d=e.to_dict();raw=e.dumps();g=next(iter(d['grounds'].values()));road=next(iter(d['roads'].values()))
        self.assertGreater(raw_height(g,0,0,d['strokes']),raw_height(g,0,-40,d['strokes'])+10)
        self.assertEqual(9,len(road['point_ids']));self.assertEqual(8,len(road['segment_ids']))
        self.assertTrue(all(abs(raw_height(g,*p[:2],d['strokes'])+.06-p[2])<1e-10 for p in road['points']))
        points=next(iter(d['vegetation'].values()))['frozen_points']
        self.assertTrue(all(p[2]<=96*.19 for p in points['TREE']));self.assertTrue(points['ROCK'])
        with self.assertRaisesRegex(ValueError,'최종 게이트'):EnvironmentGenerator().generate(e)
        plan=EnvironmentGenerator(_development_regions=('MOUNTAIN',)).generate(e)
        self.assertTrue(any(c.component['semantic'].startswith('road:') for c in plan.components));self.assertEqual(raw,e.dumps());self.assertEqual(raw,EnvironmentDocument.loads(raw).dumps())

    def test_new_ids_do_not_redraw_ridges_road_or_plant_variations(self):
        a,b=mountain(size=96,seed=8).data,mountain(size=96,seed=8).data
        self.assertNotEqual(a['environment_id'],b['environment_id'])
        self.assertEqual([[s['center'],s['radius'],s['amount']] for s in a['strokes']],[[s['center'],s['radius'],s['amount']] for s in b['strokes']])
        self.assertEqual(next(iter(a['roads'].values()))['points'],next(iter(b['roads'].values()))['points'])
        self.assertEqual(next(iter(a['vegetation'].values()))['frozen_points'],next(iter(b['vegetation'].values()))['frozen_points'])


if __name__=='__main__':unittest.main()
