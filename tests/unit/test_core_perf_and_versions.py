import math
import unittest
from copy import deepcopy
from unittest.mock import patch

from building_creator.application.commands.environment import height_stroke
from building_creator.core import frames, road_support, roads
from building_creator.core.contracts.generation import PlannedComponent
from building_creator.core.environment import (
    EnvironmentDocument, REGIONS, _validation_receipts, version_at_least)
from building_creator.core.ground_surface import framed as ground_framed
from building_creator.core.utility_clearance import clipped_points
from building_creator.core.values import canonical_json
from building_creator.generators.environment import EnvironmentGenerator, hillside
from building_creator.generators.sea import sea
from building_creator.profiles.authoring import create_blueprint


class CorePerfAndVersionTests(unittest.TestCase):
    def test_frames_validate_and_projections_parity_and_rejections(self):
        valid_frames = [
            {'origin': [0, 0, 0], 'yaw': 0},
            {'origin': [12.5, -7.25, 3.125], 'yaw': 0.73, 'owner_id': 'env_1', 'frame_id': 'frame_1', 'kind': 'VILLAGE'},
            {'origin': [-4, 8.5, 0.0], 'yaw': -1.9, 'scale': 1, 'pitch': 0, 'roll': 0, 'extensions': {}},
            {'origin': [1, 2, 3], 'yaw': 0.5, 'extensions': {'nested': [1, {'a': True}]}},
        ]
        for frame in valid_frames:
            self.assertIs(frame, frames.validate(frame))
            fwd = frames.forward_projection(frame)
            inv = frames.inverse_projection(frame)
            for pt in ([0, 0], [3.5, -2.25], [0, 0, 0], [3.5, -2.25, 9.75], (-11.1, 4.4, -2.2)):
                self.assertEqual(frames.point(frame, pt), fwd(pt))
                self.assertEqual(frames.point(frame, pt, inverse=True), inv(pt))
                roundtrip = inv(fwd(pt))
                for a, b in zip(pt, roundtrip):
                    self.assertAlmostEqual(a, b, places=11)

        # Standard flat frame avoids canonical_json completely.
        flat = {'origin': [1.5, -2.5, 0.0], 'yaw': 0.25, 'owner_id': 'o', 'frame_id': 'f', 'kind': 'SCENE'}
        with patch.object(frames, 'canonical_json', side_effect=AssertionError('should use fast path')):
            frames.validate(flat)

        # Invalid frames must still raise exact errors.
        invalid_value_frames = [
            {'origin': [float('nan'), 0, 0], 'yaw': 0},
            {'origin': [0, float('inf'), 0], 'yaw': 0},
            {'origin': [0, 0, 0], 'yaw': float('-inf')},
            {'origin': [0, 0, 0], 'yaw': 0, 'extra': float('nan')},
            {'origin': [0, 0, 0], 'yaw': 0, 'extensions': {'nested': [float('nan')]}},
            {'origin': [0, 0], 'yaw': 0},
            {'origin': [0, 0, 0], 'yaw': True},
            {'origin': [True, 0, 0], 'yaw': 0},
            {'origin': [0, 0, 0], 'yaw': 0, 'scale': 2},
            {'origin': [0, 0, 0], 'yaw': 0, 'pitch': 0.1},
            {'origin': [0, 0, 0], 'yaw': 0, 'roll': 0.1},
            {1: 'bad_key', 'origin': [0, 0, 0], 'yaw': 0},
        ]
        for bad in invalid_value_frames:
            with self.assertRaises(ValueError, msg=repr(bad)):
                frames.validate(bad)
        with self.assertRaises(TypeError):
            frames.validate({'origin': [0, 0, 0], 'yaw': 0, 'opaque': object()})

    def test_sea_1_39_0_inland_height_stroke_preserves_frame_id_and_generates(self):
        env = sea(size=64)
        self.assertEqual('1.39.0', env.data['version'])
        gid = next(iter(env.data['grounds']))
        coast = next(iter(env.data['coasts'].values()))
        # Inland side is negative X when land_side == 'LEFT' along [0,-32]->[0,32].
        # Put stroke far inland (> beach_width + radius) so coast validation allows it.
        inland_x = -24.0 if coast['land_side'] == 'LEFT' else 24.0
        updated = height_stroke(env, gid, (inland_x, 0.0), 4.0, 0.5)
        self.assertEqual(1, len(updated.data['strokes']))
        stroke = updated.data['strokes'][0]
        self.assertEqual(env.data['grounds'][gid]['frame_id'], stroke['frame_id'])
        self.assertEqual(env.data['grounds'][gid]['owner_id'], stroke['owner_id'])
        plan = EnvironmentGenerator().generate(updated)
        self.assertTrue(plan.components)

    def test_version_at_least_and_1_39_1_40_compatibility(self):
        self.assertFalse(version_at_least('1.0.0', '1.1.0'))
        self.assertTrue(version_at_least('1.39.0', '1.1.0'))
        self.assertTrue(version_at_least('1.40.0', '1.1.0'))
        self.assertTrue(version_at_least('1.40.0', '1.39.0'))
        self.assertFalse(version_at_least('1.38.0', '1.39.0'))
        self.assertFalse(version_at_least('99.0.0', '1.1.0'))
        for v in ('1.39.0', '1.40.0'):
            doc = EnvironmentDocument({'format': 'org.buildingcreator.environment', 'version': v,
                                       'environment_id': 'env_00000000-0000-0000-0000-000000000001',
                                       'revision': 0, 'seed': 1, 'expression': 'ANIME',
                                       'frames': {}, 'villages': {}, 'grounds': {}, 'regions': {},
                                       'roads': {}, 'sites': {}, 'water_nodes': {}, 'water_edges': {},
                                       'strokes': [], 'vegetation': {}, 'extensions': {}})
            self.assertFalse(doc.read_only)
            self.assertTrue(ground_framed(doc))

    def test_fence_archive_editable_on_1_36_through_1_49_and_readonly_on_1_35(self):
        from test_fences import fixture, create
        from test_fence_asset_candidates import fixture as asset_fixture
        from building_creator.application.commands.fence_asset_replace import propose as replace_panel
        from building_creator.application.commands.fences import propose as edit_fence

        e, c, p, s = fixture()
        q = create(e, c, p, s)
        e = q['environment']
        fid = q['report']['fence_id']
        part = next(x for x in q['report']['parts'] if x['role'] == 'PANEL')
        asset, _ = asset_fixture(part['length'])
        e = replace_panel(e, c, fid, part['part_id'], asset)['environment']
        archived = edit_fence(e, c, p, 'REMOVE')['environment']
        self.assertEqual('1.36.0', archived.data['version'])
        self.assertFalse(archived.read_only)

        for ver in ('1.36.0', '1.37.0', '1.39.0', '1.40.0', '1.45.0', '1.49.0'):
            d = archived.to_dict()
            d['version'] = ver
            doc = EnvironmentDocument(d)
            self.assertFalse(doc.read_only, f'Expected editable on {ver}')

        old = archived.to_dict()
        old['version'] = '1.35.0'
        self.assertTrue(EnvironmentDocument(old).read_only)

    def test_validation_receipt_uses_sha256_avoids_double_dumps_and_caches_large_docs(self):
        _validation_receipts.clear()
        env = hillside(size=32, road=False)
        data = env.to_dict()
        # Add > 2 MiB extension payload to verify 64 MiB receipt cache limit.
        data['extensions']['bulk'] = 'x' * (2 * 1024 * 1024 + 4096)
        dumps_calls = []
        original_dumps = EnvironmentDocument.dumps

        def spy_dumps(self_doc):
            dumps_calls.append(1)
            return original_dumps(self_doc)

        with patch.object(EnvironmentDocument, 'dumps', spy_dumps):
            doc1 = EnvironmentDocument(data)
            self.assertEqual(0, len(dumps_calls))
            doc2 = EnvironmentDocument(deepcopy(data))
            self.assertEqual(0, len(dumps_calls))
        self.assertFalse(doc1.read_only)
        self.assertFalse(doc2.read_only)
        self.assertTrue(_validation_receipts)
        for local_flag, key in _validation_receipts:
            self.assertIs(type(key), str)
            self.assertEqual(64, len(key))

    def test_with_appearance_exact_payload_hash_and_no_vertex_decode(self):
        component = {'component_id': 'cmp_00000000-0000-0000-0000-000000000001',
                     'state': {'generation': 'GENERATED', 'lock': 'UNLOCKED', 'override': 'NONE'}}
        geometries = [
            {'kind': 'MESH', 'materials': ['wall', 'trim'], 'vertices': [[0.0, 0.0, 0.0], [1.5, 0.0, 0.0]],
             'faces': [[0, 1, 0]], 'appearance': {'material.color': [0.2, 0.3, 0.4, 1.0], 'material.roughness': 0.5}},
            {'kind': 'MESH', 'materials': ['roof'], 'vertices': [[0.0, 1.0, 2.0]], 'faces': []},
            {'anchors': [1, 2], 'kind': 'MESH', 'materials': ['glass'], 'vertices': [[0, 0, 0]],
             'appearance': {'material.roughness': 0.1}},
            {'anchors': [1, 2], 'kind': 'MESH', 'materials': ['glass'], 'vertices': [[0, 0, 0]]},
            {'anchors': [1, 2]},
            {},
        ]
        updates = {'material.color': [0.5, 0.6, 0.7, 1.0], 'material.roughness': 0.25}
        for geom in geometries:
            base = PlannedComponent.create(component, geom)
            expected_geom = deepcopy(geom)
            expected_geom.setdefault('appearance', {}).update(updates)
            expected = PlannedComponent.create(component, expected_geom)

            # Must not touch self.payload on fast path.
            with patch.object(PlannedComponent, 'payload', new_callable=lambda: property(lambda s: (_ for _ in ()).throw(AssertionError('decoded payload')))):
                actual = base.with_appearance(updates)
                if 'kind' in geom:
                    _ = actual.appearance_info
            self.assertEqual(expected.canonical_payload, actual.canonical_payload)
            self.assertEqual(expected.hash, actual.hash)
            self.assertEqual(expected.appearance_info, actual.appearance_info)

    def test_with_generated_parameters_skips_full_reference_rebuild_but_validates(self):
        bp = create_blueprint('HOUSE')
        stage_id = next(iter(bp.project('stage_graph')['stage_graph']['nodes']))
        with patch.object(type(bp), 'check_references', side_effect=AssertionError('should not rebuild graph')):
            updated = bp.with_generated_parameters({'material.roughness': 0.4}, {stage_id: 'abc'})
        self.assertEqual(bp.revision + 1, updated.revision)
        self.assertEqual(0.4, updated.parameters['material.roughness'])
        updated.check_references()
        with self.assertRaises(ValueError):
            bp.with_generated_parameters({'material.roughness': float('nan')}, {})
        with self.assertRaises(KeyError):
            bp.with_generated_parameters({'material.roughness': 0.4}, {'stg_missing': 'abc'})

    def test_environment_generator_opens_all_8_regions_by_default_and_honors_override(self):
        base = hillside(size=32, road=False)
        for kind in REGIONS:
            doc = base.edited(lambda d, k=kind: next(iter(d['regions'].values())).update(kind=k))
            plan = EnvironmentGenerator().generate(doc)
            self.assertTrue(plan.components, kind)

        mountain = base.edited(lambda d: next(iter(d['regions'].values())).update(kind='MOUNTAIN'))
        with self.assertRaisesRegex(ValueError, '게이트'):
            EnvironmentGenerator(_development_regions=()).generate(mountain)
        with self.assertRaisesRegex(ValueError, '게이트'):
            EnvironmentGenerator(_development_regions=('SEA',)).generate(mountain)
        with self.assertRaises(ValueError):
            EnvironmentGenerator(_development_regions=('UNKNOWN',))

    def test_scatter_reuses_cached_terrain_tile_without_rebuilding_tile_mesh(self):
        from building_creator.generators import environment as env_gen
        env = hillside(size=32, road=False)
        gid = next(iter(env.data['grounds']))
        d = env.to_dict()
        d['version'] = '1.28.0'
        fid = 'frame_00000000-0000-0000-0000-000000000001'
        d['frames'] = {fid: {'origin': [0, 0, 0], 'yaw': 0, 'owner_id': d['environment_id']}}
        d['villages'] = {}
        for cat in ('grounds', 'regions', 'vegetation'):
            for item in d[cat].values():
                item['owner_id'] = d['environment_id']
                item['frame_id'] = fid
        d['grounds'][gid]['surface_version'] = 4
        doc = EnvironmentDocument(d)
        planner = EnvironmentGenerator()
        planner.generate(doc)
        # Mutate vegetation density only -> terrain tiles are cache hits, scatter tiles miss.
        changed = doc.edited(lambda x: x['vegetation'][gid].update(density=0.05))
        with patch.object(env_gen, 'tile_mesh', side_effect=AssertionError('should reuse cached terrain tile')):
            plan = planner.generate(changed)
        self.assertGreater(planner.metrics['terrain_reused'], 0)
        self.assertGreater(planner.metrics['scatter_generated'], 0)
        self.assertEqual(EnvironmentGenerator().generate(changed).hash, plan.hash)

    def test_road_support_caches_per_session_and_observes_mutation_outside(self):
        road = {'points': [[-20, 0, 0.06], [0, 0, 0.56], [12, 12, 1.26]], 'width': 4, 'sidewalk': 1, 'surface_version': 3}
        key_calls = []
        orig_key = road_support.key

        def spy_key(r):
            key_calls.append(1)
            return orig_key(r)

        with patch.object(road_support, 'key', spy_key):
            with road_support.support_session():
                d1, z1 = roads.support(road, 0.0, 0.0)
                d2, z2 = roads.support(road, 6.0, 6.0)
                d3, z3 = roads.support(road, -10.0, 5.0)
        self.assertEqual(1, len(key_calls))
        self.assertEqual((d1, z1), roads.support(road, 0.0, 0.0))
        self.assertAlmostEqual(0.0, d1, places=7)
        self.assertAlmostEqual(0.56, z1, places=7)
        self.assertGreater(d3, 0.0)

        # Outside session, in-place mutation is observed immediately.
        mutated = deepcopy(road)
        before = roads.support(mutated, 0.0, 0.0)
        mutated['points'][1][2] = 2.0
        after = roads.support(mutated, 0.0, 0.0)
        self.assertNotEqual(before, after)
        self.assertAlmostEqual(2.0, after[1], places=7)

    def test_utility_clearance_clipped_points_aabb_skip_equivalence(self):
        poly = [[0, 0], [4, 0], [4, 4], [0, 4]]
        tris = [
            [[1, 1, 2], [3, 1, 2], [2, 3, 5]],
            [[10, 10, 0], [12, 10, 0], [11, 12, 0]],
            [[-5, -5, 1], [-1, -5, 1], [-2, -1, 1]],
            [[3, 3, 0], [6, 3, 0], [3, 6, 3]],
        ]
        pts = list(clipped_points(poly, tris))
        self.assertTrue(pts)
        self.assertTrue(all(0 - 1e-9 <= p[0] <= 4 + 1e-9 and 0 - 1e-9 <= p[1] <= 4 + 1e-9 for p in pts))
        self.assertTrue(any(abs(p[2] - 5) < 1e-9 for p in pts))
        self.assertEqual([], list(clipped_points([[100, 100], [101, 100], [101, 101], [100, 101]], tris)))


if __name__ == '__main__':
    unittest.main()
