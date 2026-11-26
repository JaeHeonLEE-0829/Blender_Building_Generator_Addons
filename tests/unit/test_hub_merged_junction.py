"""Joints whose places on a road overlap become one junction that every branch stops at."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))

from building_creator.application.commands.bridges import propose as bridge_propose
from building_creator.application.commands.connection_hubs import (
    propose_remove_entity, propose_sync_hub_at_point, prune_lonely_hubs, refresh_hub_ports, released_ends, settle_hubs,
)
from building_creator.application.commands.roads import propose as road_propose
from building_creator.application.services.auto_merge import solve_bridge_plan
from building_creator.core.bridge_road_joints import in_junction, road_joint, road_joints
from building_creator.core.city import CityDocument
from building_creator.core.frames import point
from building_creator.generators.environment import EnvironmentGenerator
from building_creator.generators.mountain import mountain


class MergedJunctionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = mountain(size=128.0, seed=42, expression='ANIME')
        plain = env.edited(lambda d: d.update(vegetation={}))
        cls.city = CityDocument().edited(lambda d: d.update(version='1.2.0'))
        cls.rid = next(iter(plain.data['regions']))
        cls.frame = plain.data['frames'][plain.data['regions'][cls.rid]['frame_id']]
        road = road_propose(plain, cls.city, '', cls.rid, 'CREATE', position=[-44.0, -38.0, 0.56], end_position=[10.0, -38.0, 0.56], width=4.0, sidewalk=1.0)
        assert not road['blocked'], road['report']['reasons']
        cls.env = road['environment']
        cls.road_id = next(r for r in cls.env.data['roads'] if r not in plain.data['roads'])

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
        return plan, result['environment']

    def test_bridge_beside_the_stretch_a_road_is_cut_back_joins_the_same_junction(self):
        # A roadway closed against the south side of the road, 4 m from its east end ...
        _plan, env = self.place(self.env, (6.0, -41.4, 0.5), (6.0, -62.0, 0.5), preferred_width=6.0, kind='VEHICLE', sidewalk=1.0)
        side_id = next(iter(env.data['bridges']))
        self.assertIsNotNone(road_joint(env.data, env.data['bridges'][side_id], 0))
        # ... and a second one leaving that end at an angle.
        turn, env = self.place(env, (10.4, -38.4, 0.56), (30.0, -52.0, 0.5), preferred_width=4.0, kind='VEHICLE', sidewalk=1.0)
        turn_id = next(b for b in env.data['bridges'] if b != side_id)
        synced = propose_sync_hub_at_point(env, self.city, self.rid, turn['world_start'])
        env = refresh_hub_ports(synced['environment'])['environment']
        hub = next(h for h in env.data['connection_hubs'].values() if any(p['target_id'] == turn_id for p in h['ports']))
        ports = {(p['target_kind'], p['target_id']): p for p in hub['ports']}
        # One junction: the road's end, the bridge that turns away from it, and the bridge beside it.
        self.assertEqual({('ROAD', self.road_id), ('BRIDGE', turn_id), ('BRIDGE', side_id)}, set(ports))
        # The road is cut back past the side bridge's mouth (x from 2 to 10): more than 8 m.
        trim = ports[('ROAD', self.road_id)]['trim']
        self.assertGreater(trim, 8.0)
        # That bridge no longer closes against a road edge that is gone: it ends square, a mouth of the junction.
        self.assertTrue(in_junction(env.data, side_id, 0))
        self.assertEqual([None, None], road_joints(env.data, env.data['bridges'][side_id]))
        # No other hub keeps the side bridge's landing.
        owners = [h for h in env.data['connection_hubs'].values() if any(p['target_id'] == side_id and p['target_end'] == 'START' for p in h['ports'])]
        self.assertEqual(1, len(owners))
        # The road as built stops at the junction's mouth.
        plan = EnvironmentGenerator().generate(env)
        mesh = next(e.payload['geometry'] for e in plan.components if e.component['semantic'] == 'road:' + self.road_id)
        self.assertAlmostEqual(10.0 - trim, max(v[0] for v in mesh['vertices']), places=3)
        joint = next(e.payload['geometry'] for e in plan.components if e.component['semantic'].startswith('hub:') and e.payload['geometry'].get('hub_id') == hub['hub_id'])
        self.assertIn('asphalt', joint['materials'])

    def test_side_bridge_with_a_hub_of_its_own_is_taken_over_and_given_back(self):
        # The side bridge first, with the hub that joins it to the road it stands beside.
        side, env = self.place(self.env, (0.0, -41.4, 0.5), (0.0, -62.0, 0.5), preferred_width=6.0, kind='VEHICLE', sidewalk=1.0)
        side_id = next(iter(env.data['bridges']))
        for anchor in side['hub_anchors']:
            env = propose_sync_hub_at_point(env, self.city, self.rid, anchor)['environment']
        env = prune_lonely_hubs(refresh_hub_ports(env)['environment'])['environment']
        before = len(env.data['connection_hubs'])
        self.assertGreaterEqual(before, 1)
        # Then a bridge that turns away from the road's end: the cut it needs runs past the side bridge.
        turn, env = self.place(env, (10.4, -38.4, 0.56), (30.0, -52.0, 0.5), preferred_width=4.0, kind='VEHICLE', sidewalk=1.0)
        turn_id = next(b for b in env.data['bridges'] if b != side_id)
        env = propose_sync_hub_at_point(env, self.city, self.rid, turn['world_start'])['environment']
        env = prune_lonely_hubs(refresh_hub_ports(env)['environment'])['environment']
        holders = [h for h in env.data['connection_hubs'].values() if any(p['target_id'] == side_id and p['target_end'] == 'START' for p in h['ports'])]
        self.assertEqual(1, len(holders))
        junction = holders[0]
        self.assertTrue(any(p['target_id'] == turn_id for p in junction['ports']))
        road_port = next(p for p in junction['ports'] if p['target_kind'] == 'ROAD')
        # Cut back past the whole of the side bridge's mouth (x from -4 to 4): at least 14 m from x = 10.
        self.assertGreaterEqual(road_port['trim'], 14.0)
        self.assertTrue(in_junction(env.data, side_id, 0))
        # Reading the hubs again changes nothing more.
        self.assertEqual([], refresh_hub_ports(env)['changed_hub_ids'])

        # The turning bridge removed: the road runs to its drawn end again and the side bridge closes against it.
        released = released_ends(env, 'BRIDGE', turn_id)
        removed = propose_remove_entity(env, self.city, 'BRIDGE', turn_id, prune_orphan_hubs=True)
        after = settle_hubs(removed['environment'], self.city, released)
        self.assertFalse(any(p.get('trim') for h in after.data['connection_hubs'].values() for p in h['ports']))
        self.assertFalse(in_junction(after.data, side_id, 0))
        self.assertIsNotNone(road_joints(after.data, after.data['bridges'][side_id])[0])
        mesh = next(e.payload['geometry'] for e in EnvironmentGenerator().generate(after).components if e.component['semantic'] == 'road:' + self.road_id)
        self.assertAlmostEqual(10.0, max(v[0] for v in mesh['vertices']), places=3)


if __name__ == '__main__':
    unittest.main()
