"""Reusing plans must not change identity, copied assets or protected output."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src'))
from building_creator.application.services.building import BuildingService
from building_creator.application.services.cache import PlanCache
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.application.services.preview import isolate_plan
from building_creator.generators.building import BuildingGenerator
from building_creator.profiles.authoring import create_blueprint
from building_creator.validation.plans import validate_plan


class PlanCachePreviewTests(unittest.TestCase):
    def blueprint(self):
        return create_blueprint('HOUSE',parameters={
            'building.floor_count':1,'facade.bays':1,'vegetation.count':0})

    def test_new_services_reuse_plan_and_changed_inputs_recompute(self):
        cache=PlanCache()
        blueprint=self.blueprint()
        original=BuildingGenerator.generate
        calls=[]
        def counted(generator,context):
            calls.append(context.blueprint.hash)
            return original(generator,context)
        with patch.object(BuildingGenerator,'generate',counted):
            first=BuildingService(None,Diagnostics(),cache=cache).prepare(blueprint)
            second=BuildingService(None,Diagnostics(enabled=False),cache=cache).prepare(blueprint)
            self.assertIs(first[1],second[1])
            self.assertEqual(1,len(calls))
            edited=blueprint.edited(lambda d:d['parameters'].update({'window.width':.5}))
            changed=BuildingService(None,Diagnostics(),cache=cache).prepare(edited)
            self.assertEqual(2,len(calls))
            self.assertNotEqual(first[1].hash,changed[1].hash)
        self.assertEqual(first[1:],second[1:])

    def test_preview_isolation_preserves_component_geometry_and_source(self):
        source,plan,_=BuildingService(None,Diagnostics()).prepare(self.blueprint())
        original=source.to_dict()
        preview,isolated,changes=isolate_plan(source,plan)
        self.assertNotEqual(source.building_id,preview.building_id)
        self.assertEqual(source.to_dict(),original)
        self.assertEqual(plan.components,isolated.components)
        self.assertEqual(preview.hash,isolated.input_hash)
        self.assertTrue(all(change.kind=='CREATE' for change in changes.changes))
        self.assertEqual(len(plan.components),len(changes.changes))
        validate_plan(preview,isolated)

    def test_cache_eviction_limits_and_clear(self):
        plan=BuildingService(None,Diagnostics()).prepare(self.blueprint())[1]
        cache=PlanCache(max_entries=2,max_components=len(plan.components)*2)
        cache.put('one',plan); cache.put('two',plan)
        self.assertIs(plan,cache.get('one'))
        cache.put('three',plan)
        self.assertIsNone(cache.get('two'))
        cache.clear()
        self.assertIsNone(cache.get('one'))
        undersized=PlanCache(max_components=1)
        undersized.put('large',plan)
        self.assertIsNone(undersized.get('large'))


if __name__=='__main__':
    unittest.main()
