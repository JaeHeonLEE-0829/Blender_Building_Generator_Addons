"""Structural regression tests for v0.7-D2 diagnostic JSON contracts."""

from __future__ import annotations

import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
SCHEMAS = ROOT / "schemas"


def load(name: str):
    with (SCHEMAS / name).open("r", encoding="utf-8") as handle:
        return json.load(handle)


class DiagnosticContractTests(unittest.TestCase):
    def test_catalog_registers_diagnostic_contracts(self) -> None:
        catalog = load("catalog.json")
        entries = {entry["file"]: entry["$id"] for entry in catalog["schemas"]}
        self.assertEqual(entries["diagnostic.schema.json"], "building-creator://schema/diagnostic/1.0")
        self.assertEqual(entries["diagnostic_bundle.schema.json"], "building-creator://schema/diagnostic-bundle/1.0")

    def test_common_runtime_ids_are_prefixed_uuid_contracts(self) -> None:
        defs = load("common.schema.json")["$defs"]
        examples = {
            "sessionId": "ses_00000000-0000-4000-8000-000000000001",
            "operationId": "op_00000000-0000-4000-8000-000000000002",
            "spanId": "spn_00000000-0000-4000-8000-000000000003",
            "diagnosticId": "diag_00000000-0000-4000-8000-000000000004",
            "incidentId": "inc_00000000-0000-4000-8000-000000000005",
            "diagnosticBundleId": "dbundle_00000000-0000-4000-8000-000000000006",
        }
        for name, value in examples.items():
            self.assertRegex(value, re.compile(defs[name]["pattern"]))

    def test_diagnostic_record_family_is_explicit(self) -> None:
        defs = load("diagnostic.schema.json")["$defs"]
        record_types = {
            definition["properties"]["record_type"]["const"]
            for definition in defs.values()
            if isinstance(definition, dict)
            and "properties" in definition
            and "record_type" in definition["properties"]
        }
        self.assertEqual(
            record_types,
            {"TRACE_EVENT", "DIAGNOSTIC", "INCIDENT", "EXECUTION_RECEIPT", "TXN_JOURNAL"},
        )

    def test_diagnostic_code_contract_is_stable_namespace(self) -> None:
        pattern = load("diagnostic.schema.json")["$defs"]["diagnosticRecord"]["properties"]["code"]["pattern"]
        compiled = re.compile(pattern)
        self.assertRegex("BC.BINDING.MISSING", compiled)
        self.assertRegex("BC.TXN.ROLLBACK_FAILED", compiled)
        self.assertIsNone(compiled.fullmatch("binding.missing"))
        self.assertIsNone(compiled.fullmatch("BC"))

    def test_bundle_has_sanitized_only_privacy_modes(self) -> None:
        schema = load("diagnostic_bundle.schema.json")
        modes = schema["properties"]["privacy_mode"]["enum"]
        self.assertEqual(set(modes), {"DEFAULT_SANITIZED", "DETAILED_SANITIZED"})
        roles = set(schema["properties"]["files"]["items"]["properties"]["role"]["enum"])
        self.assertNotIn("BLEND_FILE", roles)
        self.assertNotIn("TEXTURE", roles)

    def test_diagnostic_contract_does_not_become_blueprint_field(self) -> None:
        blueprint = load("blueprint.schema.json")
        self.assertNotIn("diagnostics", blueprint["properties"])
        self.assertNotIn("incidents", blueprint["properties"])
        self.assertNotIn("traces", blueprint["properties"])


if __name__ == "__main__":
    unittest.main()
