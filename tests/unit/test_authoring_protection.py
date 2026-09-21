"""Regression coverage for regeneration preserving committed authoring state."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))
from building_creator.application.services.building import BuildingService
from building_creator.core.blueprint.model import BuildingBlueprint
from building_creator.profiles.authoring import create_blueprint, compile_blueprint


class AuthoringProtectionTests(unittest.TestCase):
    def setUp(self):
        self.blueprint = create_blueprint(parameters={'vegetation.count': 0})
        self.service = BuildingService(None, None)

    def test_locked_openings_survive_floor_count_reduction(self):
        _, previous, _ = self.service.prepare(self.blueprint)
        document = self.blueprint.to_dict()
        windows = {key: component for key, component in document['components'].items()
                   if component['semantic'] == 'OPENING.WINDOW.RESIDENTIAL'}
        self.assertGreater(len(windows), 1)
        for stage in document['stage_graph']['nodes'].values():
            if stage['stage_type'] == 'OPENINGS':
                stage['state'] = 'LOCKED'
        document['parameters']['building.floor_count'] = 2
        compiled, plan, changes = self.service.prepare(BuildingBlueprint(document), previous)
        for component_id, component in windows.items():
            with self.subTest(component_id=component_id):
                self.assertEqual(component, compiled.to_dict()['components'][component_id])
                self.assertEqual(previous.by_id[component_id].payload['geometry'],
                                 plan.by_id[component_id].payload['geometry'])
        self.assertFalse(any(change.kind == 'DELETE' and change.component_id in windows
                             for change in changes.changes))

    def test_detach_updates_plan_state_without_regenerating_geometry(self):
        _, previous, _ = self.service.prepare(self.blueprint)
        document = self.blueprint.to_dict()
        component_id = next(key for key, component in document['components'].items()
                            if component['semantic'] == 'OPENING.WINDOW.RESIDENTIAL')
        document['components'][component_id]['state']['generation'] = 'DETACHED'
        compiled, plan, changes = self.service.prepare(BuildingBlueprint(document), previous)
        self.assertEqual('DETACHED', compiled.to_dict()['components'][component_id]['state']['generation'])
        self.assertEqual('DETACHED', plan.by_id[component_id].payload['component']['state']['generation'])
        self.assertEqual(previous.by_id[component_id].payload['geometry'], plan.by_id[component_id].payload['geometry'])
        self.assertTrue(any(change.component_id == component_id for change in changes.changes))
        # Subsequent ordinary regeneration must not reattach or alter the detached slot.
        changed = compiled.to_dict()
        changed['parameters']['material.color'] = [0.2, 0.3, 0.4, 1]
        _, next_plan, next_changes = self.service.prepare(BuildingBlueprint(changed), plan)
        self.assertEqual(plan.by_id[component_id], next_plan.by_id[component_id])
        self.assertFalse(any(change.component_id == component_id for change in next_changes.changes))

    def test_protected_door_clearance_survives_recompile(self):
        for axis, value in (('override', 'LOCKED_OVERRIDE'), ('lock', 'LOCKED'), ('generation', 'DETACHED')):
            with self.subTest(axis=axis):
                document = self.blueprint.to_dict()
                door = next(component for component in document['components'].values()
                            if component['semantic'] == 'OPENING.DOOR.MAIN')
                door['state'][axis] = value
                door['clearances'][0]['dimensions'] = [10, 20, 30]
                door['clearances'][0]['purpose'] = 'MAINTENANCE'
                compiled = compile_blueprint(BuildingBlueprint(document)).to_dict()
                self.assertEqual(door, compiled['components'][door['component_id']])

    def test_protected_fixture_ports_survive_recompile(self):
        for axis, value in (('override', 'OVERRIDDEN'), ('lock', 'LOCKED'), ('generation', 'DETACHED')):
            with self.subTest(axis=axis):
                document = self.blueprint.to_dict()
                fixture = next(component for component in document['components'].values()
                               if component['component_type'] == 'FIXTURE')
                fixture['state'][axis] = value
                fixture['ports'][0]['direction'] = [1, 0, 0]
                fixture['ports'][0]['capacity'] = {'flow': 20}
                compiled = compile_blueprint(BuildingBlueprint(document)).to_dict()
                self.assertEqual(fixture, compiled['components'][fixture['component_id']])


if __name__ == '__main__':
    unittest.main()
