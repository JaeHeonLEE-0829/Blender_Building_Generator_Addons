"""A road placed on sculpted terrain must not make untouched plants read as edited."""
import math
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))

from building_creator.application.commands.environment import height_strokes
from building_creator.application.commands.roads import propose as road_propose
from building_creator.core.city import CityDocument
from building_creator.core.values import digest
from building_creator.generators.environment import EnvironmentGenerator, scatter_points
from building_creator.generators.mountain import mountain

# Captured from a live MOUNTAIN scene (2026-11-26): nine 10 m brush stamps raise a hill,
# then a 3.9 m road is clicked on top of it.
HILL = [
    (-47.12455749511719, -43.281349182128906),
    (-46.68092346191406, -43.98585891723633),
    (-47.81650924682617, -44.431060791015625),
    (-48.57184982299805, -45.19860076904297),
    (-49.28907012939453, -45.978633880615234),
    (-49.984275817871094, -46.17918014526367),
    (-50.36200714111328, -46.333927154541016),
    (-51.02813720703125, -46.5447998046875),
    (-50.21795654296875, -46.579837799072266),
]
ROAD_A = [-49.120628356933594, -46.718021392822266, 8.31728744506836]
ROAD_B = [-45.33173751831055, -45.851097106933594, 7.947999954223633]


def f32(value):
    return struct.pack('f', value)


def clear_plants_near_road(settings, reach):
    dx, dy = ROAD_B[0] - ROAD_A[0], ROAD_B[1] - ROAD_A[1]

    def far(row):
        t = max(0.0, min(1.0, ((row[0] - ROAD_A[0]) * dx + (row[1] - ROAD_A[1]) * dy) / (dx * dx + dy * dy)))
        return math.hypot(row[0] - ROAD_A[0] - t * dx, row[1] - ROAD_A[1] - t * dy) > reach

    settings['frozen_points'] = {kind: [row for row in rows if far(row)] for kind, rows in settings['frozen_points'].items()}
    settings['layout_hash'] = digest(settings['frozen_points'])


def scatter_rows(plan):
    rows = {}
    for entry in plan.components:
        if entry.component['semantic'].startswith('scatter:'):
            for kind, values in entry.payload['geometry']['groups'].items():
                for row in values:
                    rows[row[6] if len(row) > 6 else (kind, row[0], row[1])] = (entry.component['semantic'], row)
    return rows


class ScatterHeightStabilityTests(unittest.TestCase):
    def test_short_road_on_a_brushed_hill_changes_no_plant_below_float32_precision(self):
        env = mountain(size=128.0, seed=42, expression='ANIME')
        gid = next(iter(env.data['grounds']))
        rid = next(iter(env.data['regions']))
        env = height_strokes(env, gid, [((x, y, 0.0), 10.0, 1.0) for x, y in HILL])
        self.assertIn('frozen_points', env.data['vegetation'][gid])
        # As in the live scene, the plants in the road's way have already been cleared.
        env = env.edited(lambda d: clear_plants_near_road(d['vegetation'][gid], 8.0))

        generator = EnvironmentGenerator()
        before = generator.generate(env)
        city = CityDocument().edited(lambda d: d.update(version='1.2.0'))
        proposal = road_propose(env, city, '', rid, 'CREATE', position=ROAD_A, end_position=ROAD_B, width=4.0, sidewalk=1.0)
        self.assertFalse(proposal['blocked'], proposal['report']['reasons'])
        after = generator.generate(proposal['environment'])

        old_rows, new_rows = scatter_rows(before), scatter_rows(after)
        self.assertEqual(set(old_rows), set(new_rows))
        # The hill really moved these plants off their stored rows, so their heights are sampled.
        doc_rows = {row[6]: row for values in env.data['vegetation'][gid]['frozen_points'].values() for row in values}
        sculpted = [key for key, (_sem, row) in old_rows.items() if f32(row[2]) != f32(doc_rows[key][2])]
        self.assertGreater(len(sculpted), 5)
        # A plant whose realized float32 height is unchanged keeps its exact previous value.
        noise = [
            (semantic, repr(old_rows[key][1][2]), repr(row[2]))
            for key, (semantic, row) in new_rows.items()
            if row != old_rows[key][1] and f32(row[2]) == f32(old_rows[key][1][2]) and row[:2] == old_rows[key][1][:2]
        ]
        self.assertEqual([], noise)

    def test_previous_height_is_kept_only_when_float32_identical(self):
        ground = {'kind': 'TERRAIN', 'bounds': [0, 0, 8, 8], 'cell_size': 2, 'tile_cells': 4, 'origin': [0, 0, 0],
                  'slope': [0.25, 0.0], 'amplitude': 0, 'surface_version': 3}
        key = 'a' * 64
        settings = {'frozen_points': {'TREE': [[3.0, 3.0, 9.0, 1.0, 0.0, 1, key]]}, 'resource_version': 2}
        sampled = scatter_points(ground, [0, 0, 8, 8], settings, [], [], [], 0)['TREE'][0][2]
        self.assertNotEqual(f32(9.0), f32(sampled))

        nudged = struct.unpack('d', struct.pack('q', struct.unpack('q', struct.pack('d', sampled))[0] + 1))[0]
        self.assertNotEqual(sampled, nudged)
        self.assertEqual(f32(sampled), f32(nudged))
        kept = scatter_points(ground, [0, 0, 8, 8], settings, [], [], [], 0, previous={'TREE': [[3.0, 3.0, nudged, 1.0, 0.0, 1, key]]})
        self.assertEqual(nudged, kept['TREE'][0][2])

        moved = scatter_points(ground, [0, 0, 8, 8], settings, [], [], [], 0, previous={'TREE': [[3.0, 3.0, sampled + 0.25, 1.0, 0.0, 1, key]]})
        self.assertEqual(sampled, moved['TREE'][0][2])


if __name__ == '__main__':
    unittest.main()
