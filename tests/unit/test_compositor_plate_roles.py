"""Verify render-state equivalence and restoration for every physical capture role."""
from types import SimpleNamespace
import unittest

from building_creator.blender.compositor_worker import _capture_visible_plates


class PlateRoles(unittest.TestCase):
    def test_physical_passes_and_coverage(self):
        for transparent in (False, True):
            for all_hidden in (False, True):
                with self.subTest(transparent=transparent, all_hidden=all_hidden):
                    scene = SimpleNamespace(render=SimpleNamespace(film_transparent=transparent))
                    objects = [SimpleNamespace(hide_render=all_hidden), SimpleNamespace(hide_render=True)]
                    passes = {}
                    calls = []

                    def render(role):
                        state = (scene.render.film_transparent, objects[0].hide_render)
                        calls.append(state)
                        passes[role] = dict(state=state)

                    _capture_visible_plates(scene, objects, render, passes)
                    self.assertEqual(passes['FULL']['state'], (transparent, all_hidden))
                    self.assertEqual(passes['FULL_COVERAGE']['state'], (True, all_hidden))
                    self.assertEqual(passes['BACKGROUND']['state'], (transparent, True))
                    self.assertEqual(passes['BG_COVERAGE']['state'], (True, True))
                    self.assertEqual(len(calls), len(set(calls)))
                    self.assertEqual(len(passes), len({id(p) for p in passes.values()}))
                    self.assertEqual(transparent, scene.render.film_transparent)
                    self.assertEqual([all_hidden, True], [ob.hide_render for ob in objects])

    def test_renderer_failure_restores_film_and_user_visibility(self):
        for fail_at in ('FULL', 'FULL_COVERAGE', 'BACKGROUND', 'BG_COVERAGE'):
            with self.subTest(phase=fail_at):
                scene = SimpleNamespace(render=SimpleNamespace(film_transparent=False))
                objects = [SimpleNamespace(hide_render=False), SimpleNamespace(hide_render=True)]
                passes = {}
                def render(role):
                    if role == fail_at:
                        raise RuntimeError(role)
                    passes[role] = {}
                with self.assertRaisesRegex(RuntimeError, fail_at):
                    _capture_visible_plates(scene, objects, render, passes)
                self.assertFalse(scene.render.film_transparent)
                self.assertEqual([False, True], [ob.hide_render for ob in objects])
