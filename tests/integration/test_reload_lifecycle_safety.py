"""Native lifecycle must not materialize unchanged scene settings."""
import unittest
import bpy
from building_creator.blender import runtime

class ReloadLifecycleSafetyTests(unittest.TestCase):
    def test_inactive_city_is_not_written_and_active_preview_is_reset(self):
        scene=bpy.data.scenes.new('reload-lifecycle-isolated')
        try:
            self.assertFalse(scene.bc_city.active)
            self.assertNotIn('active', scene.bc_city.keys())
            runtime.lifecycle()
            self.assertNotIn('active', scene.bc_city.keys())
            scene.bc_city.active=True
            runtime.lifecycle()
            self.assertFalse(scene.bc_city.active)
            self.assertIn('active',scene.bc_city.keys())
        finally:
            bpy.data.scenes.remove(scene)
