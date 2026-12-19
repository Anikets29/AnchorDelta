import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parents[1]
BEFORE = ROOT / "examples/before"
AFTER = ROOT / "examples/after"


def run_cli(*args, cwd=ROOT, as_directory=False):
    entry = [ROOT] if as_directory else ["-m", "anchordelta"]
    return subprocess.run(
        [sys.executable, "-B", "-S", *entry, *args],
        cwd=cwd, capture_output=True, timeout=20,
    )


class CliTests(unittest.TestCase):
    def test_demo_matches_committed_json_including_exit_code(self):
        result = run_cli(BEFORE, AFTER, "--json")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stderr, b"")
        self.assertEqual(result.stdout, (ROOT / "examples/report.json").read_bytes())
        report = json.loads(result.stdout)
        self.assertEqual(report["schema_version"], 1)
        self.assertEqual(report["summary"]["new"], 2)
        self.assertEqual(report["summary"]["existing"], 1)
        self.assertEqual(report["summary"]["cleared"], 1)
        self.assertEqual([issue["line"] for issue in report["new"]], [5, 6])
        self.assertEqual(report["existing"][0]["definition_line"], 9)

    def test_apply_the_two_suggestions_to_a_copy_and_pass(self):
        with TemporaryDirectory() as tmp:
            repaired = shutil.copytree(AFTER, Path(tmp, "candidate docs"))
            report = json.loads(run_cli(BEFORE, repaired, "--json").stdout)
            for issue in report["new"]:
                source = repaired / issue["source"]
                lines = source.read_text("utf-8").splitlines(keepends=True)
                index = issue["line"] - 1
                lines[index] = lines[index].replace(issue["destination"], issue["suggestion"])
                source.write_text("".join(lines), encoding="utf-8")
            result = run_cli(BEFORE, repaired, "--show-existing", as_directory=True, cwd=tmp)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(b"EXISTING README.md:7 (defined on line 9)", result.stdout)
            self.assertIn(b"PASS  0 new, 1 existing, 1 cleared", result.stdout)

    def test_default_text_only_lists_new_failures(self):
        result = run_cli("examples/before", "examples/after")
        self.assertEqual(result.returncode, 1)
        self.assertIn(b"NEW README.md:5  missing-file", result.stdout)
        self.assertIn(b"NEW README.md:6  missing-fragment", result.stdout)
        self.assertIn(b"[unchanged page]", result.stdout)
        self.assertNotIn(b"archive.md", result.stdout)

    def test_existing_failures_only(self):
        result = run_cli(AFTER, AFTER, "--json")
        self.assertEqual(result.returncode, 0)
        report = json.loads(result.stdout)
        self.assertEqual(report["new"], [])
        self.assertEqual(len(report["existing"]), 3)
        self.assertEqual(report["summary"]["cleared"], 0)

    def test_missing_root_is_an_error_even_in_json_mode(self):
        result = run_cli(BEFORE, AFTER / "does-not-exist", "--json")
        self.assertEqual(result.returncode, 2)
        self.assertFalse(result.stdout)
        self.assertIn(b"anchordelta:", result.stderr)
        self.assertNotIn(b"Traceback", result.stderr)

    def test_invalid_option_is_a_usage_error(self):
        result = run_cli(BEFORE, AFTER, "--js")
        self.assertEqual(result.returncode, 2)
        self.assertFalse(result.stdout)
        self.assertIn(b"usage:", result.stderr)

    def test_report_is_stably_sorted_and_uses_utf8_and_relative_paths(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("z.md", "nested/a.md", "案内.md"):
                file = root / name
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(b"[a](absent)")
            result = run_cli(BEFORE, root, "--json")
            self.assertEqual(result.returncode, 1)
            self.assertNotIn(tmp.encode(), result.stdout)
            self.assertIn("案内.md".encode(), result.stdout)
            rows = json.loads(result.stdout)["new"]
            self.assertEqual([r["source"] for r in rows], ["nested/a.md", "z.md", "案内.md"])
