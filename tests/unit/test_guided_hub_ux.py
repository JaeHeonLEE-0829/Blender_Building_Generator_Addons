"""Pure-Python unit tests for Guided Hub contracts and polygon cut geometry."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))

from building_creator.ui.hub.contracts import (
    BreadcrumbItem,
    DraftStatus,
    SelectionContext,
    SmartFixOption,
)
from building_creator.operators.viewport_pick import (
    project_cut_onto_polygon,
    solve_pedestrian_bridge,
)


class GuidedHubUnitTests(unittest.TestCase):
    def test_contracts_are_immutable_value_objects(self):
        crumb = BreadcrumbItem('SCENE', '전체 풍경', 'World', 'WORLD_DATA', 'ZOOM_SCENE')
        fix = SmartFixOption('FLAT_ROOF_FOR_MODULES', '평지붕으로 전환', 'Use flat roof')
        ctx = SelectionContext(
            kind='ROAD',
            title_ko='중앙 도로 선택됨',
            title_en='Road selected',
            subtitle_ko='도로 폭을 조절하세요.',
            subtitle_en='Adjust road width.',
            breadcrumbs=(crumb,),
            smart_fixes=(fix,),
        )
        draft = DraftStatus(active=True, domain='ROAD', title_ko='도로 미리보기', blocked=False)
        self.assertEqual('ROAD', ctx.kind)
        self.assertEqual(1, len(ctx.breadcrumbs))
        self.assertEqual(1, len(ctx.smart_fixes))
        self.assertTrue(draft.active)
        with self.assertRaises(Exception):
            ctx.kind = 'PARCEL'  # type: ignore[misc]

    def test_project_cut_onto_rectangle_produces_valid_distinct_edges(self):
        poly = [(0.0, 0.0), (12.0, 0.0), (12.0, 10.0), (0.0, 10.0)]
        edge_a, t_a, edge_b, t_b = project_cut_onto_polygon(poly, (6.0, -0.2), (6.0, 10.3))
        self.assertEqual(1, edge_a)
        self.assertEqual(3, edge_b)
        self.assertAlmostEqual(0.5, t_a, places=2)
        self.assertAlmostEqual(0.5, t_b, places=2)

    def test_project_cut_clamps_corners_and_avoids_same_edge(self):
        poly = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]
        edge_a, t_a, edge_b, t_b = project_cut_onto_polygon(poly, (0.001, 0.0), (9.999, 0.0))
        self.assertNotEqual(edge_a, edge_b)
        self.assertGreaterEqual(t_a, 0.05)
        self.assertLessEqual(t_a, 0.95)
        self.assertGreaterEqual(t_b, 0.05)
        self.assertLessEqual(t_b, 0.95)

    def test_dry_mountain_bridge_and_height_strokes_batch_are_valid(self):
        from building_creator.application.commands.bridges import PARAMETERS, propose
        from building_creator.application.commands.environment import height_strokes
        from building_creator.core.city import CityDocument
        from building_creator.generators.environment import EnvironmentGenerator
        from building_creator.generators.mountain import mountain

        env = mountain(size=128.0, seed=42, expression='ANIME')
        gid = next(iter(env.data['grounds']))
        rid = next(iter(env.data['regions']))
        # Carve a pass across the mountain ridge crest (along X at y=4.0) between (-14, 4) and (14, 4)
        carved = height_strokes(
            env,
            gid,
            [
                ((-3.0, 4.0, 0.0), 9.0, -9.0),
                ((3.0, 4.0, 0.0), 9.0, -9.0),
            ],
        )
        # Clear frozen plants inside the test corridor so pure bridge support math is isolated
        cleared = carved.edited(lambda d: d['vegetation'][gid]['frozen_points'].update(
            {k: [] for k in d['vegetation'][gid]['frozen_points']}
        ) or d['vegetation'][gid].update(
            layout_hash=__import__('building_creator.core.values', fromlist=['digest']).digest(
                d['vegetation'][gid]['frozen_points']
            )
        ))
        # Ridge crest peaks sit around (-22, 4) and (22, 4) at matching elevation
        solved = solve_pedestrian_bridge(cleared, rid, (-22.0, 4.0, 0.0), (22.0, 4.0, 0.0), preferred_width=2.4)
        self.assertEqual([], solved['water_ids'])
        city = CityDocument().edited(lambda d: d.update(version='1.2.0'))
        params = {
            'width': solved['width'],
            'sidewalk': 0.0,
            'deck_thickness': 0.4,
            'deck_height': solved['deck_height'],
            'approach_length': solved['approach_length'],
            'pier_spacing': solved['pier_spacing'],
            'pier_size': 0.5,
            'rail_height': 1.1,
            'water_clearance': 0.5,
            'wave_allowance': 0.2,
            'channel_clearance': solved['channel_clearance'],
            'foundation_embed': 0.75,
        }
        self.assertEqual(set(PARAMETERS), set(params))
        q = propose(
            cleared,
            city,
            rid,
            'CREATE',
            kind='PEDESTRIAN',
            points=[list(solved['world_start']), list(solved['world_end'])],
            water_ids=[],
            **params,
        )
        self.assertFalse(q['blocked'], q['report'])
        plan = EnvironmentGenerator(_development_regions=('MOUNTAIN',)).generate(q['environment'])
        self.assertTrue(any(e.geometry_value('bridge_role') == 'DECK' for e in plan.components))


if __name__ == '__main__':
    unittest.main()
