"""Exact-response request validation and transactional worker assignment guards."""
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from building_creator.blender import compositor_background_response as response


class _Material:
    def as_pointer(self):
        return id(self)


class _Modifier(dict):
    __hash__ = object.__hash__


class _Object:
    pass


class BackgroundResponse(unittest.TestCase):
    def test_exact_requested_ev_is_not_rounded_to_calibration_points(self):
        for ev in (-16., -3.125, -.5, .03125, 1., 7.123456, 16.):
            selected, gain = response.exposure(ev)
            self.assertEqual(selected, ev)
            self.assertEqual(gain, 2. ** ev)
        for ev in (None, True, False, '1', 0., float('nan'), float('inf'), -16.01, 16.01):
            with self.subTest(ev=ev), self.assertRaises(ValueError):
                response.exposure(ev)

    def test_render_failure_restores_original_slots_groups_inputs_and_world(self):
        original = _Material(); replacement = _Material()
        slot = SimpleNamespace(link='DATA', material=original)
        obj = _Object(); obj.material_slots = [slot]
        group = object(); copied_group = object()
        modifier = _Modifier(Material=original); modifier.node_group = group
        world = object(); exposed_world = object()
        scene = SimpleNamespace(world=world)
        phases = []

        def render(role):
            phases.append(role)
            self.assertIs(scene.world, exposed_world)
            self.assertEqual(slot.link, 'OBJECT')
            self.assertIs(slot.material, replacement)
            self.assertIs(modifier.node_group, copied_group)
            self.assertIs(modifier['Material'], replacement)
            raise RuntimeError('native render failed')

        sources = SimpleNamespace(probe_geometry_nodes=lambda *args: copied_group)
        with patch.dict(sys.modules, {'building_creator.blender.compositor_sources': sources}), \
                patch.object(response, 'material_copy', return_value=replacement), \
                patch.object(response, 'world_copy', return_value=exposed_world):
            with self.assertRaisesRegex(RuntimeError, 'native render failed'):
                response.capture(scene, {obj: [original]}, {modifier: (group, {'Material': original})}, render, -.5)
        self.assertEqual(phases, ['EXPOSED_FULL'])
        self.assertIs(scene.world, world)
        self.assertEqual(slot.link, 'DATA')
        self.assertIs(slot.material, original)
        self.assertIs(modifier.node_group, group)
        self.assertIs(modifier['Material'], original)

    def test_bsdf_is_rejected_instead_of_converted_to_another_lighting_path(self):
        owner = SimpleNamespace(name_full='authored material')
        node = SimpleNamespace(type='BSDF_PRINCIPLED', mute=False, name='Principled')
        socket = SimpleNamespace(is_output=True, node=node, identifier='BSDF')
        with self.assertRaisesRegex(ValueError, 'Emission/Background'):
            response._RadianceSurface(owner, 'EMISSION').shader(socket)
