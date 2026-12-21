"""Tests for the offline review evidence validator.

Run from the repository root with either:

    python3 -m unittest discover -s tools/review/tests -v
    python3 tools/review/tests/test_validate_review.py -v

The suite is offline: repository binding tests use throwaway git repositories
in a temporary directory and never contact a remote.
"""

import contextlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TOOLS_REVIEW = Path(__file__).resolve().parents[1]
if str(TOOLS_REVIEW) not in sys.path:
    sys.path.insert(0, str(TOOLS_REVIEW))

import validate_review as vr  # noqa: E402

EXAMPLES = TOOLS_REVIEW / "examples"
FIXTURES = Path(__file__).resolve().parent / "fixtures"

EXAMPLE_EXIT_CODES = {
    "no-blockers.json": vr.EXIT_OK,
    "blocked.json": vr.EXIT_BLOCKED,
    "initial-review.json": vr.EXIT_BLOCKED,
    "re-review.json": vr.EXIT_OK,
}


def run_main(*argv):
    """Run the validator in-process and capture its output."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = vr.main(list(argv), out=out)
    return code, out.getvalue()


class ExampleTests(unittest.TestCase):
    """The shipped examples must stay valid and dogfooded."""

    def test_examples_validate(self):
        for name, expected in EXAMPLE_EXIT_CODES.items():
            with self.subTest(example=name):
                code, text = run_main(str(EXAMPLES / name))
                self.assertEqual(expected, code, text)
                self.assertIn("status: VALID", text)
                self.assertNotIn("status: INVALID", text)

    def test_reports_never_authorize_a_merge(self):
        for name in EXAMPLE_EXIT_CODES:
            with self.subTest(example=name):
                _, text = run_main(str(EXAMPLES / name))
                self.assertIn(vr.NOT_APPROVED_NOTE, text)
                self.assertIn("does not authorize a merge", text)

    def test_blockers_are_surfaced(self):
        _, text = run_main(str(EXAMPLES / "blocked.json"))
        self.assertIn("blockers (1)", text)
        self.assertIn("src/retry.py:38-46 (retry loop)", text)

    def test_gaps_are_surfaced(self):
        _, text = run_main(str(EXAMPLES / "no-blockers.json"))
        self.assertIn("gaps (1)", text)
        self.assertIn("integration suite", text)

    def test_unbound_commit_surfaces_tool_gap(self):
        _, text = run_main(str(EXAMPLES / "no-blockers.json"))
        self.assertIn("commit binding not verified", text)

    def test_expected_head_accepts_superseded_chain(self):
        doc = json.loads((EXAMPLES / "re-review.json").read_text(
            encoding="utf-8"))
        code, text = run_main(str(EXAMPLES / "re-review.json"),
                              "--expected-head", doc["reviewed_commit"])
        self.assertEqual(vr.EXIT_OK, code, text)
        self.assertNotIn("does not match --expected-head", text)


class InvalidFixtureTests(unittest.TestCase):
    """Every negative fixture must fail with the expected diagnosis."""

    def test_manifest_cases(self):
        manifest = json.loads((FIXTURES / "manifest.json").read_text(
            encoding="utf-8"))
        self.assertTrue(manifest["cases"])
        for case in manifest["cases"]:
            with self.subTest(case=case["path"]):
                path = FIXTURES / case["path"]
                code, text = run_main(str(path))
                self.assertEqual(vr.EXIT_INVALID, code, text)
                self.assertIn("status: INVALID", text)
                for needle in case["expect_contains"]:
                    self.assertIn(needle, text)

    def test_missing_evidence_file(self):
        code, text = run_main(str(FIXTURES / "no-such-file.json"))
        self.assertEqual(vr.EXIT_INVALID, code)
        self.assertIn("cannot read file", text)

    def test_invalid_wins_over_blocked(self):
        code, _ = run_main(str(EXAMPLES / "blocked.json"),
                           str(FIXTURES / "invalid" / "bad-schema.json"))
        self.assertEqual(vr.EXIT_INVALID, code)

    def test_blocked_wins_over_clean(self):
        code, _ = run_main(str(EXAMPLES / "no-blockers.json"),
                           str(EXAMPLES / "blocked.json"))
        self.assertEqual(vr.EXIT_BLOCKED, code)


class UsageTests(unittest.TestCase):

    def test_no_evidence_argument(self):
        code, text = run_main()
        self.assertEqual(vr.EXIT_INVALID, code)
        self.assertIn("usage error", text)

    def test_unknown_flag(self):
        code, text = run_main("--bogus", "evidence.json")
        self.assertEqual(vr.EXIT_INVALID, code)
        self.assertIn("usage error", text)


class ExpectedHeadTests(unittest.TestCase):
    """--expected-head pins the top-level reviewed commit exactly."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="fluxvale-review-test-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def _evidence(self, sha):
        doc = json.loads((EXAMPLES / "blocked.json").read_text(
            encoding="utf-8"))
        doc["reviewed_commit"] = sha
        path = self.root / "evidence.json"
        path.write_text(json.dumps(doc, indent=2), encoding="utf-8")
        return path

    def test_matching_head_is_valid(self):
        path = self._evidence("a" * 40)
        code, text = run_main(str(path), "--expected-head", "a" * 40)
        self.assertEqual(vr.EXIT_BLOCKED, code, text)
        self.assertNotIn("does not match --expected-head", text)

    def test_stale_head_fails(self):
        path = self._evidence("a" * 40)
        code, text = run_main(str(path), "--expected-head", "b" * 40)
        self.assertEqual(vr.EXIT_INVALID, code, text)
        self.assertIn("does not match --expected-head", text)
        self.assertIn("stale evidence", text)

    def test_expected_head_must_be_full_sha(self):
        path = self._evidence("a" * 40)
        code, text = run_main(str(path), "--expected-head", "a" * 7)
        self.assertEqual(vr.EXIT_INVALID, code)
        self.assertIn("usage error", text)
        self.assertIn("--expected-head", text)


class SupersedesRestrictionTests(unittest.TestCase):
    """Supersedes must not read outside the initial evidence directory."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="fluxvale-review-test-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        initial = json.loads((EXAMPLES / "initial-review.json").read_text(
            encoding="utf-8"))
        (self.root / "initial.json").write_text(
            json.dumps(initial, indent=2), encoding="utf-8")

    def _rereview(self, path, supersedes):
        re_review = json.loads((EXAMPLES / "re-review.json").read_text(
            encoding="utf-8"))
        re_review["re_review"]["supersedes"] = supersedes
        path.write_text(json.dumps(re_review, indent=2), encoding="utf-8")
        return path

    def test_absolute_supersedes_rejected(self):
        path = self._rereview(self.root / "rereview.json",
                              str(self.root / "initial.json"))
        code, text = run_main(str(path))
        self.assertEqual(vr.EXIT_INVALID, code, text)
        self.assertIn("must be a relative path", text)

    def test_parent_escape_rejected(self):
        nested = self.root / "rounds"
        nested.mkdir()
        path = self._rereview(nested / "rereview.json", "../initial.json")
        code, text = run_main(str(path))
        self.assertEqual(vr.EXIT_INVALID, code, text)
        self.assertIn("must stay within the evidence directory", text)

    def test_symlink_escape_rejected(self):
        outside = tempfile.TemporaryDirectory(
            prefix="fluxvale-review-outside-")
        self.addCleanup(outside.cleanup)
        target = Path(outside.name) / "initial.json"
        target.write_text((self.root / "initial.json").read_text(
            encoding="utf-8"), encoding="utf-8")
        (self.root / "link.json").symlink_to(target)
        path = self._rereview(self.root / "rereview.json", "link.json")
        code, text = run_main(str(path))
        self.assertEqual(vr.EXIT_INVALID, code, text)
        self.assertIn("must stay within the evidence directory", text)

    def test_symlink_within_directory_allowed(self):
        (self.root / "alias.json").symlink_to(self.root / "initial.json")
        path = self._rereview(self.root / "rereview.json", "alias.json")
        code, text = run_main(str(path))
        self.assertEqual(vr.EXIT_OK, code, text)
        self.assertNotIn("status: INVALID", text)


class UnitTests(unittest.TestCase):

    def test_sha_pattern(self):
        self.assertIsNotNone(vr.SHA_PATTERN.fullmatch("a" * 40))
        self.assertIsNotNone(vr.SHA_PATTERN.fullmatch("0" * 64))
        self.assertIsNone(vr.SHA_PATTERN.fullmatch("A" * 40))
        self.assertIsNone(vr.SHA_PATTERN.fullmatch("a" * 7))
        self.assertIsNone(vr.SHA_PATTERN.fullmatch("a" * 41))
        self.assertIsNone(vr.SHA_PATTERN.fullmatch("g" * 40))

    def test_iso_date(self):
        self.assertTrue(vr._is_iso_date("2026-12-21"))
        self.assertFalse(vr._is_iso_date("2026-13-40"))
        self.assertFalse(vr._is_iso_date("12/21/2026"))
        self.assertFalse(vr._is_iso_date("20261221"))
        self.assertFalse(vr._is_iso_date(None))

    def test_nonempty_str(self):
        self.assertTrue(vr.nonempty_str("reviewer"))
        self.assertFalse(vr.nonempty_str(" "))
        self.assertFalse(vr.nonempty_str(""))
        self.assertFalse(vr.nonempty_str(7))

    def test_git_subprocesses_disable_lazy_fetch(self):
        completed = subprocess.CompletedProcess([], returncode=0,
                                                stdout="", stderr="")
        with mock.patch("subprocess.run", return_value=completed) as run:
            code, _, _ = vr.run_git(Path("."), ["rev-parse", "--git-dir"])
        self.assertEqual(0, code)
        env = run.call_args.kwargs["env"]
        self.assertEqual("1", env.get("GIT_NO_LAZY_FETCH"))


@unittest.skipUnless(shutil.which("git"), "git is required for binding tests")
class RepoBindingTests(unittest.TestCase):
    """Bind evidence to real commits in a throwaway local repository."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="fluxvale-review-test-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.repo = self.root / "checkout"
        self.repo.mkdir()
        self._git("init", "-q")
        self.base = self._commit("base", "README.md", "base\n")
        self.prior = self._commit("first revision", "README.md", "revision\n")
        self.head = self._commit("second revision", "README.md", "revision 2\n")
        tree = self._git("rev-parse", "HEAD^{tree}")
        self.side = self._git("commit-tree", "-m", "side", tree)

    def _git(self, *args):
        command = ["git", "-c", "user.name=review pilot tests",
                   "-c", "user.email=review-pilot@example.invalid",
                   "-c", "commit.gpgsign=false",
                   "-C", str(self.repo)] + list(args)
        proc = subprocess.run(command, capture_output=True, text=True,
                              check=True)
        return proc.stdout.strip()

    def _commit(self, message, filename, content):
        (self.repo / filename).write_text(content, encoding="utf-8")
        self._git("add", "--", filename)
        self._git("commit", "-q", "-m", message)
        return self._git("rev-parse", "HEAD")

    def _write_evidence(self, sha, base, template="blocked.json"):
        doc = json.loads((EXAMPLES / template).read_text(encoding="utf-8"))
        doc["reviewed_commit"] = sha
        doc["merge_base"] = base
        path = self.root / "evidence.json"
        path.write_text(json.dumps(doc, indent=2), encoding="utf-8")
        return path

    def _write_rereview(self, current, prior_sha):
        initial = json.loads(
            (EXAMPLES / "initial-review.json").read_text(encoding="utf-8"))
        initial["reviewed_commit"] = prior_sha
        initial["merge_base"] = self.base
        (self.root / "initial.json").write_text(
            json.dumps(initial, indent=2), encoding="utf-8")
        re_review = json.loads(
            (EXAMPLES / "re-review.json").read_text(encoding="utf-8"))
        re_review["reviewed_commit"] = current
        re_review["merge_base"] = self.base
        re_review["re_review"]["supersedes"] = "initial.json"
        path = self.root / "rereview.json"
        path.write_text(json.dumps(re_review, indent=2), encoding="utf-8")
        return path

    def test_valid_binding(self):
        path = self._write_evidence(self.head, self.base)
        code, text = run_main(str(path), "--repo", str(self.repo))
        self.assertEqual(vr.EXIT_BLOCKED, code, text)
        self.assertNotIn("not found in repository", text)
        self.assertNotIn("commit binding not verified", text)

    def test_reviewed_commit_not_found(self):
        path = self._write_evidence("0" * 40, self.base)
        code, text = run_main(str(path), "--repo", str(self.repo))
        self.assertEqual(vr.EXIT_INVALID, code)
        self.assertIn("not found in repository", text)

    def test_merge_base_not_found(self):
        path = self._write_evidence(self.head, "1" * 40)
        code, text = run_main(str(path), "--repo", str(self.repo))
        self.assertEqual(vr.EXIT_INVALID, code)
        self.assertIn("not found in repository", text)

    def test_merge_base_not_ancestor(self):
        path = self._write_evidence(self.head, self.side)
        code, text = run_main(str(path), "--repo", str(self.repo))
        self.assertEqual(vr.EXIT_INVALID, code)
        self.assertIn("is not an ancestor of the reviewed commit", text)

    def test_repo_is_not_a_git_repository(self):
        plain = self.root / "plain"
        plain.mkdir()
        path = self._write_evidence(self.head, self.base)
        code, text = run_main(str(path), "--repo", str(plain))
        self.assertEqual(vr.EXIT_INVALID, code)
        self.assertIn("not a git repository", text)

    def test_rereview_prior_in_history(self):
        path = self._write_rereview(self.head, self.prior)
        code, text = run_main(str(path), "--repo", str(self.repo))
        self.assertEqual(vr.EXIT_OK, code, text)
        self.assertNotIn("not machine-verified", text)

    def test_rereview_prior_not_ancestor_surfaces_gap(self):
        path = self._write_rereview(self.head, self.side)
        code, text = run_main(str(path), "--repo", str(self.repo))
        self.assertEqual(vr.EXIT_OK, code, text)
        self.assertIn("not machine-verified", text)

    def test_rereview_prior_not_found(self):
        path = self._write_rereview(self.head, "9" * 40)
        code, text = run_main(str(path), "--repo", str(self.repo))
        self.assertEqual(vr.EXIT_INVALID, code)
        self.assertIn("prior reviewed commit", text)
        self.assertIn("not found in repository", text)

    def test_stale_head_fails_despite_valid_binding(self):
        path = self._write_evidence(self.prior, self.base)
        code, text = run_main(str(path), "--repo", str(self.repo),
                              "--expected-head", self.head)
        self.assertEqual(vr.EXIT_INVALID, code, text)
        self.assertIn("does not match --expected-head", text)
        self.assertIn("stale evidence", text)
        self.assertNotIn("not found in repository", text)

    def test_expected_head_match_with_repo(self):
        path = self._write_evidence(self.head, self.base)
        code, text = run_main(str(path), "--repo", str(self.repo),
                              "--expected-head", self.head)
        self.assertEqual(vr.EXIT_BLOCKED, code, text)
        self.assertNotIn("does not match --expected-head", text)


if __name__ == "__main__":
    unittest.main()
