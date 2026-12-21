"""Unittest coverage for pr_check.py using synthetic event JSON fixtures."""

import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pr_check.py")


def check(event):
    """Run pr_check.py on a synthetic event; return CompletedProcess."""
    handle, path = tempfile.mkstemp(suffix=".json")
    with os.fdopen(handle, "w", encoding="utf-8") as stream:
        json.dump(event, stream)
    try:
        return subprocess.run(
            [sys.executable, SCRIPT, path],
            capture_output=True,
            text=True,
            check=False,
        )
    finally:
        os.unlink(path)


def event(title, body):
    """Build a synthetic pull_request event payload."""
    return {"pull_request": {"title": title, "body": body}}


class PositiveCases(unittest.TestCase):
    def test_plain_type_with_refs(self):
        result = check(event("feat: add pr-check pilot", "Refs #1"))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("OK", result.stdout)

    def test_scope_breaking_change_with_closes(self):
        result = check(event("fix(tools)!: tighten checks", "Closes #1"))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_reference_deeper_issue_number(self):
        result = check(event("docs: explain usage", "Work tracked in refs #12."))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class NegativeCases(unittest.TestCase):
    def test_title_missing_type(self):
        result = check(event("add pr-check pilot", "Refs #1"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("conventional commit", result.stdout)

    def test_title_missing_colon(self):
        result = check(event("feat adds pr-check pilot", "Refs #1"))
        self.assertEqual(result.returncode, 1)

    def test_body_without_issue_reference(self):
        result = check(event("feat: add pr-check pilot", "No references here."))
        self.assertEqual(result.returncode, 1)
        self.assertIn("issue reference", result.stdout)

    def test_not_a_pull_request_event(self):
        result = check({"push": {"ref": "refs/heads/main"}})
        self.assertEqual(result.returncode, 1)
        self.assertIn("pull_request", result.stdout)


class InputCases(unittest.TestCase):
    def test_missing_path(self):
        environment = dict(os.environ)
        environment.pop("GITHUB_EVENT_PATH", None)
        result = subprocess.run(
            [sys.executable, SCRIPT],
            capture_output=True,
            text=True,
            check=False,
            env=environment,
        )
        self.assertEqual(result.returncode, 2)

    def test_unreadable_path(self):
        result = subprocess.run(
            [sys.executable, SCRIPT, "/nonexistent/event.json"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 2)


if __name__ == "__main__":
    unittest.main()
