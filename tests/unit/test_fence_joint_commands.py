"""Authoring and preservation contracts for independent fence panel joints."""
import unittest
from unittest.mock import patch

from building_creator.application.commands.fences import propose
from building_creator.application.commands.fence_asset_replace import propose as replace_asset
from building_creator.core.fence_assets import KEY as ASSETS
from building_creator.core.fences import INTEGRAL_VERSION, ordered_edges
from test_fence_asset_candidates import fixture as copied_panel
from test_fences import create, fixture


class JointCommandTests(unittest.TestCase):
    def test_default_bytes_create_all_and_explicit_mixed_edge_round_trip(self):
        env, city, parcel_id, site_id = fixture()
        legacy = create(env, city, parcel_id, site_id)
        self.assertFalse(legacy['blocked'], legacy['report']['reasons'])
        fence = legacy['report']['after']
        ids = [fence['fence_id'], *fence['edges'], fence['gate']['gate_id']]
        with patch('building_creator.application.commands.fences.new_id', side_effect=ids):
            explicit = create(env, city, parcel_id, site_id, joint_style='SEPARATE')
        self.assertEqual(legacy['environment'].dumps(), explicit['environment'].dumps())

        full = create(env, city, parcel_id, site_id, joint_style='INTEGRAL')
        self.assertFalse(full['blocked'], full['report']['reasons'])
        self.assertEqual(INTEGRAL_VERSION, full['environment'].data['version'])
        self.assertEqual(set(full['report']['after']['edges']), set(full['report']['joint_changes']))

        options = dict(edge=1, scope='EDGE', gate_kind='KEEP', sample=lambda point: 0)
        mixed = propose(legacy['environment'], city, parcel_id, 'EDIT', joint_style='INTEGRAL', **options)
        self.assertFalse(mixed['blocked'], mixed['report']['reasons'])
        edge_id = ordered_edges(env.data['parcels'][parcel_id], fence)[1][0]
        self.assertEqual({edge_id: ('SEPARATE','INTEGRAL')}, mixed['report']['joint_changes'])
        for eid, edge in mixed['report']['after']['edges'].items():
            if eid != edge_id:
                self.assertEqual(fence['edges'][eid], edge)
        kept = propose(mixed['environment'], city, parcel_id, 'EDIT', scope='ALL',
                       gate_kind='KEEP', sample=lambda point: 0)
        self.assertFalse(kept['blocked'], kept['report']['reasons'])
        self.assertEqual(mixed['report']['after'], kept['report']['after'])
        restored = propose(kept['environment'], city, parcel_id, 'EDIT', joint_style='SEPARATE', **options)
        self.assertFalse(restored['blocked'], restored['report']['reasons'])
        self.assertEqual(fence, restored['report']['after'])

    def test_active_or_historical_copy_blocks_only_the_affected_edge(self):
        env, city, parcel_id, site_id = fixture()
        legacy = create(env, city, parcel_id, site_id)
        fence = legacy['report']['after']
        fid = fence['fence_id']
        edge_id = ordered_edges(env.data['parcels'][parcel_id], fence)[1][0]
        part = next(p for p in legacy['report']['parts'] if p['edge_id'] == edge_id and p['role'] == 'PANEL')
        record, _ = copied_panel(part['length'])
        bound = replace_asset(legacy['environment'], city, fid, part['part_id'], record)
        self.assertFalse(bound['blocked'], bound['report']['reasons'])
        retired = replace_asset(bound['environment'], city, fid, part['part_id'], None)
        self.assertFalse(retired['blocked'], retired['report']['reasons'])
        options = dict(scope='EDGE', gate_kind='KEEP', sample=lambda point: 0, joint_style='INTEGRAL')
        for source in (bound['environment'], retired['environment']):
            raw = source.dumps()
            blocked = propose(source, city, parcel_id, 'EDIT', edge=1, **options)
            self.assertTrue(blocked['blocked'])
            self.assertIn(part['part_id'], ' '.join(blocked['report']['reasons']))
            self.assertEqual(raw, blocked['environment'].dumps())
            other = propose(source, city, parcel_id, 'EDIT', edge=2, **options)
            self.assertFalse(other['blocked'], other['report']['reasons'])
            self.assertEqual(source.data['fences'][fid]['extensions'][ASSETS],
                             other['report']['after']['extensions'][ASSETS])

    def test_cached_integral_and_copied_panels_follow_preview_and_village_expression(self):
        from building_creator.generators.environment import EnvironmentGenerator
        env, city, parcel_id, site_id = fixture()
        result = create(env, city, parcel_id, site_id, joint_style='INTEGRAL')
        self.assertFalse(result['blocked'], result['report']['reasons'])
        fence = result['report']['after']
        parts = result['report']['parts']
        built_in = next(p for p in parts if p.get('joint_style') == 'INTEGRAL')
        target = next(p for p in parts if p['role'] == 'PANEL' and 'joint_style' not in p)
        record, _ = copied_panel(target['length'])
        bound = replace_asset(result['environment'], city, fence['fence_id'], target['part_id'], record)
        self.assertFalse(bound['blocked'], bound['report']['reasons'])
        source = bound['environment']
        owner = fence['owner_id']
        original = source.data['villages'][owner]['expression']
        alternate = 'REALISTIC' if original == 'ANIME' else 'ANIME'
        edited = source.edited(lambda d: d['villages'][owner].update(expression=alternate))
        targets = {built_in['part_id'], target['part_id']}

        def panel_states(plan):
            return {entry.geometry_value('fence_part'):
                    (entry.geometry_value('expression'), entry.geometry_value('blockout'), entry.hash)
                    for entry in plan.components if entry.geometry_value('fence_part') in targets}

        generator = EnvironmentGenerator()
        for document, expression, blockout in ((source, original, True), (source, original, False),
                                                (edited, alternate, False)):
            states = panel_states(generator.generate(document, blockout=blockout))
            self.assertEqual(targets, set(states))
            self.assertEqual({(expression, blockout)}, {state[:2] for state in states.values()})
        self.assertEqual(states, panel_states(EnvironmentGenerator().generate(edited)))

    def test_unknown_joint_cannot_be_published_as_editable_village_preset(self):
        from building_creator.application.commands.village import capture
        from building_creator.core.environment import EnvironmentDocument
        env, city, parcel_id, site_id = fixture()
        result = create(env, city, parcel_id, site_id, joint_style='INTEGRAL')
        self.assertFalse(result['blocked'], result['report']['reasons'])
        raw = result['environment'].to_dict()
        fence = raw['fences'][result['report']['fence_id']]
        next(iter(fence['edges'].values()))['joint_style'] = 'FUTURE_JOINT'
        readonly = EnvironmentDocument(raw)
        self.assertTrue(readonly.read_only)
        with self.assertRaises(ValueError):
            capture(readonly, city, fence['owner_id'], {})
        self.assertEqual(raw, readonly.to_dict())
