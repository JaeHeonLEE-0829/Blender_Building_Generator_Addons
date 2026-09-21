"""Profile precedence, safe rules and deterministic distribution contracts."""
from copy import deepcopy
from pathlib import Path
import random
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))
from building_creator.core.profile import resolve_profiles, resolve_parameters, validate_parameter
from building_creator.core.rules import evaluate_condition, apply_rules, RuleError
from building_creator.core.distribution import (
    evaluate_curve, evaluate_distribution, apply_distributions, DistributionError)


def profile(number, kind='UNIVERSAL', **values):
    result = dict(profile_id=f'prof_00000000-0000-4000-8000-{number:012d}', version='1.0.0',
                  kind=kind, priority=100, enabled=True, display_name='Test',
                  parameters={'building.height': number}, capabilities=['ROOF_FLAT'])
    result.update(values)
    return result


def rule(number, actions, **values):
    result = dict(rule_id=f'rule_{number}', version='1.0.0', priority=number,
                  enabled=True, condition={'literal': True}, actions=actions)
    result.update(values)
    return result


class ProfileTests(unittest.TestCase):
    def test_composition_provenance_and_explicit_override_precedence(self):
        universal = profile(1, stage_configuration=[{'stage_type': 'ROOF', 'enabled': True, 'order': 3}],
                            rule_refs=['rule_a'], asset_preferences={'roof': 'flat'})
        house = profile(2, 'BUILDING_TYPE', capabilities=['ROOF_PITCHED'],
                        stage_configuration=[{'stage_type': 'ROOF', 'enabled': False}],
                        rule_refs=['rule_a', 'rule_b'])
        user = profile(3, 'USER')
        inputs = [user, universal, house]
        before = deepcopy(inputs)
        resolved = resolve_profiles(inputs, parameters={'building.height': 8},
                                    component_overrides={'building.height': 9},
                                    property_overrides={'building.height': 10})
        self.assertEqual(10, resolved.parameters['building.height'])
        self.assertEqual([1, 2, 3, 8, 9, 10], [s.value for s in resolved.provenance['building.height']])
        self.assertEqual('PROPERTY_OVERRIDE', resolved.provenance['building.height'][-1].source)
        self.assertEqual(('ROOF_FLAT', 'ROOF_PITCHED'), resolved.capabilities)
        self.assertEqual({'stage_type': 'ROOF', 'enabled': False, 'order': 3}, resolved.stage_configuration[0])
        self.assertEqual(('rule_a', 'rule_b'), resolved.rule_refs)
        self.assertEqual(before, inputs)

    def test_peer_priority_stable_ties_and_version_selection(self):
        a, b = profile(1), profile(2)
        self.assertEqual(resolve_profiles([a, b]), resolve_profiles([b, a]))
        stack = [dict(profile_id=a['profile_id'], version='1.0.0', enabled=True, priority=400),
                 dict(profile_id=b['profile_id'], version='1.0.0', enabled=True, priority=200)]
        self.assertEqual(1, resolve_profiles([a, b], stack=stack).parameters['building.height'])
        old = dict(a, version='0.9.0')
        with self.assertRaises(ValueError):
            resolve_profiles([a, old])
        self.assertEqual(1, resolve_profiles([a, old], stack=stack[:1]).parameters['building.height'])
        stack[0]['version'] = '9.0.0'
        with self.assertRaisesRegex(ValueError, 'Unavailable'):
            resolve_profiles([a], stack=stack[:1])

    def test_metadata_validation_preservation_and_defaults(self):
        metadata = {'key': 'building.height', 'type': 'FLOAT', 'default': 3, 'minimum': 1,
                    'maximum': 100, 'affects': ['GEOMETRY'], 'preview_policy': 'LIVE_PROXY',
                    'localization_key': 'height'}
        result = resolve_parameters([metadata], [('USER', {'building.height': 20})])
        self.assertEqual(20, result.values['building.height'])
        self.assertEqual(metadata, result.metadata['building.height'])
        self.assertEqual('DEFAULT', result.provenance['building.height'][0].source)
        for value in (True, -1, 101, float('nan'), '20'):
            with self.assertRaises(ValueError):
                validate_parameter(metadata, value)
        self.assertEqual([1, 0, 0], validate_parameter(dict(metadata, type='COLOR'), [1, 0, 0]))
        with self.assertRaises(ValueError):
            validate_parameter(dict(metadata, type='VECTOR3'), [1, 2])
        self.assertEqual('RED', validate_parameter(dict(metadata, type='ENUM', enum_values=['RED']), 'RED'))
        with self.assertRaises(ValueError):
            validate_parameter(dict(metadata, type='ASSET_REF'), 'bad')


class RulesTests(unittest.TestCase):
    def test_all_comparison_and_boolean_operators(self):
        context = {'building': {'floor': 5}, 'building.tags': ['service', 'roof']}
        expressions = [
            {'eq': [{'ref': 'building.floor'}, 5]}, {'ne': [5, 3]}, {'gt': [5, 3]},
            {'gte': [5, 5]}, {'lt': [3, 5]}, {'lte': [3, 3]},
            {'in': ['roof', {'ref': 'building.tags'}]}, {'between': [5, 1, 9]},
            {'not': {'literal': False}}, {'any': [{'literal': False}, {'literal': True}]}]
        self.assertTrue(evaluate_condition({'all': expressions}, context))
        self.assertFalse(evaluate_condition({'eq': [1, 2]}, {}))
        with self.assertRaisesRegex(RuleError, 'Missing'):
            evaluate_condition({'eq': [{'ref': 'unknown.value'}, 1]}, {})

    def test_bounded_no_eval_and_invalid_unvisited_branches(self):
        expression = {'literal': True}
        for _ in range(40):
            expression = {'not': expression}
        with self.assertRaisesRegex(RuleError, 'budget'):
            evaluate_condition(expression, {})
        with self.assertRaises(RuleError):
            evaluate_condition({'all': [{'literal': False}, {'python': 'exit()'}]}, {})
        with self.assertRaises(RuleError):
            evaluate_condition({'eq': [{'ref': 'os.__class__'}, 1]}, {})

    def test_all_actions_and_rule_order(self):
        context = {'building.value': 2, 'building.tags': ['a']}
        actions = [dict(op='ADD', target='building.value', value=3),
                   dict(op='MULTIPLY', target='building.value', value=4),
                   dict(op='MIN', target='building.value', value=18),
                   dict(op='MAX', target='building.value', value=19),
                   dict(op='ENABLE', target='building.enabled'),
                   dict(op='DISABLE', target='building.disabled'),
                   dict(op='SELECT_VARIANT', target='building.variant', value='brick'),
                   dict(op='ADD_TAG', target='building.tags', value='b'),
                   dict(op='REMOVE_TAG', target='building.tags', value='a')]
        result = apply_rules([rule(2, actions), rule(1, [dict(op='SET', target='building.value', value=2)])], context)
        self.assertEqual(19, result.values['building.value'])
        self.assertEqual(['b'], result.values['building.tags'])
        self.assertTrue(result.values['building.enabled'])
        self.assertFalse(result.values['building.disabled'])
        self.assertEqual('brick', result.values['building.variant'])
        self.assertEqual(('rule_1', 'rule_2'), result.applied_rules)
        self.assertEqual(2, context['building.value'])
        with self.assertRaises(RuleError):
            apply_rules([rule(1, [dict(op='ADD', target='building.value', value=True)])], context)


class DistributionTests(unittest.TestCase):
    def test_all_curve_kinds_and_seed_noninterference(self):
        values = {'CONSTANT': 1, 'LINEAR': .25, 'INVERSE_LINEAR': .75,
                  'EASE_IN': .0625, 'EASE_OUT': .4375, 'S_CURVE': .15625,
                  'U_CURVE': .25, 'STEP': 0, 'PERIODIC': 1}
        for kind, expected in values.items():
            with self.subTest(kind=kind):
                self.assertAlmostEqual(expected, evaluate_curve({'type': kind}, .25))
        self.assertEqual(1, evaluate_curve({'type': 'BELL'}, .5))
        state = random.getstate()
        for kind in ('NOISE', 'CLUSTER'):
            curve = {'type': kind}
            a = evaluate_curve(curve, .31, seed=17)
            self.assertEqual(a, evaluate_curve(curve, .31, seed=17))
            self.assertNotEqual(a, evaluate_curve(curve, .31, seed=18))
            self.assertTrue(0 <= a <= 1)
        self.assertEqual(state, random.getstate())
        self.assertEqual(.5, evaluate_curve({'type': 'PAINTED_MASK', 'parameters': {'samples': [0, 1, 0]}}, .25))

    def test_bezier_handles_and_segment_modes(self):
        curve = {'type': 'CUSTOM_BEZIER', 'points': [
            {'x': 0, 'y': 0, 'handle_right': [1/3, 1]},
            {'x': 1, 'y': 1, 'handle_left': [2/3, 1]}]}
        self.assertAlmostEqual(.875, evaluate_curve(curve, .5))
        curve['points'][0]['interpolation'] = 'LINEAR'
        self.assertEqual(.5, evaluate_curve(curve, .5))
        curve['points'][0]['interpolation'] = 'CONSTANT'
        self.assertEqual(0, evaluate_curve(curve, .5))
        self.assertEqual(1, evaluate_curve(curve, 1))
        with self.assertRaises(DistributionError):
            evaluate_curve({'type': 'CUSTOM_BEZIER', 'points': [{'x': 0, 'y': 0}, {'x': 0, 'y': 1}]}, .5)

    def test_strength_blend_mask_and_sequence(self):
        context = {'facade.u': .25, 'facade.density': .5}
        distribution = dict(distribution_id='dist_1', input_ref='facade.u', output_ref='facade.density',
                            curve={'type': 'LINEAR'}, strength=.5, blend_mode='REPLACE')
        expected = {'REPLACE': .375, 'ADD': .625, 'MULTIPLY': .3125, 'MIN': .375, 'MAX': .5}
        for mode, value in expected.items():
            distribution['blend_mode'] = mode
            self.assertEqual(value, evaluate_distribution(distribution, context))
            self.assertEqual(.5, evaluate_distribution(dict(distribution, strength=0), context))
        masked = dict(distribution, mask_rule_id='mask')
        self.assertEqual(.5, evaluate_distribution(masked, context, mask_rules={'mask': {'condition': {'literal': False}}}))
        with self.assertRaises(DistributionError):
            evaluate_distribution(masked, context)
        first = dict(distribution, blend_mode='ADD', strength=1)
        second = dict(first, distribution_id='dist_2')
        self.assertEqual(1, apply_distributions([first, second], context)['facade.density'])
        self.assertEqual(.5, context['facade.density'])

    def test_malformed_parameters_are_rejected(self):
        for curve in ({'type': 'PAINTED_MASK'}, {'type': 'NOISE', 'parameters': {'octaves': 100}},
                      {'type': 'BELL', 'parameters': {'width': 0}}, {'type': 'UNSAFE'},
                      {'type': 'LINEAR', 'parameters': {'domain_max': 0}}):
            with self.subTest(curve=curve), self.assertRaises(DistributionError):
                evaluate_curve(curve, .5)


if __name__ == '__main__':
    unittest.main()
