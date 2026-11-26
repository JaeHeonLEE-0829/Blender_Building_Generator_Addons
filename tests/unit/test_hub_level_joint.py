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

    def test_nothing_stands_across_a_mouth_and_heights_follow_the_ground_covered(self):
        # The road's mouth stands 40 cm above the bridge's end, 4.6 m away.
        ports = [port('BRIDGE', (0.0, 0.0, 5.0), (-1.0, 0.0), 6.0, 1.0), port('ROAD', (0.0, 4.6, 5.4), (0.0, 1.0), 6.0, 1.0)]
        done, mb = build(ports)
        self.assertTrue(done)
        roles = mb.roles
        # Masonry across a mouth stops at the roadway between the curbs: no step across the lanes.
        for face, role in zip(mb.faces, roles):
            if role != 'retaining':
                continue
            points = [mb.vertices[i] for i in face]
            on_road_mouth = all(abs(v[1] - 4.8) < 1e-6 and abs(v[0]) <= 3.0 + 1e-6 for v in points)
            on_bridge_mouth = all(abs(v[0] + 0.2) < 1e-6 and abs(v[1]) <= 3.0 + 1e-6 for v in points)
            if on_road_mouth:
                self.assertLessEqual(max(v[2] for v in points), 5.4 + 0.012 + 1e-6)
            if on_bridge_mouth:
                self.assertLessEqual(max(v[2] for v in points), 5.0 + 0.012 + 1e-6)
        asphalt = [[mb.vertices[i] for i in face] for face, role in zip(mb.faces, roles) if role == 'asphalt']
        # One height per point of the roadway: no step where an arc starts on a mouth's corner.
        seen = {}
        for triangle in asphalt:
            for x, y, z in triangle:
                self.assertAlmostEqual(seen.setdefault((round(x, 4), round(y, 4)), z), z, places=4)

        def under(x, y):
            for a, b, c in asphalt:
                den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
                if abs(den) < 1e-12:
                    continue
                u = ((b[1] - c[1]) * (x - c[0]) + (c[0] - b[0]) * (y - c[1])) / den
                v = ((c[1] - a[1]) * (x - c[0]) + (a[0] - c[0]) * (y - c[1])) / den
                if min(u, v, 1 - u - v) >= -1e-6:
                    return u * a[2] + v * b[2] + (1 - u - v) * c[2]
            return None

        # The centre line lies on the roadway all the way up, not on a line of its own.
        marks = [mb.vertices[i] for face, role in zip(mb.faces, roles) if role == 'marking' for i in face]
        self.assertTrue(marks)
        for x, y, z in marks:
            ground = under(x, y)
            if ground is not None:
                self.assertAlmostEqual(0.008, z - ground, delta=0.02)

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
