import math
import unittest
from collections import Counter
from copy import deepcopy

from building_creator.application.commands.fences import propose
from building_creator.assets.fence_kits import KITS, resolve
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.fences import access, layout, ordered_edges, sample_points, validate_parts
from building_creator.generators.fences import geometry
from test_fences import create, fixture


class IntegralFencePanelsTests(unittest.TestCase):
    def test_translated_max_pitch_keeps_actual_ports_and_rejects_oversize(self):
        # Adding the exact 2.5 m pitch to a translated start rounds the end
        # onto 10.5. Subtracting the two stored XY endpoints yields >2.5.
        start = math.nextafter(8., 0.)
        end = start + 2.5
        span = end - start
        self.assertGreater(span, 2.5)
        part = {'role': 'PANEL', 'part_id': 'test-panel', 'kit': 'WOOD',
                'height': 1.2, 'material': 'LIGHT', 'mode': 'FOLLOW',
                'joint_style': 'INTEGRAL', 'a': [start, 1.], 'b': [end, 1.],
                'panel_end': [end-.2, 1.], 'length': span,
                'design_pitch': 2.5, 'station_scale': 32.}
        mesh = geometry(part, [0.]*14)
        self.assertEqual(end, max(v[0] for v in mesh['vertices']))
        asset = mesh['boundary_asset']
        self.assertEqual(span, asset['ports'][-1]['transform']['position'][0])
        self.assertEqual(2.5, asset['size_range']['max'][0])
        # Even the first representable oversized design is not a legal pitch.
        with self.assertRaisesRegex(ValueError, 'maximum_size'):
            geometry(dict(part, design_pitch=math.nextafter(2.5, math.inf)), [0.]*14)
        with self.assertRaisesRegex(ValueError, '포트 거리'):
            geometry(dict(part, b=[end+.00001, 1.], panel_end=[end-.2+.00001, 1.]), [0.]*14)
        with self.assertRaisesRegex(ValueError, 'maximum_size'):
            resolve('WOOD', 'PANEL', span, 1.2, joint_style='INTEGRAL')

    def test_stable_layout_selection_and_28_repeaters_with_a_gate(self):
        environment, city, parcel_id, site_id = fixture(width=15, depth=13)
        original = create(environment, city, parcel_id, site_id)
        self.assertFalse(original['blocked'], original['report'])
        before = original['report']['parts']
        fence_id = original['report']['fence_id']
        result = original
        for edge in (0, 2, 3):
            result = propose(result['environment'], city, parcel_id, 'EDIT', edge=edge,
                             scope='EDGE', gate_kind='KEEP', joint_style='INTEGRAL',
                             sample=lambda q: 0)
            self.assertFalse(result['blocked'], result['report'])
        document = EnvironmentDocument.loads(result['environment'].dumps())
        fence = document.data['fences'][fence_id]
        after = layout(document.data, fence)
        access(document.data, fence, after)
        self.assertEqual(result['environment'].dumps(), document.dumps())
        self.assertEqual('1.49.0', document.data['version'])
        self.assertEqual(original['report']['after']['gate']['gate_id'], fence['gate']['gate_id'])
        counts = Counter(part['role'] for part in after)
        self.assertEqual(28, counts['PANEL'] + counts['POST'] + counts['END'])
        self.assertEqual((4, 1), (counts['CORNER'], counts['SWING']))
        by_id = {part['part_id']: part for part in after}
        old_posts = [p for p in before if p['role'] == 'POST']
        integrated = [p for p in after if p.get('joint_style') == 'INTEGRAL']
        replaced = set()
        for panel in integrated:
            matches = [p for p in old_posts if p['edge_id'] == panel['edge_id']
                       and p['a'] == panel['panel_end'] and p['b'] == panel['b']]
            self.assertEqual(1, len(matches))
            replaced.add(matches[0]['part_id'])
            self.assertEqual(14, len(fence['samples'][panel['part_id']]))
        self.assertEqual(len(integrated), len(replaced))
        self.assertEqual(replaced, {p['part_id'] for p in before} - set(by_id))
        for old in before:
            if old['part_id'] in by_id and 'joint_style' not in by_id[old['part_id']]:
                self.assertEqual(old, by_id[old['part_id']])
        legacy = document.to_dict()
        legacy['version'] = '1.48.0'
        with self.assertRaisesRegex(ValueError, '1.49'):
            EnvironmentDocument(legacy)

    def test_authored_port_bounds_and_measured_integral_pier_for_three_kits(self):
        environment, city, pid, sid = fixture()
        original = create(environment, city, pid, sid)
        fence = deepcopy(original['report']['after'])
        eid, edge = ordered_edges(environment.data['parcels'][pid], fence)[1]
        edge['joint_style'] = 'INTEGRAL'
        physical = layout(environment.data, fence)
        part = next(p for p in physical if p['edge_id'] == eid and 'joint_style' in p)
        for kit in KITS:
            for mode in ('STEP', 'FOLLOW'):
                with self.subTest(kit=kit, mode=mode):
                    panel = dict(part, kit=kit, mode=mode)
                    samples = [.02*x + .04*y for x, y in sample_points(panel)]
                    validate_parts({'samples': {panel['part_id']: samples}}, [panel])
                    mesh = geometry(panel, samples)
                    asset = mesh['boundary_asset']
                    self.assertEqual('1.1.0', asset['binding']['asset_version'])
                    self.assertEqual([0, panel['length']], [p['transform']['position'][0] for p in asset['ports']])
                    self.assertEqual([.5, 2.5], [asset['size_range'][k][0] for k in ('min', 'max')])
                    # The first solid is a single closed, stepped footing and pier
                    # with a bevel at its top. Both end faces span its full depth.
                    body = mesh['vertices'][:16]
                    faces = mesh['faces'][:10]
                    incidence = Counter(tuple(sorted((i, j))) for face in faces
                                        for i, j in zip(face, face[1:] + face[:1]))
                    self.assertEqual({2}, set(incidence.values()))
                    self.assertEqual(set(range(16)), {i for face in faces for i in face})
                    ux, uy = ((b-a)/panel['length'] for a, b in zip(panel['a'], panel['b']))
                    along = lambda v: (v[0]-panel['a'][0])*ux + (v[1]-panel['a'][1])*uy
                    across = lambda v: -(v[0]-panel['a'][0])*uy + (v[1]-panel['a'][1])*ux
                    self.assertAlmostEqual(0, min(map(along, mesh['vertices'])))
                    self.assertAlmostEqual(panel['length'], max(map(along, mesh['vertices'])))
                    self.assertAlmostEqual(.2, max(map(across, body)) - min(map(across, body)))
                    self.assertAlmostEqual(min(samples)-.15, min(v[2] for v in body))
                    self.assertAlmostEqual(max(samples[7:])+panel['height']+.06, max(v[2] for v in body))
                    shoulder = panel['length']-.2
                    upper = [v for v in body if v[2] > max(samples)+.4]
                    self.assertAlmostEqual(shoulder, min(map(along, upper)))
                    self.assertAlmostEqual(panel['length'], max(map(along, upper)))
                    self.assertEqual('1.0.0', resolve(kit, 'PANEL', 1.7, 1.2)['binding']['asset_version'])
                    resolve(kit, 'PANEL', 2.5, 1.2, joint_style='INTEGRAL')
                    with self.assertRaises(ValueError):
                        resolve(kit, 'PANEL', 2.51, 1.2, joint_style='INTEGRAL')
                    samples[-1] += 1.0
                    with self.assertRaises(ValueError):
                        validate_parts({'samples': {panel['part_id']: samples}}, [panel])

    def test_shared_or_routed_edges_and_missing_pier_contact_block(self):
        env, city, pid, sid = fixture()
        fence = deepcopy(create(env, city, pid, sid)['report']['after'])
        edge = next(iter(fence['edges'].values()))
        edge['joint_style'] = 'INTEGRAL'
        with self.assertRaisesRegex(ValueError, '공유'):
            layout(env.data, {**fence, 'shared': {'members': []}})
        edge['identity_fence_id'] = fence['fence_id']
        with self.assertRaisesRegex(ValueError, '재대응'):
            layout(env.data, fence)
        del edge['identity_fence_id']
        part = next(p for p in layout(env.data, fence) if 'joint_style' in p)
        with self.assertRaisesRegex(ValueError, '접지'):
            validate_parts({'samples': {part['part_id']: [0]*7}}, [part])
