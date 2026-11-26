"""A pedestrian bridge landing that touches a road meets the road surface."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))

from building_creator.core.connection_hubs import discover_ports_around
from building_creator.generators.bridges import road_landing_height
from building_creator.generators.connection_hubs import geometry as hub_geometry


def road(points, width=2.2, sidewalk=0):
    return {
        'ground_id': 'gnd_a', 'frame_id': 'frame_a', 'points': points, 'width': width,
        'sidewalk': sidewalk, 'blend': 2, 'surface_version': 3,
    }


BRIDGE = {'width': 2.0, 'ground_id': 'gnd_a', 'frame_id': 'frame_a'}


class RoadLandingHeightTests(unittest.TestCase):
    def test_toe_touching_road_takes_interpolated_road_height(self):
        data = {'roads': {'road_a': road([[0.0, 0.0, 9.0], [20.0, 0.0, 11.0]])}}
        # 1.1 m half road + oblique toe centre 0.8 m out, halfway along the road.
        self.assertAlmostEqual(10.0, road_landing_height(data, BRIDGE, [10.0, -1.9, 0.0]), places=6)

    def test_toe_touching_a_road_with_sidewalk_takes_the_sidewalk_top(self):
        data = {'roads': {'road_a': road([[0.0, 0.0, 9.0], [20.0, 0.0, 9.0]], width=4.0, sidewalk=1.0)}}
        self.assertAlmostEqual(9.15, road_landing_height(data, BRIDGE, [10.0, -4.0, 0.0]), places=6)

    def test_landing_away_from_any_road_stays_on_the_ground(self):
        data = {'roads': {'road_a': road([[0.0, 0.0, 9.0], [20.0, 0.0, 11.0]])}}
        self.assertIsNone(road_landing_height(data, BRIDGE, [10.0, -4.0, 0.0]))

    def test_road_on_another_ground_or_frame_is_ignored(self):
        other = road([[0.0, 0.0, 9.0], [20.0, 0.0, 11.0]])
        other['ground_id'] = 'gnd_b'
        self.assertIsNone(road_landing_height({'roads': {'road_b': other}}, BRIDGE, [10.0, -1.5, 0.0]))


def hub_fixture(bridge_end_z):
    """A 2.2 m through road at z=9.66 with a 2 m bridge landing obliquely beside it."""
    bridge = {
        'bridge_version': '1.0.0', 'bridge_id': 'brdg_00000000-0000-4000-8000-000000000001', 'kind': 'PEDESTRIAN',
        'ground_id': 'gnd_a', 'frame_id': 'frame_a', 'owner_id': 'env_a', 'region_id': 'region_a',
        'points': [[-12.0, -14.0, 8.4], [-1.1, -1.6, bridge_end_z]],
        'point_ids': ['brpt_00000000-0000-4000-8000-000000000001', 'brpt_00000000-0000-4000-8000-000000000002'],
        'width': 2.0, 'sidewalk': 0.0, 'deck_thickness': 0.4, 'deck_height': 9.94, 'approach_length': 3.5,
        'pier_spacing': 6.0, 'pier_size': 0.5, 'rail_height': 1.1, 'water_clearance': 0.5, 'wave_allowance': 0.2,
        'channel_clearance': 1.0, 'foundation_embed': 0.75, 'foundations': {}, 'water_ids': [], 'road_endpoints': [],
    }
    return {
        'regions': {'region_a': {'frame_id': 'frame_a', 'ground_id': 'gnd_a', 'owner_id': 'env_a'}},
        'frames': {'frame_a': {'origin': [0.0, 0.0, 0.0], 'yaw': 0.0}},
        'grounds': {'gnd_a': {'kind': 'FLAT', 'bounds': [-64, -64, 64, 64]}},
        'roads': {'road_a': {**road([[-30.0, 0.0, 9.66], [30.0, 0.0, 9.66]]), 'region_id': 'region_a'}},
        'bridges': {bridge['bridge_id']: bridge},
        'strokes': [],
    }


class LevelLandingHubTests(unittest.TestCase):
    def test_level_landing_port_stays_at_the_toe_instead_of_climbing_the_ramp(self):
        data = hub_fixture(9.66)
        ports = discover_ports_around(data, 'region_a', [0.0, 0.0, 9.66], 1.9)
        bridge_port = next(p for p in ports if p['target_kind'] == 'BRIDGE')
        self.assertEqual([-1.1, -1.6, 9.66], bridge_port['point'])
        self.assertEqual({'INTERIOR_A', 'INTERIOR_B'}, {p['target_end'] for p in ports if p['target_kind'] == 'ROAD'})

    def test_landing_below_the_hub_still_samples_the_ramp_for_steps(self):
        data = hub_fixture(8.4)
        ports = discover_ports_around(data, 'region_a', [0.0, 0.0, 9.66], 1.9, max_dz=2.6)
        bridge_port = next(p for p in ports if p['target_kind'] == 'BRIDGE')
        self.assertNotEqual([-1.1, -1.6, 8.4], bridge_port['point'])

    def test_through_road_hub_with_level_bridge_has_no_steps_and_no_gate_posts_in_the_walkway(self):
        data = hub_fixture(9.66)
        ports = discover_ports_around(data, 'region_a', [0.0, 0.0, 9.66], 1.9)
        hub = {
            'hub_version': '1.0.0', 'hub_id': 'chub_00000000-0000-4000-8000-000000000001', 'region_id': 'region_a',
            'ground_id': 'gnd_a', 'owner_id': 'env_a', 'frame_id': 'frame_a', 'center': [0.0, 0.0, 9.66],
            'radius': 1.9, 'style': 'PLAZA', 'material': 'asphalt', 'ports': ports, 'locked': False, 'extensions': {},
        }
        mesh = hub_geometry(data, hub)
        self.assertEqual({'sidewalk', 'retaining'}, set(mesh['materials']))
        self.assertLessEqual(len(mesh['faces']), 12)
        # A hub stands on the ground. Carrying 'ground_id' would make every surface reader
        # sample its curbs and posts as terrain and fail later road edits beneath it.
        self.assertNotIn('ground_id', mesh)
        self.assertEqual('gnd_a', mesh['hub_ground_id'])
        toe = next(p for p in ports if p['target_kind'] == 'BRIDGE')['point']
        # Nothing taller than a curb may stand within the bridge mouth.
        tall = [
            v for v in mesh['vertices']
            if v[2] > 9.66 + 0.4 and (v[0] - toe[0]) ** 2 + (v[1] - toe[1]) ** 2 < 0.8 ** 2
        ]
        self.assertEqual([], tall)
        # A level landing needs no stair treads: no horizontal face sits between hub and landing height.
        self.assertTrue(all(abs(v[2] - 9.66) < 0.3 or v[2] < 9.0 or v[2] > 9.66 + 0.4 for v in mesh['vertices']))


if __name__ == '__main__':
    unittest.main()
