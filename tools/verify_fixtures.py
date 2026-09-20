#!/usr/bin/env python3
"""Verify v0.7 Golden Blueprint fixtures and their expected manifests."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ROOT / "schemas"
GOLDEN = ROOT / "tests" / "golden"
FIXTURES = ("apartment", "house", "factory")


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def normalize_numbers(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: normalize_numbers(value[key]) for key in sorted(value)}
    if isinstance(value, list):
        return [normalize_numbers(item) for item in value]
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def canonical_sha256(document: Any) -> str:
    canonical = json.dumps(
        normalize_numbers(document),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def validate_semantics(blueprint: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    components = blueprint.get("components", {})
    stages = blueprint.get("stage_graph", {}).get("nodes", {})
    rules = blueprint.get("rules", {})
    distributions = blueprint.get("distributions", {})

    for component_id, component in components.items():
        if component.get("component_id") != component_id:
            errors.append(f"component map key mismatch: {component_id}")
        host_id = component.get("host_id")
        if host_id is not None and host_id not in components:
            errors.append(f"{component_id}: missing host {host_id}")
        for dependency in component.get("dependencies", []):
            target = dependency.get("target_component_id")
            if target not in components:
                errors.append(f"{component_id}: missing dependency target {target}")

    for stage_id, stage in stages.items():
        if stage.get("stage_id") != stage_id:
            errors.append(f"stage map key mismatch: {stage_id}")
        for target in stage.get("depends_on", []):
            if target not in stages:
                errors.append(f"{stage_id}: unknown stage dependency {target}")
        for target in stage.get("dependents", []):
            if target not in stages:
                errors.append(f"{stage_id}: unknown stage dependent {target}")

    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(stage_id: str) -> None:
        if stage_id in visited:
            return
        if stage_id in visiting:
            errors.append(f"stage graph cycle detected at {stage_id}")
            return
        visiting.add(stage_id)
        for target in stages.get(stage_id, {}).get("depends_on", []):
            if target in stages:
                visit(target)
        visiting.remove(stage_id)
        visited.add(stage_id)

    for stage_id in stages:
        visit(stage_id)

    for rule_id, rule in rules.items():
        if rule.get("rule_id") != rule_id:
            errors.append(f"rule map key mismatch: {rule_id}")

    for distribution_id, distribution in distributions.items():
        if distribution.get("distribution_id") != distribution_id:
            errors.append(f"distribution map key mismatch: {distribution_id}")
        mask_rule_id = distribution.get("mask_rule_id")
        if mask_rule_id is not None and mask_rule_id not in rules:
            errors.append(
                f"{distribution_id}: missing mask rule {mask_rule_id}"
            )

    return errors


def validate_expected(name: str, blueprint: dict[str, Any], expected: dict[str, Any]) -> list[str]:
    errors: list[str] = []

    actual_hash = canonical_sha256(blueprint)
    if actual_hash != expected.get("canonical_sha256"):
        errors.append(
            f"{name}: canonical hash mismatch: {actual_hash} != "
            f"{expected.get('canonical_sha256')}"
        )

    if blueprint.get("building_id") != expected.get("building_id"):
        errors.append(f"{name}: building_id mismatch")

    components = blueprint.get("components", {})
    if len(components) != expected.get("expected_component_count"):
        errors.append(f"{name}: component count mismatch")

    if sorted(components) != expected.get("expected_component_ids"):
        errors.append(f"{name}: component ID set mismatch")

    semantic_counts: dict[str, int] = {}
    for component in components.values():
        semantic = component.get("semantic")
        semantic_counts[semantic] = semantic_counts.get(semantic, 0) + 1

    if dict(sorted(semantic_counts.items())) != expected.get("semantic_counts"):
        errors.append(f"{name}: semantic counts mismatch")

    if sorted(semantic_counts) != expected.get("required_semantics"):
        errors.append(f"{name}: required semantic set mismatch")

    if sorted(blueprint.get("capabilities", [])) != expected.get("required_capabilities"):
        errors.append(f"{name}: capability set mismatch")

    stage_nodes = blueprint.get("stage_graph", {}).get("nodes", {})
    stage_types = sorted(stage.get("stage_type") for stage in stage_nodes.values())
    if stage_types != sorted(expected.get("expected_stage_types", [])):
        errors.append(f"{name}: stage type set mismatch")

    if sorted(stage_nodes) != expected.get("expected_stage_ids"):
        errors.append(f"{name}: stage ID set mismatch")

    if len(blueprint.get("rules", {})) != expected.get("expected_rule_count"):
        errors.append(f"{name}: rule count mismatch")

    if len(blueprint.get("distributions", {})) != expected.get("expected_distribution_count"):
        errors.append(f"{name}: distribution count mismatch")

    return errors


def validate_with_jsonschema(blueprint: dict[str, Any]) -> list[str] | None:
    try:
        from jsonschema import Draft202012Validator, FormatChecker
        from referencing import Registry, Resource
    except ImportError:
        return None

    schema_docs = []
    for path in sorted(SCHEMAS.glob("*.schema.json")):
        schema_docs.append(load_json(path))

    registry = Registry()
    for document in schema_docs:
        registry = registry.with_resource(
            document["$id"], Resource.from_contents(document)
        )

    blueprint_schema = next(
        document
        for document in schema_docs
        if document.get("$id") == "building-creator://schema/blueprint/1.0"
    )

    validator = Draft202012Validator(
        blueprint_schema,
        registry=registry,
        format_checker=FormatChecker(),
    )
    return [
        error.message
        for error in sorted(validator.iter_errors(blueprint), key=lambda e: list(e.path))
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--require-jsonschema",
        action="store_true",
        help="fail if the optional jsonschema package is unavailable",
    )
    args = parser.parse_args()

    errors: list[str] = []
    schema_validation_used = False

    for name in FIXTURES:
        directory = GOLDEN / name
        blueprint = load_json(directory / "blueprint.json")
        expected = load_json(directory / "expected.json")

        errors.extend(f"{name}: {error}" for error in validate_semantics(blueprint))
        errors.extend(validate_expected(name, blueprint, expected))

        schema_errors = validate_with_jsonschema(blueprint)
        if schema_errors is None:
            if args.require_jsonschema:
                errors.append(f"{name}: jsonschema package is required but unavailable")
        else:
            schema_validation_used = True
            errors.extend(f"{name}: schema: {error}" for error in schema_errors)

    if errors:
        print("Golden fixture verification FAILED:")
        for error in errors:
            print(f" - {error}")
        return 1

    mode = "with JSON Schema validation" if schema_validation_used else "semantic/hash validation"
    print(f"Golden fixture verification passed for {len(FIXTURES)} fixtures ({mode}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
