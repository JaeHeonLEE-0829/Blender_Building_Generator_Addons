"""Terrain tiles cut by a road must stay valid after native float32 storage."""
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))

from building_creator.core.regions import cross
from building_creator.generators.environment import tile_mesh


def f32(value):
    return struct.unpack('f', struct.pack('f', value))[0]


GROUND = {
    'amplitude': 0, 'bounds': [-64, -64, 64, 64], 'cell_size': 2, 'extensions': {},
    'frame_id': 'frame_a', 'kind': 'TERRAIN', 'origin': [0, 0, 0.5], 'owner_id': 'env_a',
    'slope': [0, 0], 'surface_version': 3, 'tile_cells': 8,
}


def road(tag, points):
    return {
        'blend': 3, 'extensions': {}, 'frame_id': 'frame_a', 'ground_id': 'gnd_a', 'locked': False,
        'owner_id': 'env_a', 'point_ids': ['rdpt_' + tag + '0', 'rdpt_' + tag + '1'], 'points': points,
        'region_id': 'region_a', 'segment_ids': ['rdseg_' + tag + '0'], 'sidewalk': 1,
        'surface_version': 3, 'width': 4,
    }


# Captured from a live MOUNTAIN scene (2026-11-26): both roads were placed by
# clicking on a terrain grid vertex, so a road-edge corner grazes that vertex
# within about a micrometre.
ROADS = [
    road('b', [[-31.789059032082854, 9.839879004912891, 11.955755233764648],
               [-29.466522160820947, -16.110256820497792, 9.66]]),
    road('c', [[-19.071889945191003, -40.03115463028999, 7.513835906982422],
               [-17.56074135668888, 4.985254762278515, 11.455278396606445]]),
]
TILES = ([-32, -48, -16, -32], [-32, 0, -16, 16])


class TerrainFloat32WeldTests(unittest.TestCase):
    def test_road_cut_grazing_grid_vertex_leaves_no_degenerate_float32_triangle(self):
        for bounds in TILES:
            mesh = tile_mesh(GROUND, bounds, [], ROADS, [])
            stored = [[f32(c) for c in v] for v in mesh['vertices']]
            self.assertGreater(len(mesh['faces']), 128)
            for face in mesh['faces']:
                self.assertEqual(3, len(face), bounds)
                self.assertEqual(3, len(set(face)), (bounds, face))
                self.assertGreater(cross(*(stored[i] for i in face)), 0, (bounds, [mesh['vertices'][i] for i in face]))
            pairs = {}
            for i, v in enumerate(stored):
                pairs.setdefault((v[0], v[1]), []).append(i)
            self.assertEqual([], [ids for ids in pairs.values() if len(ids) > 1], bounds)

    def test_tile_without_grazing_cut_keeps_full_grid_coverage(self):
        mesh = tile_mesh(GROUND, [16, 16, 32, 32], [], ROADS, [])
        area = sum(cross(*(mesh['vertices'][i] for i in face)) for face in mesh['faces']) / 2
        self.assertAlmostEqual(256.0, area, places=6)

    def test_cut_tiles_keep_full_area_after_welding(self):
        for bounds in TILES:
            mesh = tile_mesh(GROUND, bounds, [], ROADS, [])
            area = sum(cross(*(mesh['vertices'][i] for i in face)) for face in mesh['faces']) / 2
            self.assertAlmostEqual(256.0, area, places=3)


if __name__ == '__main__':
    unittest.main()
