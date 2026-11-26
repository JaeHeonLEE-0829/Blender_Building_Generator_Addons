"""Bridge-to-bridge deck joints, freely placed vehicle bridges, and joints that only exist where two things meet."""
import math
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))

from building_creator.application.commands.bridges import propose as bridge_propose
from building_creator.application.commands.connection_hubs import (
    propose_remove_entity,
    propose_sync_hub_at_point,
    prune_lonely_hubs,
    refresh_hub_ports,
)
from building_creator.application.commands.roads import propose as road_propose
from building_creator.application.services.auto_merge import (
    build_snap_cache,
    preview_hover_snap,
    solve_bridge_conversion,
    solve_bridge_plan,
)
from building_creator.core.bridges import deck_joint, deck_joints, deck_openings, validate_record
from building_creator.core.city import CityDocument
from building_creator.core.connection_hubs import detect_occupied_connections, discover_ports_around
from building_creator.core.frames import point
from building_creator.generators.connection_hubs import geometry as hub_geometry
from building_creator.generators.environment import EnvironmentGenerator
from building_creator.generators.mountain import mountain


def record(bridge_id, points, **values):
    result = {
        'bridge_version': '1.0.0', 'bridge_id': bridge_id, 'kind': 'PEDESTRIAN', 'ground_id': 'gnd_a', 'frame_id': 'frame_a',
        'points': points, 'width': 2.0, 'sidewalk': 0.0, 'deck_height': 8.0, 'approach_length': 5.0, 'rail_height': 1.1,
    }
    result.update(values)
    return result


HOST = record('host', [[0.0, 0.0, 7.0], [40.0, 0.0, 7.0]])


class DeckJointRuleTests(unittest.TestCase):
    def test_square_landing_at_the_deck_edge_and_height_is_a_joint(self):
        guest = record('guest', [[20.0, -20.0, 1.0], [20.0, -1.03, 8.0]])
        joint = deck_joint(guest, 1, HOST)
        self.assertEqual(('host', -1), (joint['bridge_id'], joint['side']))
        self.assertAlmostEqual(19.0, joint['start'], places=6)
        self.assertAlmostEqual(21.0, joint['end'], places=6)
        # 3 cm to the edge, closed to within 1 cm; a square arrival needs no skew.
        self.assertAlmostEqual(0.02, joint['extend'], places=6)
        self.assertAlmostEqual(0.0, joint['skew'], places=6)
        self.assertEqual([None, joint], deck_joints({'bridges': {'host': HOST, 'guest': guest}}, guest))
        self.assertEqual([(-1, joint['start'], joint['end'])], deck_openings({'bridges': {'host': HOST, 'guest': guest}}, HOST))

    def test_start_landing_and_the_far_side_of_the_host_are_joined_the_same_way(self):
        guest = record('guest', [[12.0, 1.0, 8.0], [12.0, 18.0, 1.0]])
        joint = deck_joint(guest, 0, HOST)
        self.assertEqual(1, joint['side'])
        # The toe is exactly on the edge; the deck starts 1 cm clear of the host's side face.
        self.assertAlmostEqual(0.01, joint['extend'], places=6)
        self.assertAlmostEqual(11.0, joint['start'], places=6)

    def test_skewed_landing_runs_on_to_the_edge_and_needs_a_wider_opening(self):
        # Arriving at 45 degrees, the square toe stops when its near corner reaches the edge.
        root_half = math.sqrt(0.5)
        toe_gap = 1.0 * root_half + 0.03
        end = [20.0, -(1.0 + toe_gap), 8.0]
        start = [end[0] - 14.0 * root_half, end[1] - 14.0 * root_half, 1.0]
        joint = deck_joint(record('guest', [start, end]), 1, HOST)
        self.assertAlmostEqual(toe_gap / root_half - 0.01, joint['extend'], places=6)
        self.assertAlmostEqual(1.0, abs(joint['skew']), places=6)
        self.assertAlmostEqual(2.0 * math.sqrt(2.0), joint['end'] - joint['start'], places=6)

    def test_no_joint_off_the_level_deck_or_at_another_height_or_too_shallow(self):
        self.assertIsNone(deck_joint(record('guest', [[20.0, -20.0, 1.0], [20.0, -1.03, 7.9]]), 1, HOST))
        # On the host's sloping approach, and too close to where it begins.
        self.assertIsNone(deck_joint(record('guest', [[3.0, -20.0, 1.0], [3.0, -1.03, 8.0]]), 1, HOST))
        self.assertIsNone(deck_joint(record('guest', [[6.2, -20.0, 1.0], [6.2, -1.03, 8.0]]), 1, HOST))
        # Short of the edge: the toe stands on the ground beside the host.
        self.assertIsNone(deck_joint(record('guest', [[20.0, -20.0, 1.0], [20.0, -1.5, 8.0]]), 1, HOST))
        # Under 30 degrees to the host's axis.
        self.assertIsNone(deck_joint(record('guest', [[0.0, -6.5, 1.0], [20.0, -1.9, 8.0]]), 1, HOST))
        # A bound road bridge has no free landings; other grounds never join.
        self.assertIsNone(deck_joint(record('guest', [[20.0, -20.0, 1.0], [20.0, -1.03, 8.0]], kind='ROAD'), 1, HOST))
        self.assertIsNone(deck_joint(record('guest', [[20.0, -20.0, 1.0], [20.0, -1.03, 8.0]], ground_id='gnd_b'), 1, HOST))

    def test_landing_on_a_deck_with_sidewalks_meets_the_sidewalk_top(self):
        host = record('host', [[0.0, 0.0, 7.0], [40.0, 0.0, 7.0]], kind='VEHICLE', bridge_version='1.1.0', width=6.0, sidewalk=1.0)
        self.assertIsNotNone(deck_joint(record('guest', [[20.0, -20.0, 1.0], [20.0, -4.03, 8.15]]), 1, host))
        self.assertIsNone(deck_joint(record('guest', [[20.0, -20.0, 1.0], [20.0, -4.03, 8.0]]), 1, host))


class PlainScene(unittest.TestCase):
    """The flat plain south of the mountain pass (ground z = 0.5)."""

    @classmethod
    def setUpClass(cls):
        env = mountain(size=128.0, seed=42, expression='ANIME')
        cls.plain = env.edited(lambda d: d.update(vegetation={}))
        cls.city = CityDocument().edited(lambda d: d.update(version='1.2.0'))
        cls.rid = next(iter(cls.plain.data['regions']))
        cls.frame = cls.plain.data['frames'][cls.plain.data['regions'][cls.rid]['frame_id']]
        road = road_propose(
            cls.plain, cls.city, '', cls.rid, 'CREATE', position=[-44.0, -38.0, 0.56], end_position=[10.0, -38.0, 0.56],
            width=4.0, sidewalk=1.0,
        )
        assert not road['blocked'], road['report']['reasons']
        cls.with_road = road['environment']
        cls.host_plan = solve_bridge_plan(cls.plain, cls.rid, (-40.0, -48.0, 0.5), (-12.0, -48.0, 0.5), preferred_width=2.0, city=cls.city)
        cls.with_host = cls.commit(cls.plain, cls.host_plan)['environment']
        cls.host = next(iter(cls.with_host.data['bridges'].values()))

    @classmethod
    def commit(cls, env, plan):
        local = [point(cls.frame, p, inverse=True) for p in (plan['world_start'], plan['world_end'])]
        return bridge_propose(
            env, cls.city, cls.rid, 'CREATE', kind=plan['kind'], points=local, water_ids=plan['water_ids'], width=plan['width'],
            sidewalk=plan['sidewalk'], deck_thickness=plan['deck_thickness'], deck_height=plan['deck_height'] - cls.frame['origin'][2],
            approach_length=plan['approach_length'], pier_spacing=plan['pier_spacing'], pier_size=plan['pier_size'], rail_height=1.1,
            water_clearance=0.5, wave_allowance=0.2, channel_clearance=plan['channel_clearance'], foundation_embed=0.75,
        )

    def solve(self, env, a, b, **options):
        return solve_bridge_plan(env, self.rid, a, b, city=self.city, **options)

    @staticmethod
    def parts(plan, bridge_id):
        return {
            e.payload['geometry']['bridge_role'] + ':' + e.component['semantic'].rsplit(':', 1)[1]: e
            for e in plan.components
            if e.payload['geometry'].get('bridge_id') == bridge_id
        }


class DeckJointSceneTests(PlainScene):
    def test_click_on_another_bridges_deck_joins_it_at_deck_height(self):
        top = self.host['deck_height']
        plan = self.solve(self.with_host, (-26.0, -62.0, 0.5), (-26.0, -48.2, top), preferred_width=2.0)
        self.assertEqual((False, True), plan['deck_joined'])
        self.assertAlmostEqual(top, plan['world_end'][2], places=5)
        self.assertAlmostEqual(top, plan['deck_height'], places=5)
        # The toe stops at the host's edge, not under it, and asks for no hub in mid-air.
        self.assertAlmostEqual(-49.0, plan['world_end'][1], delta=0.08)
        self.assertEqual([], plan['hub_anchors'])

        result = self.commit(self.with_host, plan)
        self.assertFalse(result['blocked'], result['report']['reasons'])
        # The host's rail is cut open, so the host is part of this change.
        self.assertIn(self.host['bridge_id'], result['report']['affected_bridge_ids'])
        data = result['environment'].data
        guest = next(b for b in data['bridges'].values() if b['bridge_id'] != self.host['bridge_id'])
        self.assertEqual([(-1, 13.0, 15.0)], [(s, round(a, 3), round(b, 3)) for s, a, b in deck_openings(data, data['bridges'][self.host['bridge_id']])])

        before = self.parts(EnvironmentGenerator().generate(self.with_host), self.host['bridge_id'])
        after_plan = EnvironmentGenerator().generate(result['environment'])
        after = self.parts(after_plan, self.host['bridge_id'])
        changed = sorted(key.split(':')[0] for key in after if after[key].hash != before[key].hash)
        self.assertEqual(['RAIL'], changed)
        opened = next(e for key, e in after.items() if key.startswith('RAIL') and e.hash != before[key].hash).payload['geometry']
        # Nothing of the host's rail is left across the 2 m mouth (x from -27 to -25 on its south side).
        self.assertEqual([], [v for v in opened['vertices'] if -26.9 < v[0] < -25.1])
        self.assertTrue(any(abs(v[0] + 27.05) < 0.1 for v in opened['vertices']))
        self.assertTrue(any(abs(v[0] + 24.95) < 0.1 for v in opened['vertices']))
        # The guest's deck closes against the host's side face, 1 cm short of it.
        deck = next(e for key, e in self.parts(after_plan, guest['bridge_id']).items() if key.startswith('DECK')).payload['geometry']
        self.assertAlmostEqual(-49.01, max(v[1] for v in deck['vertices']), places=4)

    def test_skewed_arrival_is_closed_against_the_host_edge(self):
        top = self.host['deck_height']
        plan = self.solve(self.with_host, (-36.0, -60.0, 0.5), (-30.0, -47.8, top + 0.9), preferred_width=2.0)
        self.assertEqual((False, True), plan['deck_joined'])
        result = self.commit(self.with_host, plan)
        self.assertFalse(result['blocked'], result['report']['reasons'])
        data = result['environment'].data
        guest = next(b for b in data['bridges'].values() if b['bridge_id'] != self.host['bridge_id'])
        joint = deck_joints(data, guest)[1]
        self.assertGreater(abs(joint['skew']), 0.3)
        deck = next(
            e for key, e in self.parts(EnvironmentGenerator().generate(result['environment']), guest['bridge_id']).items() if key.startswith('DECK')
        ).payload['geometry']
        # Both corners of the skewed end lie on the line 1 cm outside the host's edge (y = -49).
        end = sorted(deck['vertices'], key=lambda v: -v[1])[:4]
        for vertex in end:
            self.assertAlmostEqual(-49.0, vertex[1], delta=0.03)
        self.assertGreater(max(v[0] for v in end) - min(v[0] for v in end), 2.0)

    def test_a_landing_may_start_on_a_deck_and_a_click_under_it_stays_on_the_ground(self):
        top = self.host['deck_height']
        down = self.solve(self.with_host, (-20.0, -48.0, top), (-20.0, -34.0, 0.5), preferred_width=2.0)
        self.assertEqual((True, False), down['deck_joined'])
        self.assertFalse(self.commit(self.with_host, down)['blocked'])
        under = self.solve(self.with_host, (-26.0, -62.0, 0.5), (-26.0, -48.2, 0.5), preferred_width=2.0)
        self.assertEqual((False, False), under['deck_joined'])
        self.assertAlmostEqual(0.5, under['world_end'][2], places=3)
        # Too shallow an approach cannot close against the edge; it lands beside the host.
        shallow = self.solve(self.with_host, (-45.0, -52.5, 0.5), (-26.0, -48.0, top), preferred_width=2.0)
        self.assertEqual((False, False), shallow['deck_joined'])

    def test_landing_from_a_higher_road_runs_level_into_the_deck(self):
        # A road on a 2.5 m embankment; the host's deck is 2 m lower than its sidewalk.
        road = road_propose(
            self.plain, self.city, '', self.rid, 'CREATE', position=[-44.0, -38.0, 3.0], end_position=[10.0, -38.0, 3.0],
            width=4.0, sidewalk=1.0,
        )
        self.assertFalse(road['blocked'], road['report']['reasons'])
        host_plan = self.solve(road['environment'], (-40.0, -52.0, 0.5), (-12.0, -52.0, 0.5), preferred_width=2.0)
        env = self.commit(road['environment'], host_plan)['environment']
        plan = self.solve(env, (-26.0, -41.4, 0.5), (-26.0, -51.8, host_plan['deck_height']), preferred_width=2.0)
        self.assertEqual((False, True), plan['deck_joined'])
        self.assertAlmostEqual(3.15, plan['world_start'][2], places=4)
        # The deck is the host's height all the way: the approach comes down from the road
        # instead of the deck humping over the road and dropping onto the host.
        self.assertAlmostEqual(host_plan['deck_height'], plan['deck_height'], places=5)
        self.assertAlmostEqual(host_plan['deck_height'], plan['world_end'][2], places=5)
        self.assertLessEqual((3.15 - plan['deck_height']) / plan['approach_length'], 0.96)
        self.assertFalse(self.commit(env, plan)['blocked'])

    def test_host_stays_while_a_bridge_stands_on_it_and_closes_its_rail_when_that_bridge_goes(self):
        top = self.host['deck_height']
        joined = self.commit(self.with_host, self.solve(self.with_host, (-26.0, -62.0, 0.5), (-26.0, -48.2, top), preferred_width=2.0))
        env = joined['environment']
        guest = next(b for b in env.data['bridges'].values() if b['bridge_id'] != self.host['bridge_id'])
        with self.assertRaisesRegex(ValueError, '이어진 다른 다리'):
            propose_remove_entity(env, self.city, 'BRIDGE', self.host['bridge_id'])
        refused = bridge_propose(env, self.city, self.rid, 'REMOVE', bridge_id=self.host['bridge_id'])
        self.assertTrue(refused['blocked'])
        self.assertIn('이어진 다른 다리', refused['report']['reasons'][0])
        # Moving the host away from under the guest is refused the same way.
        moved = bridge_propose(
            env, self.city, self.rid, 'EDIT', bridge_id=self.host['bridge_id'], reset=True,
            points=[[-40.0, -46.0, 0.5], [-12.0, -46.0, 0.5]],
        )
        self.assertTrue(moved['blocked'])
        self.assertIn('떨어집니다', moved['report']['reasons'][0])

        removed = bridge_propose(env, self.city, self.rid, 'REMOVE', bridge_id=guest['bridge_id'])
        self.assertFalse(removed['blocked'], removed['report']['reasons'])
        self.assertIn(self.host['bridge_id'], removed['report']['affected_bridge_ids'])
        original = self.parts(EnvironmentGenerator().generate(self.with_host), self.host['bridge_id'])
        restored = self.parts(EnvironmentGenerator().generate(removed['environment']), self.host['bridge_id'])
        self.assertEqual({k: e.hash for k, e in original.items()}, {k: e.hash for k, e in restored.items()})

    def test_span_of_another_bridge_is_a_joint_target_not_an_occupied_spot(self):
        top = self.host['deck_height']
        self.assertEqual([], detect_occupied_connections(self.with_host.data, self.rid, (-26.0, -48.0, top), mode='BRIDGE_DRAW'))
        # Its landings still are.
        self.assertTrue(detect_occupied_connections(self.with_host.data, self.rid, (-40.0, -48.0, 0.5), mode='BRIDGE_DRAW'))
        cache = build_snap_cache(self.with_host)
        hover = preview_hover_snap(cache, 'BRIDGE_DRAW', (-26.0, -62.0, 0.5), (-26.0, -48.2, top), 2.0, 0.0)
        self.assertEqual('DECK_JOIN', hover['kind'])
        self.assertNotEqual('DECK_JOIN', preview_hover_snap(cache, 'BRIDGE_DRAW', None, (-26.0, -48.2, 0.5), 2.0, 0.0)['kind'])


class VehicleBridgeTests(PlainScene):
    def test_vehicle_bridge_is_a_road_deck_placed_freely(self):
        plan = self.solve(self.plain, (-40.0, -40.0, 0.5), (-10.0, -40.0, 0.5), preferred_width=6.0, kind='VEHICLE', sidewalk=1.0)
        self.assertEqual(('VEHICLE', 6.0, 1.0), (plan['kind'], plan['width'], plan['sidewalk']))
        rise = plan['deck_height'] - 0.5
        self.assertLessEqual(rise / plan['approach_length'], 0.15)
        result = self.commit(self.plain, plan)
        self.assertFalse(result['blocked'], result['report']['reasons'])
        bridge = next(iter(result['environment'].data['bridges'].values()))
        self.assertEqual('1.1.0', bridge['bridge_version'])
        parts = self.parts(EnvironmentGenerator().generate(result['environment']), bridge['bridge_id'])
        deck = next(e for key, e in parts.items() if key.startswith('DECK')).payload['geometry']
        self.assertTrue({'asphalt', 'sidewalk', 'marking'} <= set(deck['materials']))
        for rail in (e.payload['geometry'] for key, e in parts.items() if key.startswith('RAIL')):
            # A concrete parapet under the metal rail.
            self.assertEqual({'fence_metal_dark', 'retaining'}, set(rail['materials']))
        pier = next(e for key, e in parts.items() if key.startswith('PIER')).payload['geometry']
        self.assertEqual(16, len(pier['vertices']))  # column and hammerhead cap

    def test_vehicle_record_rules(self):
        plan = self.solve(self.plain, (-40.0, -40.0, 0.5), (-10.0, -40.0, 0.5), preferred_width=6.0, kind='VEHICLE', sidewalk=1.0)
        bridge = next(iter(self.commit(self.plain, plan)['environment'].data['bridges'].values()))
        validate_record(bridge)
        with self.assertRaisesRegex(ValueError, '3m 이상'):
            validate_record({**bridge, 'width': 2.0})
        with self.assertRaisesRegex(ValueError, '기록 버전'):
            validate_record({**bridge, 'bridge_version': '1.0.0'})
        with self.assertRaisesRegex(ValueError, '종단 경사'):
            validate_record({**bridge, 'deck_height': bridge['points'][0][2] + 0.16 * bridge['approach_length']})
        # Too short to climb over its own abutments at a drivable grade.
        short = self.solve(self.plain, (-40.0, -40.0, 0.5), (-28.0, -40.0, 0.5), preferred_width=6.0, kind='VEHICLE', sidewalk=1.0)
        refused = self.commit(self.plain, short)
        self.assertTrue(refused['blocked'])
        self.assertIn('15.0%', refused['report']['reasons'][0])

    def test_vehicle_bridge_carries_a_road_end_on_and_joins_it_in_asphalt(self):
        plan = self.solve(self.with_road, (10.3, -38.0, 0.56), (40.0, -37.0, 0.5), preferred_width=6.0, kind='VEHICLE', sidewalk=0.0)
        # The road's own width and sidewalks, at carriageway height, right at its end.
        self.assertEqual((4.0, 1.0), (plan['width'], plan['sidewalk']))
        self.assertAlmostEqual(0.56, plan['world_start'][2], places=4)
        self.assertLess(abs(plan['world_start'][0] - 10.0), 0.3)
        result = self.commit(self.with_road, plan)
        self.assertFalse(result['blocked'], result['report']['reasons'])
        hub = propose_sync_hub_at_point(result['environment'], self.city, self.rid, plan['hub_anchors'][0])
        self.assertEqual({('BRIDGE', 'START'), ('ROAD', 'END')}, {(p['target_kind'], p['target_end']) for p in hub['hub']['ports']})
        # Roadway to roadway in asphalt, the sidewalks carried across beside it on their curbs.
        self.assertEqual({'asphalt', 'sidewalk', 'curb', 'retaining', 'marking'}, set(hub_geometry(hub['environment'].data, hub['hub'])['materials']))

    def test_vehicle_bridge_beside_a_road_gets_a_driveway_across_the_sidewalk(self):
        plan = self.solve(self.with_road, (-30.0, -41.4, 0.5), (-30.0, -62.0, 0.5), preferred_width=6.0, kind='VEHICLE', sidewalk=1.0)
        self.assertAlmostEqual(0.71, plan['world_start'][2], places=4)
        result = self.commit(self.with_road, plan)
        self.assertFalse(result['blocked'], result['report']['reasons'])
        hub = propose_sync_hub_at_point(result['environment'], self.city, self.rid, plan['hub_anchors'][0])
        mesh = hub_geometry(hub['environment'].data, hub['hub'])
        self.assertEqual({'asphalt', 'retaining'}, set(mesh['materials']))
        heights = sorted({round(v[2], 3) for v in mesh['vertices'] if v[2] > 0.0})
        # The deck itself covers the sidewalk. The hub adds the ramp from the deck's end (a
        # sidewalk's height up, 0.722) down into the gutter (0.57), and masonry kept under the deck.
        self.assertIn(0.57, heights)
        self.assertIn(0.722, heights)


class BridgeConversionTests(PlainScene):
    def relay(self, env, plan):
        """Apply a conversion plan the way the operator does: the same bridge, re-laid."""
        local = [point(self.frame, p, inverse=True) for p in (plan['world_start'], plan['world_end'])]
        return bridge_propose(
            env, self.city, self.rid, 'EDIT', bridge_id=plan['bridge_id'], kind=plan['kind'], points=local,
            water_ids=plan['water_ids'], reset=True, width=plan['width'], sidewalk=plan['sidewalk'],
            deck_thickness=plan['deck_thickness'], deck_height=plan['deck_height'] - self.frame['origin'][2],
            approach_length=plan['approach_length'], pier_spacing=plan['pier_spacing'], pier_size=plan['pier_size'],
            channel_clearance=plan['channel_clearance'], companions=plan.get('companions') or None,
        )

    def test_footbridge_becomes_a_vehicle_bridge_between_the_same_landings_and_back(self):
        first = self.solve(self.with_road, (-20.0, -41.4, 0.5), (-20.0, -60.0, 0.5), preferred_width=2.0)
        env = self.commit(self.with_road, first)['environment']
        bridge_id = next(iter(env.data['bridges']))

        plan = solve_bridge_conversion(env, bridge_id, 'VEHICLE', width=6.0, sidewalk=1.0)
        self.assertEqual(('VEHICLE', 6.0, 1.0, bridge_id), (plan['kind'], plan['width'], plan['sidewalk'], plan['bridge_id']))
        # Still on the same road's sidewalk, at the spot the footbridge left it.
        self.assertAlmostEqual(0.71, plan['world_start'][2], places=4)
        self.assertLess(abs(plan['world_start'][0] + 20.0), 0.5)
        self.assertLess(abs(plan['world_end'][1] + 60.0), 0.5)
        converted = self.relay(env, plan)
        self.assertFalse(converted['blocked'], converted['report']['reasons'])
        bridges = converted['environment'].data['bridges']
        self.assertEqual([bridge_id], list(bridges))
        self.assertEqual(('VEHICLE', '1.1.0', 6.0, 1.0), tuple(bridges[bridge_id][k] for k in ('kind', 'bridge_version', 'width', 'sidewalk')))
        deck = next(
            e for key, e in self.parts(EnvironmentGenerator().generate(converted['environment']), bridge_id).items() if key.startswith('DECK')
        ).payload['geometry']
        self.assertIn('asphalt', deck['materials'])

        back = solve_bridge_conversion(converted['environment'], bridge_id, 'PEDESTRIAN', width=2.0)
        restored = self.relay(converted['environment'], back)
        self.assertFalse(restored['blocked'], restored['report']['reasons'])
        bridge = restored['environment'].data['bridges'][bridge_id]
        self.assertEqual(('PEDESTRIAN', '1.0.0', 2.0, 0.0), tuple(bridge[k] for k in ('kind', 'bridge_version', 'width', 'sidewalk')))

    def test_changing_the_width_in_the_editor_lays_the_bridge_again_on_its_own_line(self):
        from building_creator.application.commands.bridges import PARAMETERS
        from building_creator.blender.bridge_editor import refit
        from building_creator.core.bridge_road_joints import road_joints

        # A 4 m roadway without sidewalks, leaving the road at an angle.
        first = self.solve(self.with_road, (-20.0, -41.4, 0.5), (-10.0, -62.0, 0.5), preferred_width=4.0, kind='VEHICLE', sidewalk=0.0)
        env = self.commit(self.with_road, first)['environment']
        bridge_id = next(iter(env.data['bridges']))
        record = env.data['bridges'][bridge_id]

        def request(**changes):
            values = {'bridge_action': 'EDIT', 'bridge_id': bridge_id, 'bridge_kind': record['kind'], 'companions': None,
                      'local_points': [list(p) for p in record['points']], **{'bridge_' + k: record[k] for k in PARAMETERS}}
            values.update(changes)
            return values

        def edit(values):
            args = {k: values['bridge_' + k] for k in PARAMETERS}
            args.update(kind=record['kind'], points=values['local_points'], water_ids=list(record['water_ids']))
            fitted = refit(env, values) or {}
            self.assertEqual('', fitted.pop('note', ''))                # it fits on its own line here
            args.update(fitted)
            return bridge_propose(env, self.city, self.rid, 'EDIT', bridge_id=bridge_id, **args)

        # Nothing to plan where the width is as it was, or where the user moved a landing himself.
        self.assertIsNone(refit(env, request()))
        moved = [list(p) for p in record['points']]
        moved[1][0] += 0.5
        self.assertIsNone(refit(env, request(bridge_sidewalk=1.0, local_points=moved)))

        # Sidewalks added: two metres wider. The landing by the road moves back along the bridge's
        # own line, and the bridge still closes against that road.
        wider = request(bridge_sidewalk=1.0)
        fitted = refit(env, wider)
        self.assertEqual((4.0, 1.0, True), (fitted['width'], fitted['sidewalk'], fitted['reset']))
        self.assertGreater(math.dist(fitted['points'][0][:2], record['points'][0][:2]), 0.2)
        ux, uy = (record['points'][1][k] - record['points'][0][k] for k in (0, 1))
        off = (fitted['points'][0][0] - record['points'][0][0]) * -uy + (fitted['points'][0][1] - record['points'][0][1]) * ux
        self.assertLess(abs(off) / math.hypot(ux, uy), 0.05)
        result = edit(wider)
        self.assertFalse(result['blocked'], result['report']['reasons'])
        after = result['environment'].data['bridges'][bridge_id]
        self.assertEqual((4.0, 1.0), (after['width'], after['sidewalk']))
        self.assertIsNotNone(road_joints(result['environment'].data, after)[0])

        # A value the user set himself is kept; the ones he left alone follow the new plan.
        raised = request(bridge_sidewalk=1.0, bridge_deck_height=record['deck_height'] + 0.3)
        fitted = refit(env, raised)
        self.assertNotIn('deck_height', fitted)
        self.assertIn('approach_length', fitted)

    def test_conversion_says_why_it_cannot_be_done(self):
        with self.assertRaisesRegex(ValueError, '먼저 선택'):
            solve_bridge_conversion(self.with_host, 'brdg_missing', 'VEHICLE')
        with self.assertRaisesRegex(ValueError, '이미 보행교'):
            solve_bridge_conversion(self.with_host, self.host['bridge_id'], 'PEDESTRIAN')
        bound = SimpleNamespace(data={'bridges': {'brdg_road': {'kind': 'ROAD'}}})
        with self.assertRaisesRegex(ValueError, '도로교는 종류를 바꿀 수 없습니다'):
            solve_bridge_conversion(bound, 'brdg_road', 'VEHICLE')

    def test_bridge_carrying_another_changes_kind_and_takes_it_along(self):
        top = self.host['deck_height']
        env = self.commit(self.with_host, self.solve(self.with_host, (-26.0, -62.0, 0.5), (-26.0, -48.2, top), preferred_width=2.0))['environment']
        host_id = self.host['bridge_id']
        guest_id = next(b for b in env.data['bridges'] if b != host_id)

        plan = solve_bridge_conversion(env, host_id, 'VEHICLE', width=6.0, sidewalk=1.0)
        self.assertEqual([guest_id], list(plan['companions']))
        # Without re-laying the footbridge the wider, higher deck would leave it behind.
        alone = self.relay(env, {**plan, 'companions': {}})
        self.assertTrue(alone['blocked'])
        self.assertIn('떨어집니다', alone['report']['reasons'][0])

        together = self.relay(env, plan)
        self.assertFalse(together['blocked'], together['report']['reasons'])
        data = together['environment'].data
        self.assertEqual({host_id, guest_id}, set(data['bridges']))
        host, guest = data['bridges'][host_id], data['bridges'][guest_id]
        self.assertEqual(('VEHICLE', 'PEDESTRIAN'), (host['kind'], guest['kind']))
        joint = deck_joints(data, guest)[1]
        self.assertEqual(host_id, joint['bridge_id'])
        # The footbridge now meets the road bridge's sidewalk, at the new edge 4 m from its axis.
        self.assertAlmostEqual(host['deck_height'] + 0.15, guest['points'][1][2], places=5)
        self.assertAlmostEqual(-52.0, guest['points'][1][1], delta=0.1)
        self.assertEqual(
            {'DECK', 'RAIL'},
            {key.split(':')[0] for key in self.parts(EnvironmentGenerator().generate(together['environment']), guest_id)} & {'DECK', 'RAIL'},
        )

        # With a road deck under it, the footbridge itself may be planned as a road bridge next
        # and still closes against that deck. (Here it is too short to climb 0.9 m at 15%.)
        second = solve_bridge_conversion(together['environment'], guest_id, 'VEHICLE', width=4.0, sidewalk=0.0)
        self.assertEqual(('VEHICLE', True), (second['kind'], second['deck_joined'][1]))
        # On a footbridge's deck it could not: cars do not drive onto a footbridge.
        with self.assertRaisesRegex(ValueError, '받는 다리를 먼저 차량교로'):
            solve_bridge_conversion(env, guest_id, 'VEHICLE', width=4.0, sidewalk=0.0)

    def test_conversion_keeps_the_bridge_on_its_own_line_or_refuses(self):
        # A footbridge leaving the road at a strong angle.
        first = self.solve(self.with_road, (-20.0, -41.4, 0.5), (-8.0, -49.0, 0.5), preferred_width=2.0)
        env = self.commit(self.with_road, first)['environment']
        bridge_id = next(iter(env.data['bridges']))
        (ax, ay, _az), (bx, by, _bz) = first['world_start'], first['world_end']
        length = math.hypot(bx - ax, by - ay)

        def off_line(p):
            return abs((bx - ax) * (p[1] - ay) - (by - ay) * (p[0] - ax)) / length

        narrow = solve_bridge_conversion(env, bridge_id, 'VEHICLE', width=3.0, sidewalk=0.0)
        # The wider deck stops further from the curb, but along the same line and still on the road.
        self.assertLess(off_line(narrow['world_start']), 0.2)
        self.assertLess(off_line(narrow['world_end']), 0.2)
        self.assertAlmostEqual(0.71, narrow['world_start'][2], places=4)
        # A deck too wide for that angle would end up a stub far from the road: refused, with the way out.
        with self.assertRaisesRegex(ValueError, '폭을 줄여 다시 시도하세요'):
            solve_bridge_conversion(env, bridge_id, 'VEHICLE', width=8.0, sidewalk=2.0)

    def test_hubs_reread_a_relaid_bridge_and_each_end_belongs_to_one_hub(self):
        first = self.solve(self.with_road, (-20.0, -41.4, 0.5), (-20.0, -60.0, 0.5), preferred_width=2.0)
        env = self.commit(self.with_road, first)['environment']
        bridge_id = next(iter(env.data['bridges']))
        joint = propose_sync_hub_at_point(env, self.city, self.rid, first['hub_anchors'][0])
        env = joint['environment']
        self.assertEqual([], refresh_hub_ports(env)['changed_hub_ids'])
        self.assertIs(env, refresh_hub_ports(env)['environment'])

        converted = self.relay(env, solve_bridge_conversion(env, bridge_id, 'VEHICLE', width=6.0, sidewalk=1.0))['environment']
        # The bridge changed behind the hub's back: its record still describes a 2 m footbridge.
        stale = next(p for p in converted.data['connection_hubs'][joint['hub_id']]['ports'] if p['target_kind'] == 'BRIDGE')
        self.assertEqual((2.0, None), (stale['width'], stale.get('paved')))
        refreshed = refresh_hub_ports(converted)
        self.assertEqual([joint['hub_id']], refreshed['changed_hub_ids'])
        port = next(p for p in refreshed['environment'].data['connection_hubs'][joint['hub_id']]['ports'] if p['target_kind'] == 'BRIDGE')
        self.assertEqual((6.0, 1.0, True), (port['width'], port['sidewalk'], port['paved']))

        # A second hub further along the same road also reaches that landing. Only the nearer
        # hub keeps it; the other is left with the road alone and goes.
        other = propose_sync_hub_at_point(refreshed['environment'], self.city, self.rid, (-15.0, -41.0, 0.6))
        self.assertTrue(other['created'])
        self.assertIn(bridge_id, {p['target_id'] for p in other['hub']['ports']})
        settled = refresh_hub_ports(other['environment'])
        owners = [
            hid for hid, hub in settled['environment'].data['connection_hubs'].items()
            if any(p['target_id'] == bridge_id for p in hub['ports'])
        ]
        self.assertEqual([joint['hub_id']], owners)
        self.assertEqual([other['hub_id']], prune_lonely_hubs(settled['environment'])['pruned_hub_ids'])

    def test_vehicle_conversion_in_line_with_a_road_end_takes_that_roads_width(self):
        first = self.solve(self.with_road, (10.3, -38.0, 0.56), (40.0, -37.0, 0.5), preferred_width=2.0)
        env = self.commit(self.with_road, first)['environment']
        bridge_id = next(iter(env.data['bridges']))
        plan = solve_bridge_conversion(env, bridge_id, 'VEHICLE', width=6.0, sidewalk=0.0)
        self.assertEqual((4.0, 1.0), (plan['width'], plan['sidewalk']))
        self.assertAlmostEqual(0.56, plan['world_start'][2], places=4)
        self.assertFalse(self.relay(env, plan)['blocked'])

    def test_vehicle_bridge_between_roads_at_different_heights_runs_through_without_a_hump(self):
        env = self.plain
        for y, z in ((-38.0, 3.0), (-56.0, 2.2)):
            road = road_propose(env, self.city, '', self.rid, 'CREATE', position=[-44.0, y, z], end_position=[10.0, y, z], width=4.0, sidewalk=1.0)
            self.assertFalse(road['blocked'], road['report']['reasons'])
            env = road['environment']
        plan = self.solve(env, (-20.0, -41.4, 0.5), (-20.0, -52.6, 0.5), preferred_width=6.0, kind='VEHICLE', sidewalk=1.0)
        high, low = plan['world_start'][2], plan['world_end'][2]
        self.assertAlmostEqual(3.15, high, places=4)
        self.assertAlmostEqual(2.35, low, places=4)
        # Too short to climb over the higher road and come back down at a drivable grade;
        # the deck sits between the two roads instead.
        self.assertLessEqual(plan['deck_height'], high + 1e-6)
        self.assertGreaterEqual(plan['deck_height'], low - 1e-6)
        for landing in (high, low):
            self.assertLessEqual(abs(plan['deck_height'] - landing) / plan['approach_length'], 0.15)
        self.assertFalse(self.commit(env, plan)['blocked'])


class RoadsideJointTests(PlainScene):
    def test_second_bridge_from_an_occupied_curb_slides_along_the_road(self):
        first = self.solve(self.with_road, (-20.0, -41.4, 0.5), (-20.0, -56.0, 0.5), preferred_width=2.0)
        self.assertAlmostEqual(0.71, first['world_start'][2], places=4)
        env = self.commit(self.with_road, first)['environment']
        second = self.solve(env, (-20.0, -41.4, 0.5), (-8.0, -56.0, 0.5), preferred_width=2.0)
        start = second['world_start']
        # Still on the sidewalk of the same road, beside the first landing rather than
        # backed out onto the ground below the embankment.
        self.assertAlmostEqual(0.71, start[2], places=4)
        self.assertLess(-41.0 - start[1], 0.7)
        self.assertGreaterEqual(abs(start[0] + 20.0), 2.0)
        self.assertFalse(self.commit(env, second)['blocked'])

    def test_no_joint_where_fewer_than_two_branches_meet(self):
        with self.assertRaisesRegex(ValueError, '두 갈래 이상'):
            propose_sync_hub_at_point(self.with_road, self.city, self.rid, (0.0, -41.0, 0.5))
        # Placing one on purpose is still possible.
        placed = propose_sync_hub_at_point(self.with_road, self.city, self.rid, (0.0, -41.0, 0.5), standalone=True)
        self.assertTrue(placed['hub']['standalone'])
        self.assertEqual([], prune_lonely_hubs(placed['environment'])['pruned_hub_ids'])

    def test_automatic_joint_goes_when_its_second_branch_goes(self):
        first = self.solve(self.with_road, (-20.0, -41.4, 0.5), (-20.0, -56.0, 0.5), preferred_width=2.0)
        env = self.commit(self.with_road, first)['environment']
        synced = propose_sync_hub_at_point(env, self.city, self.rid, first['hub_anchors'][0])
        self.assertFalse(synced['removed'])
        bridge_id = next(iter(env.data['bridges']))
        without = propose_remove_entity(synced['environment'], self.city, 'BRIDGE', bridge_id)
        self.assertEqual(1, len(without['environment'].data['connection_hubs']))
        pruned = prune_lonely_hubs(without['environment'])
        self.assertEqual([synced['hub_id']], pruned['pruned_hub_ids'])
        self.assertEqual({}, pruned['environment'].data['connection_hubs'])
        # Re-syncing the same spot reports the removal instead of leaving a tower beside the road.
        again = propose_sync_hub_at_point(without['environment'], self.city, self.rid, first['hub_anchors'][0])
        self.assertTrue(again['removed'])

    def test_short_road_is_one_branch_of_a_joint_at_its_end(self):
        data = {
            'regions': {'region_a': {'frame_id': 'frame_a', 'ground_id': 'gnd_a', 'owner_id': 'env_a'}},
            'frames': {'frame_a': {'origin': [0.0, 0.0, 0.0], 'yaw': 0.0}},
            'grounds': {'gnd_a': {'kind': 'FLAT', 'bounds': [-64, -64, 64, 64]}},
            'roads': {'road_a': {
                'ground_id': 'gnd_a', 'frame_id': 'frame_a', 'region_id': 'region_a', 'width': 4.0, 'sidewalk': 1.0,
                'points': [[-3.9, 0.0, 8.32], [0.0, 0.0, 7.95]],
            }},
            'bridges': {},
        }
        ports = discover_ports_around(data, 'region_a', [0.4, 0.0, 7.95], 2.4)
        self.assertEqual([('ROAD', 'END')], [(p['target_kind'], p['target_end']) for p in ports])
        # A long road whose two ends both come back to the joint still arrives twice.
        data['roads']['road_a']['points'] = [[-3.9, 0.0, 8.0], [-30.0, 0.0, 8.0], [-30.0, 6.0, 8.0], [0.0, 3.0, 8.0]]
        ports = discover_ports_around(data, 'region_a', [0.0, 1.5, 8.0], 2.4)
        self.assertEqual({'START', 'END'}, {p['target_end'] for p in ports})


if __name__ == '__main__':
    unittest.main()
