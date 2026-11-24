import unittest

from building_creator.application.commands.environment import apply_expression
from building_creator.application.commands.vegetation_resources import attach
from building_creator.application.commands.village import capture, group_existing, merge
from building_creator.core.city import CityDocument
from building_creator.core.vegetation import KEY
from building_creator.generators.environment import EnvironmentGenerator, hillside
from test_vegetation_asset_resources import fixture as copied_prototypes
from test_village_vegetation_resources import fixture as family_environment


class EnvironmentExpressionTests(unittest.TestCase):
    def test_family_versions_keep_rows_extensions_and_stable_plan_ids(self):
        source, _, gid = family_environment()
        for version, schema in ((5, '1.2.0'), (6, '1.3.0')):
            with self.subTest(version=version):
                def select_family(data):
                    data['resource_version'] = version
                    settings = data['vegetation'][gid]
                    settings['resource_version'] = version
                    settings['extensions'][KEY]['version'] = schema
                env = source.edited(select_family)
                before = env.dumps()
                real = apply_expression(env, 'SCENE', 'REALISTIC')
                self.assertEqual(version, real.data['resource_version'])
                self.assertEqual(env.data['vegetation'], real.data['vegetation'])
                self.assertEqual(env.data['grounds'], real.data['grounds'])
                self.assertEqual(env.data['seed'], real.data['seed'])
                plans = [EnvironmentGenerator().generate(doc) for doc in (env, real)]
                self.assertEqual(plans[0].by_id.keys(), plans[1].by_id.keys())
                scatters = [entry for entry in plans[1].components if entry.geometry_value('kind') == 'ENV_SCATTER']
                self.assertTrue(scatters)
                for entry in scatters:
                    self.assertEqual('REALISTIC', entry.geometry_value('expression'))
                    self.assertEqual(version, entry.geometry_value('resource_version'))
                    self.assertEqual(plans[0].by_id[entry.component_id].geometry_value('groups'), entry.geometry_value('groups'))
                self.assertIs(real, apply_expression(real, 'SCENE', 'REALISTIC'))
                self.assertEqual(before, env.dumps())

    def test_selecting_one_village_preserves_other_village_and_its_plan(self):
        env, city, _ = family_environment()
        grouped, city, first = group_existing(env, city, 'First')
        preset = capture(grouped, city, first, {})
        both, _, _, second = merge(grouped, city, preset, [100, 0, 0])
        protected = both.edited(lambda data: data['villages'][second].update(locked=True))
        desired = apply_expression(protected, first, 'REALISTIC')
        self.assertEqual('ANIME', desired.data['expression'])
        self.assertEqual('REALISTIC', desired.data['villages'][first]['expression'])
        self.assertEqual(protected.data['villages'][second], desired.data['villages'][second])
        self.assertEqual(protected.data['vegetation'], desired.data['vegetation'])
        plans = [EnvironmentGenerator().generate(doc) for doc in (protected, desired)]
        self.assertEqual(plans[0].by_id.keys(), plans[1].by_id.keys())
        untouched = [entry for entry in plans[0].components if entry.component.get('owner_id') == second]
        self.assertTrue(untouched)
        for entry in untouched:
            self.assertEqual(entry.hash, plans[1].by_id[entry.component_id].hash)
        with self.assertRaisesRegex(ValueError, second):
            apply_expression(protected, 'SCENE', 'REALISTIC')
        with self.assertRaisesRegex(ValueError, 'missing-village'):
            apply_expression(protected, 'missing-village', 'REALISTIC')

    def test_explicit_upgrade_of_archived_resources_preserves_copied_slots(self):
        env = hillside(32, road=False)
        gid = next(iter(env.data['grounds']))
        def legacy(data):
            data['resource_version'] = 2
            data['vegetation'][gid]['resource_version'] = 2
        old = env.edited(legacy)
        refreshed = apply_expression(old, 'SCENE', old.data['expression'])
        self.assertEqual(4, refreshed.data['resource_version'])
        self.assertEqual(4, refreshed.data['vegetation'][gid]['resource_version'])
        grouped, _, _ = group_existing(old, CityDocument(), 'Copied plants')
        copied = attach(grouped, {gid: copied_prototypes(2)})
        kept = apply_expression(copied, 'SCENE', 'ANIME')
        self.assertEqual(copied.data['vegetation'], kept.data['vegetation'])
        before = kept.dumps()
        with self.assertRaisesRegex(ValueError, gid):
            apply_expression(kept, 'SCENE', 'REALISTIC')
        self.assertEqual(before, kept.dumps())
