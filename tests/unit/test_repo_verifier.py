"""The minimal instruction map must not weaken executable source checks."""
import contextlib
import importlib.util
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "repo_verifier", Path(__file__).resolve().parents[2] / "tools" / "verify_repo.py"
)
verifier = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verifier)


class RepositoryVerifierTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        for relative in (
            "AGENTS.md", "ARCHITECTURE.md",
            "docs/architecture/diagnostics_observability.md",
            "docs/development/verification.md",
        ):
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("# Test document\n", encoding="utf-8")
        self.src = self.root / "src" / "building_creator"
        for area in ("core", "generators", "blender"):
            (self.src / area).mkdir(parents=True)
        (self.root / "tests").mkdir()
        required = [self.root / p.relative_to(verifier.ROOT) for p in verifier.REQUIRED_PATHS]
        for name, value in (("ROOT", self.root), ("SRC", self.src), ("REQUIRED_PATHS", required)):
            patcher = patch.object(verifier, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def verify(self, *arguments):
        output = io.StringIO()
        with patch.object(sys, "argv", ["verify_repo.py", *arguments]), contextlib.redirect_stdout(output):
            result = verifier.main()
        return result, output.getvalue()

    def test_minimal_checkout_needs_no_retired_process_documents(self):
        self.assertEqual(self.verify()[0], 0)
        self.assertEqual(self.verify("--strict")[0], 0)

    def test_missing_agent_map_reports_failure_without_crashing(self):
        (self.root / "AGENTS.md").unlink()
        result, output = self.verify()
        self.assertEqual(result, 1)
        self.assertIn("AGENTS.md", output)

    def test_missing_architecture_contract_still_fails(self):
        (self.root / "ARCHITECTURE.md").unlink()
        self.assertEqual(self.verify()[0], 1)

    def test_missing_source_directory_still_fails(self):
        (self.src / "core").rmdir()
        self.assertEqual(self.verify()[0], 1)

    def test_absolute_import_boundaries_are_preserved(self):
        for area, forbidden in verifier.FORBIDDEN_IMPORT_PREFIXES.items():
            path = self.src / area / "example.py"
            for name in forbidden:
                for statement in (f"import {name}\n", f"from {name} import example\n"):
                    with self.subTest(area=area, statement=statement):
                        path.write_text(statement, encoding="utf-8")
                        result, output = self.verify()
                        self.assertEqual(result, 1)
                        self.assertIn("forbidden import", output)
            path.unlink()

    def test_syntax_errors_still_fail(self):
        (self.src / "generators" / "bad.py").write_text("def broken(\n", encoding="utf-8")
        result, output = self.verify()
        self.assertEqual(result, 1)
        self.assertIn("SYNTAX_ERROR", output)

    def test_unrelated_imports_are_not_blocked(self):
        (self.src / "core" / "valid.py").write_text(
            "import bpy_helpers\nfrom building_creator.core import values\n", encoding="utf-8"
        )
        self.assertEqual(self.verify("--strict")[0], 0)

    def test_strict_marker_check_remains_opt_in_and_covers_blender(self):
        path = self.src / "blender" / "example.py"
        for marker in verifier.STRICT_MARKERS:
            with self.subTest(marker=marker):
                path.write_text(f"# {marker}\n", encoding="utf-8")
                self.assertEqual(self.verify()[0], 0)
                self.assertEqual(self.verify("--strict")[0], 1)


if __name__ == "__main__":
    unittest.main()
