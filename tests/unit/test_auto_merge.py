"""Unit tests for automatic road/bridge intersection merging and flush connections."""
import unittest

from building_creator.application.commands.bridges import propose as bridge_propose
from building_creator.application.commands.environment import height_strokes
from building_creator.application.commands.roads import propose as road_propose
from building_creator.application.services.auto_merge import (
    build_snap_cache,
    preview_hover_snap,
    solve_bridge_plan,
    solve_road_plan,
)
from building_creator.core.city import CityDocument
from building_creator.core.frames import point
from building_creator.generators.environment import EnvironmentGenerator
from building_creator.generators.mountain import mountain


def _apply_plan(env, city, rid, plan, width, sidewalk):
    if plan['action'] == 'ADD':
        return road_propose(
            env,
            city,
            plan['road_selection_id'],
            rid,
            'ADD',
            position=list(plan['road_position']),
            insertion=plan['road_insertion'],
        )
    conn = None
    if plan['road_connection'] != 'NONE':
        conn = {
            'kind': 'CROSS' if plan['road_connection'] == 'CROSS' else 'T',
            'endpoint': 'START' if plan['road_connection'] == 'T_START' else 'END',
            'road_id': plan['road_connect_target_id'],
            'segment_id': plan['road_connect_segment_id'],
            'height': float(plan['road_connect_height']),
        }
        if conn['kind'] == 'CROSS' and plan.get('segment_b_index'):
            conn['segment_b_index'] = int(plan['segment_b_index'])
    return road_propose(
        env,
        city,
        '',
        rid,
        'CREATE',
        position=list(plan['road_position']),
        end_position=list(plan['road_end_position']),
        width=width,
        sidewalk=sidewalk,
        connection=conn,
        via_points=[list(p) for p in plan.get('road_via_points', ())] or None,
    )


class AutoMergeTests(unittest.TestCase):
    def _clean_mountain(self):
        env = mountain(size=128.0, seed=42, expression='ANIME')
        env = env.edited(lambda d: d.update(vegetation={}))
        city = CityDocument().edited(lambda d: d.update(version='1.2.0'))
        gid = next(iter(env.data['grounds']))
        rid = next(iter(env.data['regions']))
        return env, city, gid, rid

    def test_auto_t_junction_cross_and_endpoint_extend(self):
        env, city, gid, rid = self._clean_mountain()
        main_rid = next(iter(env.data['roads']))
        main_pts = env.data['roads'][main_rid]['points']
        orig_len = len(main_pts)

        # 1. Endpoint continuation (EXTEND) near east end of contour road
        east_end = main_pts[-1]
        ext_plan = solve_road_plan(
            env,
            rid,
            (east_end[0] + 0.4, east_end[1] + 0.2, east_end[2]),
            (east_end[0] + 9.0, east_end[1] + 1.0, east_end[2]),
            2.2,
            0.0,
            city=city,
        )
        self.assertEqual('EXTEND', ext_plan['mode'])
        self.assertEqual('ADD', ext_plan['action'])
        res_ext = _apply_plan(env, city, rid, ext_plan, 2.2, 0.0)
        self.assertFalse(res_ext['blocked'], res_ext['report']['reasons'])
        env = res_ext['environment']
        self.assertEqual(orig_len + 1, len(env.data['roads'][main_rid]['points']))

        # 2. Automatic 3-way T-junction (T_START) branching diagonally off contour road
        p2, p3 = env.data['roads'][main_rid]['points'][2], env.data['roads'][main_rid]['points'][3]
        mid_x, mid_y, mid_z = (p2[0] + p3[0]) * 0.5, (p2[1] + p3[1]) * 0.5, p2[2]
        t_plan = solve_road_plan(
            env,
            rid,
            (mid_x, mid_y + 0.3, mid_z),
            (mid_x + 4.0, mid_y - 14.0, mid_z - 0.5),
            2.2,
            0.0,
            city=city,
        )
        self.assertEqual('T_START', t_plan['mode'])
        res_t = _apply_plan(env, city, rid, t_plan, 2.2, 0.0)
        self.assertFalse(res_t['blocked'], res_t['report']['reasons'])
        env = res_t['environment']
        self.assertEqual(1, len(env.data.get('road_junctions', {})))
        self.assertEqual('T', next(iter(env.data['road_junctions'].values()))['kind'])

        # 3. Automatic 4-way Cross-intersection (CROSS) crossing another segment of contour road
        p5, p6 = env.data['roads'][main_rid]['points'][5], env.data['roads'][main_rid]['points'][6]
        cx, cy, cz = (p5[0] + p6[0]) * 0.5, (p5[1] + p6[1]) * 0.5, p5[2]
        cross_plan = solve_road_plan(
            env,
            rid,
            (cx - 1.5, cy + 9.0, cz),
            (cx + 2.0, cy - 10.0, cz),
            2.2,
            0.0,
            city=city,
        )
        self.assertEqual('CROSS', cross_plan['mode'])
        res_c = _apply_plan(env, city, rid, cross_plan, 2.2, 0.0)
        self.assertFalse(res_c['blocked'], res_c['report']['reasons'])
        env = res_c['environment']
        kinds = sorted(j['kind'] for j in env.data.get('road_junctions', {}).values())
        self.assertEqual(['CROSS', 'T'], kinds)

        # Verify full 3D environment geometry generates cleanly with both merged junctions
        plan = EnvironmentGenerator().generate(env)
        j_sems = [c.component['semantic'] for c in plan.components if c.component['semantic'].startswith('junction:')]
        self.assertEqual(2, len(j_sems))

    def test_auto_bridge_flush_road_link_and_hover_snap(self):
        env, city, gid, rid = self._clean_mountain()
        env = height_strokes(env, gid, [((-11.5, -26.0, 8.0), 8.5, -9.5), ((-11.5, -30.0, 7.5), 8.5, -9.0)])
        fr = env.data['frames'][env.data['regions'][rid]['frame_id']]

        # Place pedestrian canyon bridge first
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
        env = bq['environment']

        # Verify fast hover snap preview detects BRIDGE_LINK near the bridge landing before road is attached
        south_end = bplan['world_end']
        cache_before = build_snap_cache(env)
        snap = preview_hover_snap(cache_before, 'ROAD_DRAW', None, south_end, 2.2, 0.0)
        self.assertEqual('BRIDGE_LINK', snap['kind'])

        # Click right at the South landing of the bridge and drag Southeast at ~37 deg
        link_plan = solve_road_plan(
            env,
            rid,
            (south_end[0] - 0.05, south_end[1] + 0.15, south_end[2]),
            (south_end[0] + 6.5, south_end[1] - 11.5, south_end[2] - 0.5),
            2.2,
            0.0,
            city=city,
        )
        self.assertEqual('BRIDGE_LINK', link_plan['mode'])
        res_link = _apply_plan(env, city, rid, link_plan, 2.2, 0.0)
        self.assertFalse(res_link['blocked'], res_link['report']['reasons'])
        env_after = res_link['environment']
        self.assertEqual(2, len(env_after.data['roads']))

        # Full EnvironmentGenerator (including bridge verify_support!) must pass cleanly
        generated = EnvironmentGenerator().generate(env_after)
        self.assertTrue(any(c.component['semantic'].startswith('bridge:') for c in generated.components))


if __name__ == '__main__':
    unittest.main()
