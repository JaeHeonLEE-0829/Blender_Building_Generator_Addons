"""Semantic scatter preserves clearance, orientation and bounded deterministic work."""
import math
from pathlib import Path
import random
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))
from building_creator.generators.vegetation.placement import scatter


class VegetationPlacementTests(unittest.TestCase):
    polygon = [[-5,-3],[5,-3],[5,3],[-5,3]]

    def test_rotated_footprint_rotates_identical_seed_candidates(self):
        angle = .72
        rotate = lambda p: [p[0]*math.cos(angle)-p[1]*math.sin(angle),
                            p[0]*math.sin(angle)+p[1]*math.cos(angle)]
        original = scatter(self.polygon, 12, seed=99)
        rotated = scatter([rotate(p) for p in self.polygon], 12, seed=99)
        self.assertEqual(original['candidate_indices'], rotated['candidate_indices'])
        for point, other in zip(original['positions'], rotated['positions']):
            for expected, actual in zip(rotate(point), other):
                self.assertAlmostEqual(expected, actual, places=10)

    def test_semantic_surface_and_expanded_clearance_filter(self):
        surfaces = [{'id':'garden','role':'SITE.PLANTING','polygon':[[8,-5],[18,-5],[18,5],[8,5]]},
                    {'id':'road','role':'ROAD','polygon':[[-18,-5],[-8,-5],[-8,5],[-18,5]]}]
        result = scatter(self.polygon, 30, seed=8, surfaces=surfaces,
                         clearances=[([8,-5,0],[12,5,3])], spacing=.3)
        self.assertEqual(30, len(result['positions']))
        self.assertTrue(all(p[0] > 12.55 for p in result['positions']))
        self.assertEqual({'garden'}, set(result['surface_ids']))
        self.assertGreater(result['metrics']['rejected']['clearance'], 0)
        self.assertEqual(result, scatter(self.polygon, 30, seed=8, surfaces=list(reversed(surfaces)),
                         clearances=[([8,-5,0],[12,5,3])], spacing=.3))

    def test_budgets_and_no_silent_fallback(self):
        result = scatter(self.polygon, 100, instance_budget=3, candidate_budget=8, spacing=0)
        self.assertEqual(3, len(result['positions']))
        self.assertIn('VEGETATION.INSTANCE_BUDGET', result['warnings'])
        result = scatter(self.polygon, 4, surfaces=[{'id':'road','role':'ROAD','polygon':self.polygon}])
        self.assertEqual([], result['positions'])
        self.assertEqual(0, result['metrics']['examined'])
        result = scatter(self.polygon, 4, candidate_budget=5, clearances=[([-100,-100,-10],[100,100,10])])
        self.assertEqual(5, result['metrics']['examined'])
        self.assertEqual([], result['positions'])

    def test_no_global_random_mutation_and_stable_prefix(self):
        state = random.getstate()
        short = scatter(self.polygon, 5, seed=12)
        long = scatter(self.polygon, 15, seed=12)
        self.assertEqual(short['positions'], long['positions'][:5])
        self.assertEqual(short['candidate_indices'], long['candidate_indices'][:5])
        self.assertEqual(state, random.getstate())

    def test_rejects_invalid_limits(self):
        for options in ({'candidate_budget':100001}, {'instance_budget':25001}, {'radius':-1}, {'spacing':math.nan}):
            with self.assertRaises(ValueError):
                scatter(self.polygon, 2, **options)


if __name__ == '__main__':
    unittest.main()
