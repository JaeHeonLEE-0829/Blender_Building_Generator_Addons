from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
VERIFY_PATH = ROOT / "tools" / "verify_fixtures.py"
SPEC = importlib.util.spec_from_file_location("verify_fixtures", VERIFY_PATH)
assert SPEC and SPEC.loader
VERIFY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(VERIFY)


class GoldenFixtureTests(unittest.TestCase):
    def load_apartment(self):
        return json.loads(
            (ROOT / "tests" / "golden" / "apartment" / "blueprint.json")
            .read_text(encoding="utf-8")
        )

    def test_all_committed_fixtures_match_expected(self):
        for name in VERIFY.FIXTURES:
            with self.subTest(name=name):
                directory = ROOT / "tests" / "golden" / name
                blueprint = VERIFY.load_json(directory / "blueprint.json")
                expected = VERIFY.load_json(directory / "expected.json")
                self.assertEqual([], VERIFY.validate_semantics(blueprint))
                self.assertEqual([], VERIFY.validate_expected(name, blueprint, expected))

    def test_unknown_stage_dependency_is_detected(self):
        blueprint = self.load_apartment()
        broken = copy.deepcopy(blueprint)
        first_stage = next(iter(broken["stage_graph"]["nodes"].values()))
        first_stage["depends_on"].append(
            "stg_00000000-0000-4000-8000-999999999999"
        )
        errors = VERIFY.validate_semantics(broken)
        self.assertTrue(any("unknown stage dependency" in error for error in errors))

    def test_stage_cycle_is_detected(self):
        blueprint = self.load_apartment()
        broken = copy.deepcopy(blueprint)
        stage_ids = list(broken["stage_graph"]["nodes"])
        broken["stage_graph"]["nodes"][stage_ids[0]]["depends_on"].append(stage_ids[1])
        errors = VERIFY.validate_semantics(broken)
        self.assertTrue(any("stage graph cycle" in error for error in errors))

    def test_missing_component_host_is_detected(self):
        blueprint = self.load_apartment()
        broken = copy.deepcopy(blueprint)
        component = next(iter(broken["components"].values()))
        component["host_id"] = "cmp_00000000-0000-4000-8000-999999999999"
        errors = VERIFY.validate_semantics(broken)
        self.assertTrue(any("missing host" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
