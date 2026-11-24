import unittest
from unittest.mock import patch

import bpy

from building_creator.blender import environment_runtime
from building_creator.blender.adapters.environment_city import EnvironmentCityAdapter
from building_creator.blender.village_runtime import inventory
from building_creator.operators import environment


class CommercialDraftRollback(unittest.TestCase):
    def test_persist_failure_discards_starter_resources_and_keeps_unrelated_orphan(self):
        scene = bpy.data.scenes.new('Commercial rollback test')
        window = bpy.context.window
        original_scene = window.scene
        original_regions = environment_runtime._development_regions
        foreign = []
        try:
            window.scene = scene
            environment_runtime._development_regions = frozenset(('COMMERCIAL',))
            scene.bc_environment.development_kind = 'COMMERCIAL'
            scene.bc_environment.size = 128.
            operation = bpy.ops.building_creator.environment
            self.assertEqual({'FINISHED'}, operation(action='PREVIEW'))
            before = inventory()
            persist = EnvironmentCityAdapter.persist

            def fail_after_persist(adapter, document, plan):
                persist(adapter, document, plan)
                foreign.append(bpy.data.materials.new('Unrelated unsaved material'))
                raise RuntimeError('Injected after starter and environment persistence')

            with patch.object(EnvironmentCityAdapter, 'persist', fail_after_persist):
                self.assertEqual({'CANCELLED'}, operation(action='APPLY'))
            self.assertEqual(1, len(foreign))
            before['materials'].add(foreign[0].as_pointer())
            self.assertEqual(before, inventory())
            for key in ('bc_city_document', 'bc_environment_document', 'bc_environment_plan'):
                self.assertNotIn(key, scene)
        finally:
            environment.cancel_all()
            window.scene = original_scene
            environment_runtime._development_regions = original_regions
            for material in foreign:
                bpy.data.materials.remove(material)
            bpy.data.scenes.remove(scene)
