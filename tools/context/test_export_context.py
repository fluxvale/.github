"""Unit tests for export_context.py using synthetic git repositories.

Fixtures are fully synthetic: no content from the real checkout is read
or exported.  Each test builds a throwaway git repository in a temporary
directory, commits fixture files, then runs the pilot as a subprocess.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import export_context  # noqa: E402

SCRIPT = os.path.join(HERE, "export_context.py")
GIT = (
    "git",
    "-c", "user.name=pilot-test",
    "-c", "user.email=pilot@example.invalid",
    "-c", "commit.gpgsign=false",
)
README = b"# Synthetic README\n\nPositive fixture content for the pilot.\n"
AGENTS = b"# Synthetic AGENTS\n\nPositive fixture agent notes.\n"


def run_git(*args, cwd=None):
    proc = subprocess.run(GIT + args, cwd=cwd, capture_output=True)
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", "replace").strip()
        raise AssertionError(f"fixture git {args} failed: {detail}")


def run_export(cwd):
    return subprocess.run(
        [sys.executable, SCRIPT],
        cwd=cwd,
        capture_output=True,
        text=True,
        errors="replace",
    )


def commit_fixture(root, files):
    """Commit fixture files; values are bytes or ("symlink", target)."""
    for rel, spec in files.items():
        path = os.path.join(root, rel)
        if isinstance(spec, tuple):
            os.symlink(spec[1], path)
        else:
            with open(path, "wb") as handle:
                handle.write(spec)
    run_git("init", "-q", root)
    run_git("add", "-A", cwd=root)
    run_git("commit", "-q", "-m", "synthetic fixture", cwd=root)


class ExportContextTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="fv-context-test-")
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)

    def commit(self, files):
        commit_fixture(self.root, files)

    def export(self):
        return run_export(self.root)

    # Positive fixtures

    def test_export_contains_both_files_and_warning(self):
        self.commit({"README.md": README, "AGENTS.md": AGENTS})
        proc = self.export()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("MANUAL REDACTION REQUIRED", proc.stdout)
        self.assertIn("----- begin README.md @ HEAD -----", proc.stdout)
        self.assertIn("Positive fixture content", proc.stdout)
        self.assertIn("----- begin AGENTS.md @ HEAD -----", proc.stdout)
        self.assertIn("Positive fixture agent notes", proc.stdout)
        self.assertEqual(proc.stderr, "")

    def test_export_reads_head_not_working_tree(self):
        self.commit({"README.md": README, "AGENTS.md": AGENTS})
        with open(os.path.join(self.root, "README.md"), "wb") as handle:
            handle.write(b"UNCOMMITTED CHANGE must not leak\n")
        proc = self.export()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("Positive fixture content", proc.stdout)
        self.assertNotIn("UNCOMMITTED CHANGE", proc.stdout)

    # Negative fixtures

    def test_missing_file_rejects(self):
        self.commit({"README.md": README})  # AGENTS.md never created
        proc = self.export()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("AGENTS.md: missing (not tracked at HEAD)", proc.stdout)

    def test_symlink_rejects_without_partial_output(self):
        self.commit({"README.md": README, "AGENTS.md": ("symlink", "README.md")})
        proc = self.export()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("AGENTS.md: symlink rejected", proc.stdout)
        self.assertNotIn("Positive fixture content", proc.stdout)

    def test_binary_rejects_without_partial_output(self):
        self.commit({"README.md": b"text\x00blob\x00", "AGENTS.md": AGENTS})
        proc = self.export()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("README.md: binary content (NUL byte) rejected", proc.stdout)
        self.assertNotIn("Positive fixture agent notes", proc.stdout)

    def test_oversized_rejects(self):
        big = b"a" * (export_context.MAX_BYTES + 1)
        self.commit({"README.md": big, "AGENTS.md": AGENTS})
        proc = self.export()
        self.assertEqual(proc.returncode, 1)
        expected = f"README.md: {export_context.MAX_BYTES + 1} bytes exceeds"
        self.assertIn(expected, proc.stdout)

    def test_not_a_repository_exits_two(self):
        empty = tempfile.mkdtemp(prefix="fv-context-empty-")
        self.addCleanup(shutil.rmtree, empty, ignore_errors=True)
        proc = run_export(empty)
        self.assertEqual(proc.returncode, 2)


if __name__ == "__main__":
    unittest.main()
