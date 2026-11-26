"""A free bridge landing beside a road closes against the road's own edge."""
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))

from building_creator.application.commands.bridges import propose as bridge_propose
from building_creator.application.commands.connection_hubs import propose_sync_hub_at_point
from building_creator.application.commands.roads import propose as road_propose
from building_creator.application.services.auto_merge import solve_bridge_plan
from building_creator.core.bridge_road_joints import fillet_point, road_joint, road_joints, sample, signature
from building_creator.core.city import CityDocument
from building_creator.core.frames import point
from building_creator.generators.bridges import road_landing_height
from building_creator.generators.connection_hubs import geometry as hub_geometry
from building_creator.generators.environment import EnvironmentGenerator
from building_creator.generators.mountain import mountain


def bridge(bridge_id, points, **values):
    result = {
        'bridge_version': '1.0.0', 'bridge_id': bridge_id, 'kind': 'PEDESTRIAN', 'ground_id': 'gnd_a', 'frame_id': 'frame_a',
        'points': points, 'width': 2.0, 'sidewalk': 0.0, 'deck_height': 11.0, 'approach_length': 4.0, 'rail_height': 1.1,
    }
    result.update(values)
    return result


def scene(*bridges, sidewalk=1.0):
    # A 4 m road climbing 5 cm per metre toward +x, with 1 m sidewalks: its south edge is y = -3.
    return {
        'roads': {'road_a': {
            'ground_id': 'gnd_a', 'frame_id': 'frame_a', 'points': [[0.0, 0.0, 9.0], [40.0, 0.0, 11.0]],
            'width': 4.0, 'sidewalk': sidewalk,
        }},
        'bridges': {b['bridge_id']: b for b in bridges},
    }


class RoadJointRuleTests(unittest.TestCase):
    def test_square_footbridge_meets_the_sidewalk_edge_and_follows_the_roads_grade(self):
        foot = bridge('foot', [[20.0, -20.0, 9.0], [20.0, -3.03, 10.15]])
        joint = road_joint(scene(foot), foot, 1)
        self.assertEqual(('road_a', False, 0.0), (joint['road_id'], joint['over'], joint['raise']))
        cut, = joint['sections']
        # Worked out at both edges of the deck: 3 cm from the road's edge, closed to within 1 cm.
        self.assertEqual([-1.0, 1.0], joint['offsets'])
        for value in cut['extend']:
            self.assertAlmostEqual(0.02, value, places=6)
        # At the sidewalk's own height: offsets run west (the deck's left) and the road falls
        # 5 cm per metre that way, so the deck's end is tilted with it.
        self.assertAlmostEqual(10.15 + 0.05, cut['z'][0], places=6)
        self.assertAlmostEqual(10.15 - 0.05, cut['z'][1], places=6)
        self.assertAlmostEqual(10.15, sample(joint['offsets'], cut['z'], 0.0), places=6)
        for side in (1, -1):
            fillet = joint['fillets'][side]
            self.assertAlmostEqual(0.8, fillet['radius'], places=6)
            rim = [fillet_point(fillet, d, 0.0) for d in fillet['directions']]
            # From the deck's edge (x = 20 -/+ 1) round to the road's edge (y = -3).
            self.assertAlmostEqual(20.0 - side * 1.0, rim[0][0], places=6)
            self.assertAlmostEqual(-3.0, rim[-1][1], places=6)
            self.assertAlmostEqual(20.0 - side * 1.8, rim[-1][0], places=6)
            # The corner lies in the plane of the sidewalk beside it.
            self.assertAlmostEqual(10.15 + 0.05 * (rim[-1][0] - 20.0), rim[-1][2], places=6)
        self.assertIsNone(joint['ramp'])

    def test_vehicle_deck_covers_the_sidewalk_and_ramps_into_the_gutter(self):
        car = bridge('car', [[20.0, -30.0, 9.0], [20.0, -3.03, 10.15]], kind='VEHICLE', bridge_version='1.1.0', width=6.0, sidewalk=1.0)
        joint = road_joint(scene(car), car, 1)
        self.assertTrue(joint['over'])
        edge, lane = joint['sections']
        # First the sidewalk's outer edge, then on over it to the carriageway, just above the sidewalk.
        self.assertEqual([-4.0, -3.0, 3.0, 4.0], joint['offsets'])
        for value in edge['extend']:
            self.assertAlmostEqual(0.03, value, places=6)
        for value in lane['extend']:
            self.assertAlmostEqual(1.02, value, places=6)
        self.assertAlmostEqual(10.162, sample(joint['offsets'], edge['z'], 0.0), places=6)
        self.assertAlmostEqual(10.162, sample(joint['offsets'], lane['z'], 0.0), places=6)
        # Its own sidewalks flatten into the road's sidewalk.
        self.assertEqual(0.0, joint['raise'])
        high = sorted(v[2] for v in joint['ramp'])
        self.assertAlmostEqual(10.01 - 0.05 * 3.0, high[0], places=6)
        self.assertAlmostEqual(10.162 + 0.05 * 3.0, high[-1], places=6)
        # From the deck's end at the carriageway edge (y = -2), 45 cm into the lane.
        self.assertAlmostEqual(-1.55, max(v[1] for v in joint['ramp']), places=6)
        self.assertAlmostEqual(1.5, joint['fillets'][1]['radius'], places=6)

    def test_road_without_a_sidewalk_is_met_at_its_own_level_and_keeps_the_bridges_sidewalks(self):
        car = bridge('car', [[20.0, -30.0, 9.0], [20.0, -2.03, 10.0]], kind='VEHICLE', bridge_version='1.1.0', width=6.0, sidewalk=1.0)
        joint = road_joint(scene(car, sidewalk=0.0), car, 1)
        self.assertEqual((False, 0.15), (joint['over'], joint['raise']))
        self.assertAlmostEqual(10.0, sample(joint['offsets'], joint['sections'][0]['z'], 0.0), places=6)
        self.assertIsNone(joint['ramp'])

    def test_deck_arriving_at_an_angle_is_cut_along_the_road(self):
        # 45 degrees: the square toe stops with one corner on the edge, its centre 1/sqrt(2) + 3 cm short.
        root_half = math.sqrt(0.5)
        end = [20.0, -(3.0 + root_half + 0.03), 10.15]
        start = [end[0] - 16.0 * root_half, end[1] - 16.0 * root_half, 9.0]
        foot = bridge('foot', [start, end])
        joint = road_joint(scene(foot), foot, 1)
        cut, = joint['sections']
        self.assertAlmostEqual((root_half + 0.03) / root_half - 0.01, sample(joint['offsets'], cut['extend'], 0.0), places=6)
        # One metre across the deck is one metre further (or nearer) along it.
        self.assertAlmostEqual(2.0, abs(cut['extend'][-1] - cut['extend'][0]), places=6)
        # One corner is sharp and gets a long, tight curve; the other is blunt.
        radii = sorted(joint['fillets'][side]['radius'] for side in (1, -1))
        self.assertAlmostEqual(1.2 * math.tan(math.radians(22.5)), radii[0], places=6)
        self.assertAlmostEqual(0.8, radii[1], places=6)

    def test_deck_end_follows_a_road_that_bends_inside_the_mouth(self):
        # The road turns 10 degrees at x = 20, right where an 8 m wide deck meets it.
        bend = math.radians(10)
        data = scene(sidewalk=0.0)
        data['roads']['road_a']['points'] = [[0.0, 0.0, 10.0], [20.0, 0.0, 10.0], [20.0 + 20.0 * math.cos(bend), 20.0 * math.sin(bend), 10.0]]
        car = bridge('car', [[20.5, -30.0, 9.0], [20.5, -2.03, 10.0]], kind='VEHICLE', bridge_version='1.1.0', width=6.0, sidewalk=1.0)
        joint = road_joint(data, car, 1)
        # One more offset than the deck's own four: the bend of the road's edge, half a metre
        # east of the corner of the centre line (offsets run west, so just right of the middle).
        self.assertEqual(5, len(joint['offsets']))
        kink = next(o for o in joint['offsets'] if abs(abs(o) - 3.0) > 1e-6 and abs(abs(o) - 4.0) > 1e-6)
        self.assertAlmostEqual(-(20.0 + 2.0 * math.tan(bend / 2) - 20.5), kink, places=6)
        cut, = joint['sections']
        # West of the bend the edge is y = -2; east of it the edge climbs with the road.
        self.assertAlmostEqual(0.02, cut['extend'][-1], places=6)
        self.assertAlmostEqual(0.02, sample(joint['offsets'], cut['extend'], kink), places=6)
        self.assertGreater(cut['extend'][0], 0.5)

    def test_deck_end_lies_on_the_road_as_it_is_laid_through_a_junction(self):
        # A crossing at x = 30 holds the road level at 10.6 from x = 27 to 33, so west of it the
        # road climbs 1.6 m in 27 m: higher than the straight line between its recorded ends.
        data = scene()
        data['roads']['road_a'].update(point_ids=['rdpt_a0', 'rdpt_a1'], segment_ids=['rdseg_a0'])
        data['roads']['road_b'] = {
            'ground_id': 'gnd_a', 'frame_id': 'frame_a', 'points': [[30.0, -20.0, 10.6], [30.0, 20.0, 10.6]], 'width': 4.0, 'sidewalk': 1.0,
            'point_ids': ['rdpt_b0', 'rdpt_b1'], 'segment_ids': ['rdseg_b0'],
        }
        data['road_junctions'] = {'rjct_x': {'kind': 'CROSS', 'center': [30.0, 0.0, 10.6], 'members': [
            {'road_id': 'road_a', 'segment_id': 'rdseg_a0'}, {'road_id': 'road_b', 'segment_id': 'rdseg_b0'}]}}
        grade = 1.6 / 27.0
        # A landing recorded at the straight-line height (10.15) and one at the laid height both join.
        for height in (10.15, 9.0 + 20.0 * grade + 0.15):
            foot = bridge('foot', [[20.0, -20.0, 9.0], [20.0, -3.03, height]])
            self.assertAlmostEqual(9.0 + 20.0 * grade + 0.15, road_landing_height(data, foot, foot['points'][1]), places=6)
            self.assertAlmostEqual(10.15, road_landing_height(data, foot, foot['points'][1], laid=False), places=6)
            cut, = road_joint(data, foot, 1)['sections']
            # Offsets run west: the deck's right edge is at x = 21, its left at x = 19.
            self.assertAlmostEqual(9.0 + 21.0 * grade + 0.15, cut['z'][0], places=6)
            self.assertAlmostEqual(9.0 + 19.0 * grade + 0.15, cut['z'][1], places=6)
        # The rounded corner slopes with the laid road too.
        fillet = road_joint(data, bridge('foot', [[20.0, -20.0, 9.0], [20.0, -3.03, 10.15]]), 1)['fillets'][1]
        rim = fillet_point(fillet, fillet['directions'][-1], 0.0)
        self.assertAlmostEqual(9.0 + rim[0] * grade + 0.15, rim[2], places=6)
        # A vehicle deck's ramp ends in the gutter of the laid road.
        car = bridge('car', [[20.0, -30.0, 9.0], [20.0, -3.03, 10.15]], kind='VEHICLE', bridge_version='1.1.0', width=6.0, sidewalk=1.0)
        low = min(road_joint(data, car, 1)['ramp'], key=lambda v: v[2])
        self.assertAlmostEqual(9.0 + low[0] * grade + 0.01, low[2], places=6)

    def test_rounded_corner_runs_on_past_a_junction_where_the_road_keeps_its_grade(self):
        # A level road through two crossings: laid in stretches that end at x = 27, yet all one line.
        data = scene()
        data['roads']['road_a'].update(points=[[0.0, 0.0, 10.0], [40.0, 0.0, 10.0]], point_ids=['rdpt_a0', 'rdpt_a1'], segment_ids=['rdseg_a0'])
        data['road_junctions'] = {}
        for name, x in (('b', 30.0), ('c', 10.0)):
            data['roads']['road_' + name] = {
                'ground_id': 'gnd_a', 'frame_id': 'frame_a', 'points': [[x, -20.0, 10.0], [x, 20.0, 10.0]], 'width': 4.0, 'sidewalk': 1.0,
                'point_ids': ['rdpt_%s0' % name, 'rdpt_%s1' % name], 'segment_ids': ['rdseg_%s0' % name],
            }
            data['road_junctions']['rjct_' + name] = {'kind': 'CROSS', 'center': [x, 0.0, 10.0], 'members': [
                {'road_id': 'road_a', 'segment_id': 'rdseg_a0'}, {'road_id': 'road_' + name, 'segment_id': 'rdseg_%s0' % name}]}
        foot = bridge('foot', [[25.8, -20.0, 9.0], [25.8, -3.03, 10.15]])
        # Its east corner starts at x = 26.8 and reaches x = 27.6.
        self.assertEqual((None, (0.8, 0.8)), signature({**data, 'bridges': {'foot': foot}}, foot))

    def test_bridge_landing_across_the_road_takes_no_room_from_a_corner(self):
        first = bridge('first', [[20.0, -20.0, 9.0], [20.0, -3.03, 10.15]])
        # Straight across the road: its line, run on, passes right over the first one's corners.
        other = bridge('other', [[20.0, 20.0, 9.0], [20.0, 3.03, 10.15]])
        self.assertEqual((None, (0.8, 0.8)), signature(scene(first, other), first))
        self.assertEqual((None, (0.8, 0.8)), signature(scene(first, other), other))

    def test_no_joint_where_the_landing_does_not_stand_at_the_roads_edge(self):
        base = [[20.0, -20.0, 9.0], [20.0, -3.03, 10.15]]
        self.assertIsNone(road_joint(scene(), bridge('b', [base[0], [20.0, -3.03, 9.9]]), 1))        # not at the sidewalk's height
        self.assertIsNone(road_joint(scene(), bridge('b', [base[0], [20.0, -4.0, 10.15]]), 1))       # a metre short of the edge
        self.assertIsNone(road_joint(scene(), bridge('b', [[-10.0, -9.0, 9.0], [20.0, -3.6, 10.15]]), 1))  # under 30 degrees
        self.assertIsNone(road_joint(scene(), bridge('b', [[39.5, -20.0, 9.0], [39.5, -3.03, 11.125]]), 1))  # runs past the road's end
        self.assertIsNone(road_joint(scene(), bridge('b', base, kind='ROAD'), 1))
        self.assertIsNone(road_joint(scene(), bridge('b', base), 0))                                 # the other landing is in the open

    def test_neighbour_at_the_same_curb_takes_the_room_of_a_rounded_corner(self):
        first = bridge('first', [[20.0, -20.0, 9.0], [20.0, -3.03, 10.15]])
        alone = scene(first)
        self.assertEqual((None, (0.8, 0.8)), signature(alone, first))
        second = bridge('second', [[22.4, -20.0, 9.0], [22.4, -3.03, 10.27]])
        both = scene(first, second)
        # 40 cm between the two decks: no corner on the facing sides, a full one on the others.
        self.assertEqual((None, (0.8, None)), signature(both, first))
        self.assertEqual((None, (None, 0.8)), signature(both, second))
        self.assertEqual([None, None], [j if j is None else 1 for j in road_joints(scene(), bridge('b', [[20.0, -20.0, 9.0], [20.0, -12.0, 9.0]]))])


class RoadJointSceneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = mountain(size=128.0, seed=42, expression='ANIME')
        plain = env.edited(lambda d: d.update(vegetation={}))
        cls.city = CityDocument().edited(lambda d: d.update(version='1.2.0'))
        cls.rid = next(iter(plain.data['regions']))
        cls.frame = plain.data['frames'][plain.data['regions'][cls.rid]['frame_id']]
        road = road_propose(plain, cls.city, '', cls.rid, 'CREATE', position=[-44.0, -38.0, 0.56], end_position=[10.0, -38.0, 0.56], width=4.0, sidewalk=1.0)
        assert not road['blocked'], road['report']['reasons']
        cls.with_road = road['environment']
        cls.plain = plain

    def place(self, env, a, b, **options):
        plan = solve_bridge_plan(env, self.rid, a, b, city=self.city, **options)
        local = [point(self.frame, p, inverse=True) for p in (plan['world_start'], plan['world_end'])]
        result = bridge_propose(
            env, self.city, self.rid, 'CREATE', kind=plan['kind'], points=local, water_ids=plan['water_ids'], width=plan['width'],
            sidewalk=plan['sidewalk'], deck_thickness=plan['deck_thickness'], deck_height=plan['deck_height'] - self.frame['origin'][2],
            approach_length=plan['approach_length'], pier_spacing=plan['pier_spacing'], pier_size=plan['pier_size'], rail_height=1.1,
            water_clearance=0.5, wave_allowance=0.2, channel_clearance=plan['channel_clearance'], foundation_embed=0.75,
        )
        self.assertFalse(result['blocked'], result['report']['reasons'])
        return plan, result

    @staticmethod
    def parts(plan, bridge_id):
        return {
            e.payload['geometry']['bridge_role'] + ':' + e.component['semantic'].rsplit(':', 1)[1]: e.payload['geometry']
            for e in plan.components
            if e.payload['geometry'].get('bridge_id') == bridge_id
        }

    def test_footbridge_deck_and_rails_reach_the_sidewalk_with_rounded_corners(self):
        _plan, result = self.place(self.with_road, (-20.0, -41.4, 0.5), (-20.0, -56.0, 0.5), preferred_width=2.0)
        bridge_id = next(iter(result['environment'].data['bridges']))
        parts = self.parts(EnvironmentGenerator().generate(result['environment']), bridge_id)
        deck = next(g for key, g in parts.items() if key.startswith('DECK'))
        # The deck stops 1 cm short of the sidewalk's outer edge (y = -41) at the sidewalk's height;
        # only the paved corners touch the edge itself.
        north = sorted({round(v[1], 4) for v in deck['vertices'] if v[1] > -41.5})
        self.assertEqual([-41.01, -41.0], north[-2:])
        # A paved corner on each side reaches 0.8 m along the road's edge.
        self.assertIn('sidewalk', deck['materials'])
        self.assertAlmostEqual(-21.8, min(v[0] for v in deck['vertices']), places=4)
        self.assertAlmostEqual(-18.2, max(v[0] for v in deck['vertices']), places=4)
        self.assertAlmostEqual(0.71, max(v[2] for v in deck['vertices'] if v[1] > -41.05), places=2)
        for rail in (g for key, g in parts.items() if key.startswith('RAIL')):
            # The rail turns out along the corner to the road's edge instead of stopping at the toe.
            self.assertGreater(max(abs(v[0] + 20.0) for v in rail['vertices']), 1.6)
            self.assertGreater(max(v[1] for v in rail['vertices']), -41.2)

    def test_vehicle_deck_runs_over_the_sidewalk_to_the_carriageway(self):
        plan, result = self.place(self.with_road, (-30.0, -41.4, 0.5), (-30.0, -62.0, 0.5), preferred_width=6.0, kind='VEHICLE', sidewalk=1.0)
        env = result['environment']
        bridge_id = next(iter(env.data['bridges']))
        parts = self.parts(EnvironmentGenerator().generate(env), bridge_id)
        deck = next(g for key, g in parts.items() if key.startswith('DECK'))
        # Carriageway edge at y = -40; the deck ends 1 cm short of it, a sidewalk's height up.
        self.assertAlmostEqual(-40.01, max(v[1] for v in deck['vertices']), places=4)
        end = [v for v in deck['vertices'] if abs(v[1] + 40.01) < 1e-4]
        self.assertAlmostEqual(0.722, max(v[2] for v in end), places=4)
        # The hub builds the ramp into the gutter and the masonry underneath, nothing above the deck.
        hub = propose_sync_hub_at_point(env, self.city, self.rid, plan['hub_anchors'][0])
        port = next(p for p in hub['hub']['ports'] if p['target_kind'] == 'BRIDGE')
        self.assertEqual({'supports', 'ramp'}, set(port['joint']))
        mesh = hub_geometry(hub['environment'].data, hub['hub'])
        self.assertEqual({'asphalt', 'retaining'}, set(mesh['materials']))
        self.assertAlmostEqual(-39.55, max(v[1] for v in mesh['vertices']), places=4)

    def test_deck_running_on_to_a_bent_road_is_made_of_flat_faces_and_carries_its_centre_line(self):
        # A road without sidewalks that turns 8 degrees where an 8 m wide roadway arrives askew.
        road = road_propose(
            self.plain, self.city, '', self.rid, 'CREATE', position=[-44.0, -38.0, 0.56], via_points=[[-20.0, -38.0, 0.56]],
            end_position=[10.0, -34.0, 0.56], width=4.0, sidewalk=0.0)
        self.assertFalse(road['blocked'], road['report']['reasons'])
        _plan, result = self.place(road['environment'], (-20.5, -40.4, 0.5), (-12.0, -60.0, 0.5), preferred_width=6.0, kind='VEHICLE', sidewalk=0.0)
        env = result['environment']
        bridge_id = next(iter(env.data['bridges']))
        record = env.data['bridges'][bridge_id]
        joint = next(j for j in road_joints(env.data, record) if j)
        self.assertGreater(len(joint['offsets']), 2)                     # the bend lies inside the mouth
        deck = next(g for key, g in self.parts(EnvironmentGenerator().generate(env), bridge_id).items() if key.startswith('DECK'))
        vertices, roles = deck['vertices'], [deck['materials'][i] for i in deck['face_materials']]
        # No sidewalk on either: the rounded corners are asphalt like the roadway.
        self.assertNotIn('sidewalk', deck['materials'])

        def normal(face):
            points = [vertices[i] for i in face]
            return [sum((a[(k + 1) % 3] - b[(k + 1) % 3]) * (a[(k + 2) % 3] + b[(k + 2) % 3]) for a, b in zip(points, points[1:] + points[:1])) for k in range(3)]

        tops = []
        for face, role in zip(deck['faces'], roles):
            direction = normal(face)
            size = math.sqrt(sum(c * c for c in direction))
            self.assertGreater(size, 1e-9)
            direction = [c / size for c in direction]
            origin = vertices[face[0]]
            # Every face is flat: a twisted or bent one would be cut up by whoever draws it.
            for index in face:
                self.assertLess(abs(sum((vertices[index][k] - origin[k]) * direction[k] for k in range(3))), 1e-6, role)
            # Nothing but the roadway faces up: the deck's end faces stand upright.
            if direction[2] > 0.5:
                self.assertIn(role, ('asphalt', 'marking'))
                if role == 'asphalt':
                    tops.extend([face[0], face[i], face[i + 1]] for i in range(1, len(face) - 1))

        def surface(x, y):
            best = None
            for ids in tops:
                a, b, c = (vertices[i] for i in ids)
                den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
                if abs(den) < 1e-12:
                    continue
                u = ((b[1] - c[1]) * (x - c[0]) + (c[0] - b[0]) * (y - c[1])) / den
                v = ((c[1] - a[1]) * (x - c[0]) + (a[0] - c[0]) * (y - c[1])) / den
                if min(u, v, 1 - u - v) >= -1e-9:
                    z = u * a[2] + v * b[2] + (1 - u - v) * c[2]
                    best = z if best is None else max(best, z)
            return best

        # The centre line lies 8 mm above the roadway all the way, the twisted approach included.
        marks = [vertices[i] for face, role in zip(deck['faces'], roles) if role == 'marking' for i in face]
        self.assertTrue(marks)
        for x, y, z in marks:
            self.assertAlmostEqual(0.008, z - surface(x, y), delta=0.004)

    def test_neighbour_landing_at_the_same_curb_is_part_of_the_change(self):
        _first, placed = self.place(self.with_road, (-20.0, -41.4, 0.5), (-20.0, -56.0, 0.5), preferred_width=2.0)
        env = placed['environment']
        first_id = next(iter(env.data['bridges']))
        _second, both = self.place(env, (-20.0, -41.4, 0.5), (-8.0, -56.0, 0.5), preferred_width=2.0)
        # The first bridge gives up part of its rounded corner to the newcomer.
        self.assertIn(first_id, both['report']['affected_bridge_ids'])
        self.assertNotEqual(signature(env.data, env.data['bridges'][first_id]), signature(both['environment'].data, both['environment'].data['bridges'][first_id]))


if __name__ == '__main__':
    unittest.main()
