import copy
import pickle
import unittest
from unittest.mock import patch

from building_creator.core.contracts.generation import GenerationPlan, PlannedComponent, PlanDiffService
from building_creator.validation.reconciliation import reconcile


class PlanIdentityIndexTest(unittest.TestCase):
    def test_edit_guard_work_copy_independence_and_transport(self):
        def entry(i, variant=0):
            return PlannedComponent.create(
                {"component_id": str(i), "state": {"generation": "GENERATED"}},
                {"variant": variant},
            )

        count = 64
        sources = [entry(i) for i in range(count)]
        desired = GenerationPlan("owner", "new", (*sources[1:-1], entry(count - 1, 1), entry(count)))
        expected = {part.component_id: part for part in sources}
        expected_changes = {
            part.component_id for part in desired.components
            if part.component_id not in expected or part.hash != expected[part.component_id].hash
        }
        original_get = PlannedComponent.__getattribute__
        identity_reads = []

        def count_identity(part, name):
            if name == "component_id":
                identity_reads.append(id(part))
            return original_get(part, name)

        with patch.object(PlannedComponent, "__getattribute__", count_identity):
            previous = GenerationPlan("owner", "old", sources)
            self.assertEqual(len(identity_reads), count)
            keys = tuple(expected)
            for key in keys:
                self.assertIn(key, previous.component_index)
                self.assertIs(previous.component_index[key], expected[key])
            self.assertEqual(len(identity_reads), count)
        sources.clear()
        changed = {
            part.component_id for part in desired.components
            if part.component_id not in previous.component_index
            or part.hash != previous.component_index[part.component_id].hash
        }
        self.assertEqual(changed, expected_changes)
        self.assertEqual(changed, {str(count - 1), str(count)})
        self.assertEqual(previous.component_index.keys() - desired.component_index.keys(), {"0"})
        delta = PlanDiffService().diff(previous, desired)
        self.assertEqual({(c.kind, c.component_id) for c in delta.changes},
                         {("DELETE", "0"), ("UPDATE", str(count - 1)), ("CREATE", str(count))})
        self.assertEqual(reconcile(previous, []),
                         [("BC.BINDING.MISSING", key, 1, 0) for key in sorted(expected)])
        public = previous.by_id
        public.clear()
        self.assertEqual(previous.by_id, expected)
        with self.assertRaises(TypeError):
            previous.component_index["0"] = None
        with self.assertRaises(KeyError):
            _ = previous.component_index["absent"]
        with self.assertRaisesRegex(ValueError, "Duplicate planned identity"):
            GenerationPlan("owner", "old", (expected["0"], expected["0"]))
        for restored in (copy.deepcopy(previous), pickle.loads(pickle.dumps(previous))):
            self.assertEqual(restored.manifest(), previous.manifest())
            self.assertIs(restored.component_index["0"], restored.components[0])
        archived = object.__new__(GenerationPlan)
        archived.__dict__.update(building_id="owner", input_hash="old", components=previous.components)
        self.assertEqual(archived.component_index, expected)
