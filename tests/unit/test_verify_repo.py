"""Regression coverage for the source verifier, independent of agent paperwork."""

import contextlib
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location(
    "verify_repo_under_test", Path(__file__).resolve().parents[2] / "tools" / "verify_repo.py"
)
verify = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(verify)


class VerifyRepoTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        src = root / "src" / "building_creator"
        required = [root / path.relative_to(verify.ROOT) for path in verify.REQUIRED_PATHS]
        for path in required:
            if path.suffix:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("", encoding="utf-8")
            else:
                path.mkdir(parents=True, exist_ok=True)
        swap = patch.multiple(verify, ROOT=root, SRC=src, REQUIRED_PATHS=required)
        swap.start()
        self.addCleanup(swap.stop)

    def write(self, relative, text):
        path = verify.SRC / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def run_check(self, *args):
        output = io.StringIO()
        with patch("sys.argv", ["verify_repo.py", *args]), contextlib.redirect_stdout(output):
            return verify.main(), output.getvalue()

    def test_valid_source_needs_no_agent_documents(self):
        self.write("core/model.py", "from dataclasses import dataclass\n")
        self.assertFalse((verify.ROOT / "AGENTS.md").exists())
        self.assertEqual(self.run_check()[0], 0)
        self.assertEqual(self.run_check("--strict")[0], 0)

    def test_missing_source_fails(self):
        (verify.SRC / "__init__.py").unlink()
        status, output = self.run_check()
        self.assertEqual(status, 1)
        self.assertIn("missing required source path", output)

    def test_missing_source_directory_still_fails(self):
        (verify.SRC / "core").rmdir()
        self.assertEqual(self.run_check()[0], 1)

    def test_unrelated_import_prefix_is_allowed(self):
        self.write("core/model.py", "import bpy_helpers\n")
        self.assertEqual(self.run_check("--strict")[0], 0)

    def test_forbidden_imports_still_fail_in_both_layers(self):
        for area, prefixes in verify.FORBIDDEN_IMPORT_PREFIXES.items():
            for prefix in prefixes:
                with self.subTest(area=area, prefix=prefix):
                    self.write(f"{area}/bad.py", f"import {prefix}\n")
                    self.assertEqual(self.run_check()[0], 1)
                    (verify.SRC / area / "bad.py").unlink()

    def test_forbidden_from_import_still_fails(self):
        for area, prefixes in verify.FORBIDDEN_IMPORT_PREFIXES.items():
            for prefix in prefixes:
                with self.subTest(area=area, prefix=prefix):
                    self.write(f"{area}/bad.py", f"from {prefix} import example\n")
                    status, output = self.run_check()
                    self.assertEqual(status, 1)
                    self.assertIn("forbidden import", output)
                    (verify.SRC / area / "bad.py").unlink()

    def test_syntax_error_still_fails(self):
        self.write("core/bad.py", "def broken(:\n")
        status, output = self.run_check()
        self.assertEqual(status, 1)
        self.assertIn("SYNTAX_ERROR", output)

    def test_blender_adapter_may_import_bpy(self):
        self.write("blender/adapter.py", "import bpy\n")
        self.assertEqual(self.run_check()[0], 0)

    def test_strict_markers_remain_opt_in(self):
        for marker in verify.STRICT_MARKERS:
            with self.subTest(marker=marker):
                self.write("blender/adapter.py", f"# {marker}\n")
                self.assertEqual(self.run_check()[0], 0)
                status, output = self.run_check("--strict")
                self.assertEqual(status, 1)
                self.assertIn("incomplete-work marker", output)


if __name__ == "__main__":
    unittest.main()
