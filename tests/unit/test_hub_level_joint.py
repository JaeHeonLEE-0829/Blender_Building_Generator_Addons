"""Branch ends meeting at one level are joined by one surface, whatever the angle between them."""
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))

from building_creator.core.connection_hubs import road_end_setback
from building_creator.generators.connection_hubs import _MeshBuilder, _corner_run, _ear_triangles, _level_joint, _simple_outline
from building_creator.generators.environment import road_mesh


def port(kind, point, direction, width=4.0, sidewalk=1.0, paved=True):
    return {'target_kind': kind, 'point': list(point), 'direction': list(direction), 'width': width, 'sidewalk': sidewalk, 'paved': paved}


def build(ports, ground=-5.0):
    mb = _MeshBuilder()
    done = _level_joint(mb, ports, [p['point'][2] for p in ports], -8.0, lambda p: p['target_kind'] == 'ROAD' or bool(p.get('paved')), lambda x, y, z: ground)
    return done, mb


class LevelJointTests(unittest.TestCase):
    def test_outer_corner_is_rounded_from_the_nearer_end_face(self):
        # Two edges meeting at a right angle at (3, 0), 3 m and 5 m from their end faces: the
        # outside of a turn to the left.
        run = _corner_run((0.0, 0.0), (-1.0, 0.0), (3.0, 5.0), (0.0, 1.0), 1.5, 30.0)
        self.assertEqual(9, len(run))
        self.assertEqual(((0.0, 0.0), (3.0, 5.0)), (run[0], run[-1]))
        # The arc starts at the nearer face (3 m) on both edges and never reaches the corner itself.
        self.assertAlmostEqual(0.0, math.dist(run[1], (0.0, 0.0)), places=6)
        self.assertAlmostEqual(0.0, math.dist(run[-2], (3.0, 3.0)), places=6)
        for x, y in run[1:-1]:
            self.assertAlmostEqual(3.0, math.dist((x, y), (0.0, 3.0)), places=6)
        # The inside of a turn is given a turning radius only.
        inner = _corner_run((3.0, 0.0), (1.0, 0.0), (0.0, 5.0), (0.0, 1.0), 1.5, 30.0)
        for x, y in inner[1:-1]:
            self.assertAlmostEqual(1.5, math.dist((x, y), (1.5, 1.5)), places=6)
        # Edges that never meet in front of their faces are joined straight.
        straight = _corner_run((0.0, 2.0), (-1.0, 0.0), (1.0, 2.0), (1.0, 0.0), 1.5, 30.0)
        self.assertTrue(all(abs(y - 2.0) < 1e-9 for _x, y in straight))

    def test_outlines_and_their_triangles(self):
        ell = [(0, 0), (4, 0), (4, 2), (2, 2), (2, 4), (0, 4)]
        self.assertTrue(_simple_outline(ell))
        self.assertFalse(_simple_outline(list(reversed(ell))))                  # clockwise
        self.assertFalse(_simple_outline([(0, 0), (4, 4), (4, 0), (0, 4)]))     # crossing itself
        triangles = _ear_triangles(ell)
        area = sum(abs((ell[b][0] - ell[a][0]) * (ell[c][1] - ell[a][1]) - (ell[b][1] - ell[a][1]) * (ell[c][0] - ell[a][0])) / 2 for a, b, c in triangles)
        self.assertAlmostEqual(12.0, area, places=9)

    def test_roadway_bridge_turning_into_a_road_end_gets_one_rounded_elbow(self):
        # A bridge arriving from the west meets the start of a road that leaves to the north.
        ports = [port('BRIDGE', (-3.0, 0.0, 5.0), (-1.0, 0.0)), port('ROAD', (0.0, 3.0, 5.0), (0.0, 1.0))]
        done, mb = build(ports)
        self.assertTrue(done)
        mesh = mb.build(hub_id='chub_t', style='BRIDGEHEAD', region_id='reg', ground_id='gnd')
        # Asphalt from mouth to mouth, the sidewalks carried round on their curb, masonry below,
        # and a parapet with its rail round the outside of the turn.
        self.assertEqual({'asphalt', 'sidewalk', 'curb', 'retaining', 'fence_metal_dark', 'marking'}, set(mesh['materials']))
        top = [v for v in mesh['vertices'] if v[2] > 4.9]
        # The outside of the turn is an arc: nothing reaches the sharp corner at (3, -3).
        self.assertGreater(min(math.dist(v[:2], (3.0, -3.0)) for v in top), 1.0)
        self.assertAlmostEqual(3.0, max(v[0] for v in top), places=2)
        self.assertAlmostEqual(-3.0, min(v[1] for v in top), places=2)
        # Roadway just above the ends it joins, sidewalks a curb higher, the wall 70 cm above that.
        heights = sorted({round(v[2], 3) for v in top})
        self.assertEqual([5.012, 5.02, 5.162, 5.862], heights[:4])

    def test_ends_in_line_are_joined_without_a_second_railing(self):
        ports = [port('BRIDGE', (-0.2, 0.0, 5.0), (-1.0, 0.0)), port('ROAD', (0.2, 0.0, 5.0), (1.0, 0.0))]
        done, mb = build(ports)
        self.assertTrue(done)
        mesh = mb.build(hub_id='chub_t', style='BRIDGEHEAD', region_id='reg', ground_id='gnd')
        self.assertEqual({'asphalt', 'sidewalk', 'curb', 'retaining', 'marking'}, set(mesh['materials']))

    def test_three_ends_and_footpaths(self):
        # Three roadway ends at one level: a fork. All of it one outline, no crossing edges.
        fork = [port('ROAD', (-4.0, 0.0, 2.0), (-1.0, 0.0)), port('ROAD', (3.0, 3.0, 2.0), (0.7071, 0.7071)), port('BRIDGE', (3.0, -3.0, 2.0), (0.7071, -0.7071))]
        done, mb = build(fork)
        self.assertTrue(done)
        self.assertIn('asphalt', set(mb.roles))
        # Footbridges meeting at an angle are paved as walkway, with a rail but no parapet wall.
        walk = [port('BRIDGE', (-2.0, 0.0, 2.0), (-1.0, 0.0), 2.0, 0.0, False), port('BRIDGE', (0.0, 2.0, 2.0), (0.0, 1.0), 2.0, 0.0, False)]
        done, mb = build(walk)
        self.assertTrue(done)
        self.assertEqual({'sidewalk', 'retaining', 'fence_metal_dark'}, set(mb.roles))
        # Ends laid over each other so that no outline comes of them are left to the plain pad.
        crossed = [port('ROAD', (0.0, 0.0, 2.0), (1.0, 0.0)), port('ROAD', (0.5, 0.0, 2.0), (-1.0, 0.0))]
        self.assertFalse(build(crossed)[0])

    def test_road_end_in_the_way_of_another_branch_is_cut_back_to_a_clean_mouth(self):
        # A road leaving north, drawn 1 m past the axis of a bridge that arrives from the west:
        # its end face lies across the bridge's way.
        road = port('ROAD', (0.0, 0.0, 5.0), (0.0, 1.0))
        bridge = port('BRIDGE', (-3.2, 1.0, 5.0), (-1.0, 0.0))
        # Back until the face has passed the bridge's far edge (1 + 3 m) and 0.6 m more for the corner.
        self.assertAlmostEqual(4.6, road_end_setback(road, [bridge]), places=6)
        # Ends in line meet end to end; a branch that is not in the way asks for nothing.
        self.assertEqual(0.0, road_end_setback(road, [port('BRIDGE', (0.0, -0.5, 5.0), (0.0, -1.0))]))
        self.assertEqual(0.0, road_end_setback(road, [port('BRIDGE', (-3.2, 9.0, 5.0), (-1.0, 0.0))]))
        # The direction recorded for drawing may be turned; the one along the branch itself decides.
        turned = {**road, 'direction': [0.0, -1.0], 'into': [0.0, 1.0]}
        self.assertAlmostEqual(4.6, road_end_setback(turned, [bridge]), places=6)

    def test_seated_road_stops_at_its_mouth(self):
        record = {'points': [[0.0, 0.0, 1.0], [20.0, 0.0, 1.0]], 'width': 4.0, 'sidewalk': 1.0, 'surface_version': 2}
        whole = road_mesh(record)
        cut = road_mesh({**record, '_trims': {'START': 5.0}})
        self.assertAlmostEqual(0.0, min(v[0] for v in whole['vertices']), places=6)
        self.assertAlmostEqual(5.0, min(v[0] for v in cut['vertices']), places=6)
        self.assertAlmostEqual(20.0, max(v[0] for v in cut['vertices']), places=6)
        self.assertEqual(set(whole['materials']), set(cut['materials']))


if __name__ == '__main__':
    unittest.main()
