#!/usr/bin/env python3
"""Verify the repository's Building Creator JSON Schema catalog.

This structural verifier intentionally uses only the Python standard library.
Fixture/instance validation will be added in the test-fixture phase.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ROOT / "schemas"
CATALOG = SCHEMAS / "catalog.json"
DRAFT = "https://json-schema.org/draft/2020-12/schema"


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def collect_refs(value: Any) -> list[str]:
    refs: list[str] = []
    if isinstance(value, dict):
        ref = value.get("$ref")
        if isinstance(ref, str):
            refs.append(ref)
        for item in value.values():
            refs.extend(collect_refs(item))
    elif isinstance(value, list):
        for item in value:
            refs.extend(collect_refs(item))
    return refs


def main() -> int:
    errors: list[str] = []

    try:
        catalog = load_json(CATALOG)
    except Exception as exc:
        print(f"Schema verification FAILED: cannot read catalog: {exc}")
        return 1

    entries = catalog.get("schemas", [])
    ids: dict[str, str] = {}
    documents: dict[str, Any] = {}

    for entry in entries:
        filename = entry.get("file")
        expected_id = entry.get("$id")
        if not isinstance(filename, str) or not isinstance(expected_id, str):
            errors.append(f"invalid catalog entry: {entry!r}")
            continue

        path = SCHEMAS / filename
        if not path.is_file():
            errors.append(f"missing schema file: {filename}")
            continue

        try:
            document = load_json(path)
        except Exception as exc:
            errors.append(f"{filename}: invalid JSON: {exc}")
            continue

        documents[filename] = document
        actual_id = document.get("$id")
        if actual_id != expected_id:
            errors.append(
                f"{filename}: catalog $id {expected_id!r} != document $id {actual_id!r}"
            )

        if document.get("$schema") != DRAFT:
            errors.append(f"{filename}: expected Draft 2020-12 marker")

        if not isinstance(actual_id, str):
            errors.append(f"{filename}: missing string $id")
        elif actual_id in ids:
            errors.append(f"{filename}: duplicate $id also used by {ids[actual_id]}")
        else:
            ids[actual_id] = filename

    blueprint = documents.get("blueprint.schema.json")
    if isinstance(blueprint, dict):
        marker = blueprint.get("properties", {}).get("$schema", {}).get("const")
        if marker != blueprint.get("$id"):
            errors.append(
                "blueprint.schema.json: Blueprint instance $schema marker must equal schema $id"
            )
        if "$schema" not in blueprint.get("required", []):
            errors.append(
                "blueprint.schema.json: Blueprint instance must require the $schema marker"
            )

    for filename, document in documents.items():
        for ref in collect_refs(document):
            if not ref.startswith("building-creator://"):
                continue
            target = ref.split("#", 1)[0]
            if target not in ids:
                errors.append(f"{filename}: unresolved Building Creator $ref: {ref}")

    if errors:
        print("Schema verification FAILED:")
        for error in errors:
            print(f" - {error}")
        return 1

    print(
        f"Schema verification passed: {len(documents)} schemas, "
        f"{sum(len(collect_refs(doc)) for doc in documents.values())} refs checked."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
