#!/usr/bin/env python3
"""Lightweight repository/harness and architecture-boundary verifier.

Uses only the Python standard library so it can run before the project harness
installs any third-party development dependencies.
"""

from __future__ import annotations

import argparse
import ast
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "building_creator"

REQUIRED_PATHS = [
    ROOT / "AGENTS.md",
    ROOT / "ARCHITECTURE.md",
    ROOT / "docs" / "harness" / "README.md",
    ROOT / "docs" / "architecture" / "diagnostics_observability.md",
    ROOT / "docs" / "codex" / "README.md",
    ROOT / "docs" / "codex" / "CODEX_INSTRUCTIONS.md",
    ROOT / "docs" / "codex" / "ONE_SHOT_PROTOCOL.md",
    ROOT / "docs" / "codex" / "REVIEW_CHECKLIST.md",
    ROOT / "docs" / "codex" / "GIT_AND_HANDOFF.md",
    ROOT / "docs" / "codex" / "IMPLEMENTATION_PROMPT.md",
    ROOT / "docs" / "exec-plans" / "TEMPLATE.md",
    ROOT / "docs" / "development" / "verification.md",
    ROOT / ".codex" / "agents" / "README.md",
    ROOT / ".codex" / "skills" / "README.md",
    SRC / "core" / "AGENTS.md",
    SRC / "generators" / "AGENTS.md",
    SRC / "blender" / "AGENTS.md",
    ROOT / "tests" / "AGENTS.md",
]

FORBIDDEN_IMPORT_PREFIXES = {
    "core": ("bpy", "building_creator.ui", "building_creator.operators", "building_creator.blender"),
    "generators": ("bpy", "building_creator.ui", "building_creator.operators", "building_creator.blender"),
}

STRICT_MARKERS = ("TODO", "FIXME", "PLACEHOLDER", "NotImplementedError")


def python_files(base: Path):
    return sorted(p for p in base.rglob("*.py") if "__pycache__" not in p.parts)


def imported_names(path: Path) -> list[str]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except SyntaxError as exc:
        return [f"<SYNTAX_ERROR:{exc.lineno}:{exc.msg}>"]
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.append(node.module)
    return names


def check_required(errors: list[str]) -> None:
    for path in REQUIRED_PATHS:
        if not path.exists():
            errors.append(f"missing required harness path: {path.relative_to(ROOT)}")


def check_instruction_links(errors: list[str]) -> None:
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8", errors="replace")
    for required_reference in (
        "docs/codex/CODEX_INSTRUCTIONS.md",
        "docs/codex/ONE_SHOT_PROTOCOL.md",
        "docs/architecture/diagnostics_observability.md",
    ):
        if required_reference not in agents:
            errors.append(f"AGENTS.md does not reference {required_reference}")


def check_import_boundaries(errors: list[str]) -> None:
    for area, forbidden in FORBIDDEN_IMPORT_PREFIXES.items():
        base = SRC / area
        for path in python_files(base):
            for name in imported_names(path):
                if name.startswith("<SYNTAX_ERROR:"):
                    errors.append(f"{path.relative_to(ROOT)}: {name}")
                    continue
                if any(name == prefix or name.startswith(prefix + '.') for prefix in forbidden):
                    errors.append(f"{path.relative_to(ROOT)}: forbidden import `{name}` in {area}")


def check_strict_markers(errors: list[str]) -> None:
    for path in python_files(SRC):
        text = path.read_text(encoding="utf-8", errors="replace")
        for lineno, line in enumerate(text.splitlines(), start=1):
            if any(marker in line for marker in STRICT_MARKERS):
                errors.append(f"{path.relative_to(ROOT)}:{lineno}: incomplete-work marker: {line.strip()}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify Building Creator repository architecture/harness.")
    parser.add_argument("--strict", action="store_true", help="also fail on common incomplete-work markers")
    args = parser.parse_args()

    errors: list[str] = []
    check_required(errors)
    check_instruction_links(errors)
    check_import_boundaries(errors)
    if args.strict:
        check_strict_markers(errors)

    if errors:
        print("Repository verification FAILED:")
        for error in errors:
            print(f" - {error}")
        return 1

    mode = "strict" if args.strict else "standard"
    print(f"Repository verification passed ({mode}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
