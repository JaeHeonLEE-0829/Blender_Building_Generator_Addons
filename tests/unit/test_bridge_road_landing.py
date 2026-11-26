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

    def test_toe_in_line_with_the_road_end_meets_the_carriageway_not_the_sidewalk(self):
        data = {'roads': {'road_a': road([[0.0, 0.0, 9.0], [20.0, 0.0, 9.0]], width=4.0, sidewalk=1.0)}}
        self.assertAlmostEqual(9.0, road_landing_height(data, BRIDGE, [21.0, 0.5, 0.0]), places=6)
        # Off to the side of the same end it meets the sidewalk corner.
        self.assertAlmostEqual(9.15, road_landing_height(data, BRIDGE, [20.5, 2.6, 0.0]), places=6)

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

    def test_landing_pad_of_a_bridge_arriving_at_an_angle_stops_at_its_end_face(self):
        data = hub_fixture(9.66)
        ports = discover_ports_around(data, 'region_a', [0.0, 0.0, 9.66], 1.9)
        hub = {
            'hub_version': '1.0.0', 'hub_id': 'chub_00000000-0000-4000-8000-000000000001', 'region_id': 'region_a',
            'ground_id': 'gnd_a', 'owner_id': 'env_a', 'frame_id': 'frame_a', 'center': [0.0, 0.0, 9.66],
            'radius': 1.9, 'style': 'PLAZA', 'material': 'asphalt', 'ports': ports, 'locked': False, 'extensions': {},
        }
        mesh = hub_geometry(data, hub)
        port = next(p for p in ports if p['target_kind'] == 'BRIDGE')
        toe, into = port['point'], port['direction']
        # Nothing of the pad lies on the bridge's side of its end face: a pad squared to the
        # road used to cover the deck, and stood above it where the deck dipped away.
        beyond = [v for v in mesh['vertices'] if (v[0] - toe[0]) * into[0] + (v[1] - toe[1]) * into[1] > 1e-6]
        self.assertEqual([], beyond)
        # It still reaches 25 cm into the road (edge at y = -1.1) and both corners of the end face.
        self.assertAlmostEqual(-0.85, max(v[1] for v in mesh['vertices']), places=6)
        for lateral in (1.0, -1.0):
            corner = (toe[0] - into[1] * lateral, toe[1] + into[0] * lateral)
            self.assertTrue(any(abs(v[0] - corner[0]) < 1e-6 and abs(v[1] - corner[1]) < 1e-6 for v in mesh['vertices']))

    def test_sloping_through_road_with_sidewalk_and_a_junction_road_end_still_gets_a_plain_pad(self):
        # The road climbs 1 m over 10 m and has a sidewalk, so a landing 4 m along it sits
        # 0.55 m above the height at the hub centre while being exactly flush with the sidewalk.
        data = hub_fixture(0.0)
        data['roads']['road_a'].update(points=[[-10.0, 0.0, 9.0], [10.0, 0.0, 11.0]], width=4.0, sidewalk=1.0)
        toe = [4.0, -4.0, 10.55]
        ports = [
            port('BRIDGE', toe, [0.0, -1.0], 2.0, end='END'),
            port('ROAD', [-3.9, 0.0, 9.61], [-1.0, 0.0], 4.0, 1.0, end='INTERIOR_A'),
            port('ROAD', [3.9, 0.0, 10.39], [1.0, 0.0], 4.0, 1.0, end='INTERIOR_B'),
            # A side road ending on the through road is part of its T junction.
            port('ROAD', [0.0, 0.0, 10.0], [0.0, 1.0], 3.0, 0.0, end='END'),
        ]
        for p_ in ports[1:3]:
            p_.pop('anchor_z')
        hub = level_joint_hub('BRIDGEHEAD', ports)
        hub.update(center=[0.0, 0.0, 10.0], radius=3.6, material='asphalt')
        mesh = hub_geometry(data, hub)
        self.assertEqual({'sidewalk', 'retaining'}, set(mesh['materials']))
        self.assertLessEqual(max(v[2] for v in mesh['vertices']), 10.55 + 0.02)

    def test_sloping_road_landing_keeps_its_toe_as_the_port(self):
        data = hub_fixture(10.55)
        data['roads']['road_a'].update(points=[[-10.0, 0.0, 9.0], [10.0, 0.0, 11.0]], width=4.0, sidewalk=1.0)
        bridge = next(iter(data['bridges'].values()))
        bridge['points'] = [[4.0, -18.0, 9.0], [4.0, -4.0, 10.55]]
        bridge['deck_height'] = 10.9
        ports = discover_ports_around(data, 'region_a', [0.0, 0.0, 10.0], 3.6)
        bridge_port = next(p for p in ports if p['target_kind'] == 'BRIDGE')
        self.assertEqual([4.0, -4.0, 10.55], bridge_port['point'])


def level_joint_hub(style, ports):
    return {
        'hub_version': '1.0.0', 'hub_id': 'chub_00000000-0000-4000-8000-000000000002', 'region_id': 'region_a',
        'ground_id': 'gnd_a', 'owner_id': 'env_a', 'frame_id': 'frame_a', 'center': [0.0, 0.0, 0.5],
        'radius': 1.9, 'style': style, 'material': 'sidewalk', 'ports': ports, 'locked': False, 'extensions': {},
    }


def port(kind, point_xyz, direction, width, sidewalk=0.0, end='START'):
    return {
        'port_id': 'hpt_' + kind + str(point_xyz[0]) + str(point_xyz[1]), 'target_kind': kind,
        'target_id': kind.lower() + '_x', 'target_end': end, 'point': list(point_xyz), 'direction': list(direction),
        'width': width, 'sidewalk': sidewalk, 'anchor_z': point_xyz[2],
    }


FLAT = {'grounds': {'gnd_a': {'kind': 'FLAT', 'bounds': [-64, -64, 64, 64]}}, 'strokes': []}


class LevelJointPadTests(unittest.TestCase):
    def test_three_level_bridges_on_open_ground_share_one_flat_pad(self):
        ports = [
            port('BRIDGE', [0.0, 1.2, 0.5], [0.0, 1.0], 2.0),
            port('BRIDGE', [1.3, -0.6, 0.5], [0.9, -0.44], 2.0),
            port('BRIDGE', [-1.3, -0.6, 0.5], [-0.9, -0.44], 2.0),
        ]
        mesh = hub_geometry(FLAT, level_joint_hub('BRIDGEHEAD', ports))
        self.assertEqual({'sidewalk', 'retaining'}, set(mesh['materials']))
        # Paved top only: nothing stands above it (no curb ring, gate post or rail).
        self.assertLessEqual(max(v[2] for v in mesh['vertices']), 0.5 + 0.02)
        # Every toe lies inside the paved outline.
        top = [v for v in mesh['vertices'] if abs(v[2] - 0.512) < 1e-6]
        xs, ys = [v[0] for v in top], [v[1] for v in top]
        for p in ports:
            self.assertTrue(min(xs) <= p['point'][0] <= max(xs) and min(ys) <= p['point'][1] <= max(ys))

    def test_road_ends_only_are_paved_in_asphalt(self):
        ports = [
            port('ROAD', [0.0, 2.0, 0.56], [0.0, 1.0], 3.0, 1.0),
            port('ROAD', [2.0, 0.0, 0.56], [1.0, 0.0], 3.0, 1.0),
        ]
        mesh = hub_geometry(FLAT, level_joint_hub('PLAZA', ports))
        self.assertEqual({'asphalt', 'retaining'}, set(mesh['materials']))

    def test_explicit_roundabout_keeps_its_disc(self):
        ports = [
            port('ROAD', [0.0, 3.0, 0.56], [0.0, 1.0], 3.0, 1.0),
            port('ROAD', [3.0, 0.0, 0.56], [1.0, 0.0], 3.0, 1.0),
        ]
        hub = level_joint_hub('ROUNDABOUT', ports)
        hub['radius'] = 3.6
        mesh = hub_geometry(FLAT, hub)
        self.assertIn('curb', mesh['materials'])

    def test_joint_with_a_real_height_difference_is_not_flattened(self):
        ports = [
            port('BRIDGE', [0.0, 2.6, -0.4], [0.0, 1.0], 2.0),
            port('ROAD', [2.4, 0.0, 0.56], [1.0, 0.0], 3.0, 0.0),
        ]
        mesh = hub_geometry(FLAT, level_joint_hub('BRIDGEHEAD', ports))
        self.assertIn('curb', mesh['materials'])


if __name__ == '__main__':
    unittest.main()
