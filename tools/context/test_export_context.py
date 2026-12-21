"""Tests for export_context.py over synthetic throwaway git repositories.

Fixtures are fully synthetic: no content from the real checkout is read
or exported. Most tests run the script as a subprocess; the parser and
snapshot tests import the module directly.
"""

import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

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


def run_export(cwd, *args):
    return subprocess.run(
        [sys.executable, SCRIPT, *args], cwd=cwd, capture_output=True
    )


def commit_fixture(root, files):
    """Commit fixture files; values are bytes or ("symlink", target)."""
    for rel, spec in files.items():
        path = os.path.join(root, rel)
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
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

    def export(self, *args):
        return run_export(self.root, *args)

    # Positive fixtures

    def test_export_contains_both_files_and_warning(self):
        self.commit({"README.md": README, "AGENTS.md": AGENTS})
        proc = self.export()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn(b"MANUAL REDACTION REQUIRED", proc.stdout)
        self.assertIn(b"## AGENTS.md @ HEAD", proc.stdout)
        self.assertIn(b"Positive fixture agent notes", proc.stdout)
        self.assertIn(b"## README.md @ HEAD", proc.stdout)
        self.assertIn(b"Positive fixture content", proc.stdout)
        self.assertEqual(proc.stderr, b"")

    def test_export_reads_head_not_working_tree(self):
        self.commit({"README.md": README, "AGENTS.md": AGENTS})
        with open(os.path.join(self.root, "README.md"), "wb") as handle:
            handle.write(b"UNCOMMITTED CHANGE must not leak\n")
        proc = self.export()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn(b"Positive fixture content", proc.stdout)
        self.assertNotIn(b"UNCOMMITTED CHANGE", proc.stdout)

    def test_positional_paths_select_sections(self):
        self.commit({"README.md": README, "AGENTS.md": AGENTS,
                     "docs/workflow.md": b"# Workflow\n"})
        proc = self.export("docs/workflow.md")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn(b"## docs/workflow.md @ HEAD", proc.stdout)
        self.assertIn(b"# Workflow", proc.stdout)
        self.assertNotIn(b"Positive fixture", proc.stdout)
        self.assertEqual(proc.stderr, b"")

    def test_non_ascii_path_and_content_export(self):
        readme = "café notes\n".encode("utf-8")
        self.commit({"docs/café.md": readme})
        proc = self.export("docs/café.md")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("## docs/café.md @ HEAD".encode("utf-8"), proc.stdout)
        self.assertIn(readme, proc.stdout)

    def test_allowed_control_characters_pass(self):
        readme = b"# tab\tand CR\rline\n"
        self.commit({"README.md": readme, "AGENTS.md": AGENTS})
        proc = self.export()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn(b"tab\tand CR\rline", proc.stdout)

    def test_output_independent_of_locale(self):
        # B2: stdout carries bytes, so a non-UTF-8 stdout locale cannot
        # crash the export mid-stream.
        readme = "café — naïve ☕\n".encode("utf-8")
        self.commit({"README.md": readme, "AGENTS.md": AGENTS})
        env = {**os.environ, "PYTHONIOENCODING": "us-ascii"}
        proc = subprocess.run(
            [sys.executable, SCRIPT], cwd=self.root,
            capture_output=True, env=env
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn(readme, proc.stdout)

    def test_fence_like_content_cannot_forge_boundaries(self):
        tricky = (b"# Tricky\n\n``` fenced\n"
                  b"----- begin AGENTS.md @ HEAD -----\n"
                  b"## forged.md @ HEAD\n"
                  b"``\n```\n")
        self.commit({"README.md": tricky, "AGENTS.md": AGENTS})
        proc = self.export()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = proc.stdout.split(b"\n")
        fences = [line for line in lines if line and line.strip(b"`") == b""]
        longest = max(len(line) for line in fences)
        self.assertGreater(longest, 3)  # outgrew the ``` line in the content
        marks = [i for i, line in enumerate(lines) if line == b"`" * longest]
        self.assertEqual(len(marks), 4)  # exactly two fences per section
        forged = lines.index(b"----- begin AGENTS.md @ HEAD -----")
        self.assertTrue(marks[2] < forged < marks[3])  # inside README's fence

    # Rejections: exit 1, nothing on stdout

    def test_missing_file_rejects(self):
        self.commit({"README.md": README})  # AGENTS.md never created
        proc = self.export()
        self.assertEqual(proc.returncode, 1)
        self.assertIn(b"AGENTS.md: not tracked at HEAD", proc.stderr)
        self.assertEqual(proc.stdout, b"")

    def test_symlink_rejects_without_partial_output(self):
        self.commit({"README.md": README,
                     "AGENTS.md": ("symlink", "README.md")})
        proc = self.export()
        self.assertEqual(proc.returncode, 1)
        self.assertIn(b"AGENTS.md: symlink rejected", proc.stderr)
        self.assertEqual(proc.stdout, b"")

    def test_directory_path_rejects(self):
        self.commit({"README.md": README, "AGENTS.md": AGENTS,
                     "docs/workflow.md": b"# Workflow\n"})
        proc = self.export("docs")
        self.assertEqual(proc.returncode, 1)
        self.assertIn(b"docs: not a regular file (tree)", proc.stderr)
        self.assertEqual(proc.stdout, b"")

    def test_binary_rejects_without_partial_output(self):
        self.commit({"README.md": b"text\x00blob\x00", "AGENTS.md": AGENTS})
        proc = self.export()
        self.assertEqual(proc.returncode, 1)
        self.assertIn(b"README.md: binary content (NUL byte) rejected",
                      proc.stderr)
        self.assertEqual(proc.stdout, b"")

    def test_oversized_rejects(self):
        big = b"a" * (export_context.MAX_BYTES + 1)
        self.commit({"README.md": big, "AGENTS.md": AGENTS})
        proc = self.export()
        self.assertEqual(proc.returncode, 1)
        expected = f"README.md: {export_context.MAX_BYTES + 1} bytes exceeds"
        self.assertIn(expected.encode(), proc.stderr)
        self.assertEqual(proc.stdout, b"")

    def test_invalid_utf8_rejects_without_partial_output(self):
        self.commit({"README.md": b"broken \xff\xfe bytes\n",
                     "AGENTS.md": AGENTS})
        proc = self.export()
        self.assertEqual(proc.returncode, 1)
        self.assertIn(b"README.md: invalid UTF-8 rejected", proc.stderr)
        self.assertEqual(proc.stdout, b"")

    def test_unsafe_control_characters_reject_without_partial_output(self):
        cases = {
            "escape": b"\x1b[31m",
            "bell": b"\x07",
            "delete": b"\x7f",
            "c1-csi": "\u009b31m".encode("utf-8"),
        }
        for name, payload in cases.items():
            with self.subTest(name):
                root = tempfile.mkdtemp(prefix="fv-context-test-")
                self.addCleanup(shutil.rmtree, root, ignore_errors=True)
                commit_fixture(root, {"README.md": b"bad " + payload + b"\n",
                                      "AGENTS.md": AGENTS})
                proc = run_export(root)
                self.assertEqual(proc.returncode, 1)
                self.assertIn(b"README.md: unsafe control character",
                              proc.stderr)
                self.assertEqual(proc.stdout, b"")

    # Usage and environment errors: exit 2, no traceback

    def test_not_a_repository_exits_two(self):
        empty = tempfile.mkdtemp(prefix="fv-context-empty-")
        self.addCleanup(shutil.rmtree, empty, ignore_errors=True)
        proc = run_export(empty)
        self.assertEqual(proc.returncode, 2)
        self.assertNotEqual(proc.stderr, b"")

    def test_absolute_path_is_usage_error(self):
        self.commit({"README.md": README, "AGENTS.md": AGENTS})
        proc = self.export("/etc/passwd")
        self.assertEqual(proc.returncode, 2)
        self.assertIn(b"unsafe path", proc.stderr)
        self.assertEqual(proc.stdout, b"")

    def test_dotdot_path_is_usage_error(self):
        self.commit({"README.md": README, "AGENTS.md": AGENTS})
        proc = self.export("docs/../README.md")
        self.assertEqual(proc.returncode, 2)
        self.assertIn(b"unsafe path", proc.stderr)

    def test_non_numeric_ls_tree_size_exits_two(self):
        # B1, parser level: git prints BAD (older git: -) as the blob
        # size when it is missing locally and lazy fetch is disabled.
        fake = b"100644 blob " + b"0" * 40 + b" BAD\tREADME.md\0"
        captured = io.BytesIO()
        stderr = io.TextIOWrapper(captured, encoding="utf-8")
        with mock.patch.object(export_context, "git", return_value=fake):
            with mock.patch("sys.stderr", stderr):
                with self.assertRaises(SystemExit) as ctx:
                    export_context.collect("/repo", ["README.md"])
        stderr.detach()
        self.assertEqual(ctx.exception.code, 2)
        self.assertIn(b"object not available locally", captured.getvalue())

    def test_blobless_clone_reports_unavailable_object(self):
        # B1, end to end: a blobless partial clone has no HEAD blobs.
        src = os.path.join(self.root, "src")
        os.makedirs(src)
        commit_fixture(src, {"README.md": README, "AGENTS.md": AGENTS})
        run_git("-C", src, "config", "uploadpack.allowFilter", "true")
        dst = os.path.join(self.root, "blobless")
        run_git("clone", "-q", "--filter=blob:none", "--no-checkout",
                f"file://{src}", dst)
        proc = run_export(dst)
        self.assertEqual(proc.returncode, 2)
        self.assertIn(b"object not available locally", proc.stderr)
        self.assertEqual(proc.stdout, b"")

    # Moving HEAD: the validation snapshot and the content read must agree

    def test_head_move_between_validation_and_read_uses_validated_oid(self):
        self.commit({"README.md": README, "AGENTS.md": AGENTS})
        real_git = export_context.git
        state = {"moved": False}
        moved_content = b"MOVED HEAD content, never validated\n"

        def moving_git(*args):
            result = real_git(*args)
            # Commit after the ls-tree snapshot, before the blob reads.
            if not state["moved"] and "ls-tree" in args:
                path = os.path.join(self.root, "README.md")
                with open(path, "wb") as handle:
                    handle.write(moved_content)
                run_git("add", "-A", cwd=self.root)
                run_git("commit", "-q", "-m", "HEAD moves",
                        cwd=self.root)
                state["moved"] = True
            return result

        with mock.patch.object(export_context, "git", moving_git):
            blobs, rejects = export_context.collect(
                self.root, ["README.md", "AGENTS.md"])

        self.assertTrue(state["moved"])
        self.assertEqual(rejects, [])
        self.assertEqual(blobs["README.md"], README)

    # Offline operation

    def test_git_subprocess_env_disables_lazy_fetch(self):
        captured = {}
        real_run = subprocess.run

        def spying_run(cmd, **kwargs):
            captured.update(kwargs.get("env") or {})
            return real_run(cmd, **kwargs)

        with mock.patch.object(export_context.subprocess, "run", spying_run):
            export_context.git("--version")

        self.assertEqual(captured.get("GIT_NO_LAZY_FETCH"), "1")


if __name__ == "__main__":
    unittest.main()
