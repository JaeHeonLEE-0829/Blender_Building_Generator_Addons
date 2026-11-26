"""Unit tests for 3D Modular Connection Hubs, stone-step bridgeheads, duplicate detection, and grade clamping."""
import math
import unittest

from building_creator.application.commands.bridges import propose as bridge_propose
from building_creator.application.commands.connection_hubs import (
    propose_auto_hubs_for_seams,
    propose_hub_edit,
    propose_hub_remove,
    propose_remove_entity,
    propose_sync_hub_at_point,
)
from building_creator.application.commands.environment import height_strokes
from building_creator.application.commands.roads import propose as road_propose
from building_creator.application.services.auto_merge import (
    build_snap_cache,
    preview_hover_snap,
    solve_bridge_plan,
    solve_road_plan,
)
from building_creator.core.city import CityDocument
from building_creator.core.connection_hubs import detect_occupied_connections
from building_creator.core.frames import point
from building_creator.generators.connection_hubs import geometry as hub_geometry
from building_creator.generators.environment import EnvironmentGenerator
from building_creator.generators.mountain import mountain


class ConnectionHubTests(unittest.TestCase):
    def _canyon_bridge_scene(self):
        env = mountain(size=128.0, seed=42, expression='ANIME')
        env = env.edited(lambda d: d.update(vegetation={}))
        city = CityDocument().edited(lambda d: d.update(version='1.2.0'))
        gid = next(iter(env.data['grounds']))
        rid = next(iter(env.data['regions']))
        # Carve a mountain canyon right below the contour road (mirroring live scene)
        env = height_strokes(env, gid, [((-11.5, -26.0, 8.0), 8.5, -9.5), ((-11.5, -30.0, 7.5), 8.5, -9.0)])
        fr = env.data['frames'][env.data['regions'][rid]['frame_id']]

        bplan = solve_bridge_plan(env, rid, (-10.81, -16.14, 9.60), (-12.16, -39.05, 6.88), preferred_width=2.0, city=city)
        lpts = [point(fr, p, inverse=True) for p in (bplan['world_start'], bplan['world_end'])]
        bq = bridge_propose(
            env,
            city,
            rid,
            'CREATE',
            kind='PEDESTRIAN',
            points=lpts,
            water_ids=bplan['water_ids'],
            width=bplan['width'],
            sidewalk=0.0,
            deck_thickness=0.4,
            deck_height=bplan['deck_height'] - fr['origin'][2],
            approach_length=bplan['approach_length'],
            pier_spacing=bplan['pier_spacing'],
            pier_size=0.5,
            rail_height=1.1,
            water_clearance=0.5,
            wave_allowance=0.2,
            channel_clearance=bplan['channel_clearance'],
            foundation_embed=0.75,
        )
        self.assertFalse(bq['blocked'], bq['report']['reasons'])
        return bq['environment'], city, gid, rid, bplan

    def test_bridgehead_hub_bridges_elevation_drop_and_emits_3d_geometry(self):
        env, city, _gid, rid, bplan = self._canyon_bridge_scene()
        # North landing sits right near the contour road -> solve_bridge_plan should suggest a hub anchor
        self.assertGreaterEqual(len(bplan['hub_anchors']), 1)

        # Auto-build hubs at all road-bridge seams
        auto = propose_auto_hubs_for_seams(env, city, region_id=rid)
        self.assertGreaterEqual(len(auto['created_ids']), 1)
        env = auto['environment']

        hid = auto['created_ids'][0]
        hub = env.data['connection_hubs'][hid]
        self.assertEqual('BRIDGEHEAD', hub['style'])
        kinds = {p['target_kind'] for p in hub['ports']}
        self.assertEqual({'ROAD', 'BRIDGE'}, kinds)

        # Verify pure 3D geometry builds cleanly with deep retaining foundation & railings
        mesh = hub_geometry(env.data, hub)
        self.assertEqual('ENV_MESH', mesh['kind'])
        # A level bridge beside a through road closes against the road's edge with its own deck
        # and rounded corners. The hub is only the deep masonry under them: no plaza disc, no
        # curbs, gate posts or rails on the shoulder, and no paving of its own.
        self.assertGreaterEqual(len(mesh['vertices']), 8)
        self.assertGreaterEqual(len(mesh['faces']), 6)
        self.assertEqual({'retaining'}, set(mesh['materials']))
        self.assertIn('joint', next(p for p in hub['ports'] if p['target_kind'] == 'BRIDGE'))
        # The landing beside the contour road now meets the road surface, so the hub
        # joins it level: no elevation steps, and no stub railing doubling the bridge's own.
        bridge_port = next(p for p in hub['ports'] if p['target_kind'] == 'BRIDGE')
        self.assertAlmostEqual(hub['center'][2], bridge_port['point'][2], delta=0.05)
        min_z = min(v[2] for v in mesh['vertices'])
        self.assertLess(min_z, hub['center'][2] - 2.0)

        # Switch to PLAZA and ROUNDABOUT styles cleanly, then generate full framed environment plan
        for style in ('PLAZA', 'ROUNDABOUT'):
            edited = propose_hub_edit(env, city, hid, style=style, radius=3.2)
            env = edited['environment']
            plan = EnvironmentGenerator().generate(env)
            hub_comps = [c for c in plan.components if c.component['semantic'] == 'hub:' + hid]
            self.assertEqual(1, len(hub_comps))
            self.assertEqual(style, hub_comps[0].payload['geometry']['hub_style'])

        # Remove hub cleanly
        removed = propose_hub_remove(env, city, hid)
        self.assertNotIn(hid, removed['environment'].data.get('connection_hubs', {}))

    def test_bridge_exit_grade_clamp_and_duplicate_occupancy_detection(self):
        env, city, _gid, rid, bplan = self._canyon_bridge_scene()
        south_end = bplan['world_end']

        # 1. Connecting a road to a steep south bridge landing must smoothly clamp apron grade (no cliff kink!)
        link_plan = solve_road_plan(
            env,
            rid,
            (south_end[0] - 0.05, south_end[1] + 0.15, south_end[2]),
            (south_end[0] + 5.0, south_end[1] - 10.5, south_end[2] - 3.5),
            2.2,
            0.0,
            city=city,
        )
        self.assertEqual('BRIDGE_LINK', link_plan['mode'])
        self.assertGreaterEqual(len(link_plan['hub_anchors']), 1)

        pts = [link_plan['road_position'], *link_plan['road_via_points'], link_plan['road_end_position']]
        if len(pts) >= 3:
            horiz = math.hypot(pts[1][0] - pts[0][0], pts[1][1] - pts[0][1])
            grade_01 = abs(pts[1][2] - pts[0][2]) / max(horiz, 1e-6)
            self.assertLessEqual(grade_01, 0.16, f'Apron grade too steep: {grade_01:.3f}')

        res_road = road_propose(
            env,
            city,
            '',
            rid,
            'CREATE',
            position=list(link_plan['road_position']),
            end_position=list(link_plan['road_end_position']),
            width=2.2,
            sidewalk=0.0,
            via_points=[list(p) for p in link_plan['road_via_points']] or None,
        )
        self.assertFalse(res_road['blocked'], res_road['report']['reasons'])
        env = res_road['environment']

        # 2. Clicking the same south bridge landing again must detect OCCUPIED connection!
        occupied_road = detect_occupied_connections(env.data, rid, south_end, mode='ROAD_DRAW')
        self.assertTrue(occupied_road)
        self.assertEqual('ROAD', occupied_road[0]['replace_kind'])

        occupied_bridge = detect_occupied_connections(env.data, rid, south_end, mode='BRIDGE_DRAW')
        self.assertTrue(occupied_bridge)
        self.assertEqual('BRIDGE', occupied_bridge[0]['replace_kind'])

        # 3. Hover snap cache must flag OCCUPIED before the user even clicks
        cache = build_snap_cache(env)
        hover_rd = preview_hover_snap(cache, 'ROAD_DRAW', None, south_end, 2.2, 0.0)
        self.assertEqual('OCCUPIED', hover_rd['kind'])
        hover_br = preview_hover_snap(cache, 'BRIDGE_DRAW', None, south_end, 2.0, 0.0)
        self.assertEqual('OCCUPIED', hover_br['kind'])

        # 4. Syncing a Hub at south_end and then replacing the road cleanly prunes dangling ports
        synced = propose_sync_hub_at_point(env, city, rid, south_end)
        env = synced['environment']
        hid = synced['hub_id']
        self.assertEqual(2, len(env.data['connection_hubs'][hid]['ports']))

        # Hover snap now recognizes HUB_PORT
        cache2 = build_snap_cache(env)
        hover_hub = preview_hover_snap(cache2, 'ROAD_DRAW', None, south_end, 2.2, 0.0)
        self.assertEqual('HUB_PORT', hover_hub['kind'])

        # Replacing the occupied road removes it cleanly and prunes its port from the hub
        replaced_id = occupied_road[0]['replace_id']
        removed = propose_remove_entity(env, city, 'ROAD', replaced_id)
        env_rep = removed['environment']
        self.assertNotIn(replaced_id, env_rep.data['roads'])
        remaining_ids = [p['target_id'] for p in env_rep.data['connection_hubs'][hid]['ports']]
        self.assertNotIn(replaced_id, remaining_ids)

        # Direct delete with prune_orphan_hubs=True removes the bridge AND auto-prunes the now-orphaned hub
        br_id = next(iter(env_rep.data['bridges']))
        removed_br = propose_remove_entity(env_rep, city, 'BRIDGE', br_id, prune_orphan_hubs=True)
        self.assertNotIn(br_id, removed_br['environment'].data['bridges'])
        self.assertIn(hid, removed_br['pruned_hub_ids'])
        self.assertNotIn(hid, removed_br['environment'].data.get('connection_hubs', {}))

    def test_free_landing_continues_into_a_second_bridge_or_a_sharply_turning_road(self):
        env, city, _gid, rid, bplan = self._canyon_bridge_scene()
        south_end = bplan['world_end']

        # 1. A second bridge clicked beside the free landing starts from that landing and
        #    asks for one joint centred between the two toes.
        second = solve_bridge_plan(
            env,
            rid,
            (south_end[0] + 0.6, south_end[1] - 0.5, south_end[2]),
            (south_end[0] + 4.0, south_end[1] - 12.0, south_end[2]),
            preferred_width=2.0,
            city=city,
        )
        start = second['world_start']
        self.assertLessEqual(math.hypot(start[0] - south_end[0], start[1] - south_end[1]), 2.5)
        near = [a for a in second['hub_anchors'] if math.hypot(a[0] - south_end[0], a[1] - south_end[1]) <= 2.0]
        self.assertEqual(1, len(near), second['hub_anchors'])

        # 2. A road that turns back sharply cannot leave along the bridge axis. It is still
        #    started at that landing (trimmed clear of the deck) and still asks for a joint.
        turned = solve_road_plan(
            env,
            rid,
            (south_end[0] + 0.2, south_end[1] + 0.1, south_end[2]),
            (south_end[0] + 10.0, south_end[1] + 2.0, south_end[2]),
            2.2,
            0.0,
            city=city,
        )
        self.assertEqual('CREATE', turned['mode'])
        self.assertEqual(1, len(turned['hub_anchors']))
        anchor = turned['hub_anchors'][0]
        self.assertLessEqual(math.hypot(anchor[0] - south_end[0], anchor[1] - south_end[1]), 0.05)
        road_start = turned['road_position']
        self.assertLessEqual(math.hypot(road_start[0] - south_end[0], road_start[1] - south_end[1]), 4.5)


if __name__ == '__main__':
    unittest.main()
