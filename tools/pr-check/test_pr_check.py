"""Unittest coverage for pr_check.py using synthetic event JSON fixtures."""

import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pr_check.py")


def check_raw(text):
    """Run pr_check.py on a raw event file body; return CompletedProcess."""
    handle, path = tempfile.mkstemp(suffix=".json")
    with os.fdopen(handle, "w", encoding="utf-8") as stream:
        stream.write(text)
    try:
        return subprocess.run(
            [sys.executable, SCRIPT, path],
            capture_output=True,
            text=True,
            check=False,
        )
    finally:
        os.unlink(path)


def check(event):
    """Run pr_check.py on a synthetic event; return CompletedProcess."""
    return check_raw(json.dumps(event))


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

    def test_subject_with_extra_leading_spaces(self):
        result = check(event("feat:  pilot hardening", "Refs #2"))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_reference_outside_html_comment(self):
        result = check(event("fix: keep visible refs", "Closes #3\n<!-- Closes #99 -->"))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_fixes_keyword_accepted(self):
        result = check(event("fix(tools): tighten checks", "Fixes #2"))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_resolves_keyword_accepted(self):
        result = check(event("docs: explain usage", "Resolves #3"))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_part_of_keyword_accepted(self):
        result = check(event("feat: slice the umbrella work", "Part of #12"))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_part_of_keyword_lowercase(self):
        result = check(event("feat: slice the umbrella work", "part of #12"))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_part_of_keyword_uppercase(self):
        result = check(event("feat: slice the umbrella work", "PART OF #12"))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_part_of_reference_with_punctuation(self):
        result = check(event("feat: slice the umbrella work", "Umbrella slice: Part of #42."))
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

    def test_whitespace_only_subject(self):
        result = check(event("fix:  ", "Refs #1"))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("conventional commit", result.stdout)

    def test_empty_subject_after_colon(self):
        result = check(event("fix: ", "Refs #1"))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("conventional commit", result.stdout)

    def test_zero_issue_number_with_trailing_text(self):
        result = check(event("fix: tighten checks", "Refs #0no"))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("issue reference", result.stdout)

    def test_zero_issue_number_plain(self):
        result = check(event("fix: tighten checks", "Closes #0"))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)

    def test_non_delimited_issue_number(self):
        result = check(event("fix: tighten checks", "Closes #12abc"))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("issue reference", result.stdout)

    def test_reference_hidden_in_html_comment(self):
        result = check(event("fix: hide comments", "<!-- Refs #5 -->\n\nNo visible reference."))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("issue reference", result.stdout)

    def test_reference_hidden_in_multiline_comment(self):
        result = check(event("fix: hide comments", "<!-- first\nRefs #9\nlast -->\nNo refs."))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)

    def test_reference_hidden_in_unterminated_comment(self):
        result = check(event("fix: hide comments", "Draft notes.\n<!-- Closes #7"))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)

    def test_blank_subject_and_malformed_reference(self):
        result = check(event("fix:  ", "Refs #0no"))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("conventional commit", result.stdout)
        self.assertIn("issue reference", result.stdout)

    def test_part_of_missing_of_rejected(self):
        result = check(event("fix: tighten checks", "Part #12"))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("issue reference", result.stdout)

    def test_part_of_zero_issue_number(self):
        result = check(event("fix: tighten checks", "Part of #0"))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("issue reference", result.stdout)

    def test_part_of_non_delimited_issue_number(self):
        result = check(event("fix: tighten checks", "Part of #12abc"))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("issue reference", result.stdout)

    def test_part_of_reference_hidden_in_html_comment(self):
        result = check(event("fix: hide comments", "<!-- Part of #5 -->\nNo visible reference."))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("issue reference", result.stdout)

    def test_part_of_not_matched_inside_a_word(self):
        result = check(event("fix: tighten checks", "Apart of #12"))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("issue reference", result.stdout)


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
        self.assertNotIn("Traceback", result.stderr)

    def test_malformed_json(self):
        result = check_raw('{"pull_request": ')
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_event_json_array(self):
        result = check_raw("[1, 2, 3]")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_event_json_null(self):
        result = check_raw("null")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_pull_request_not_an_object(self):
        result = check({"pull_request": "title-only"})
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_title_not_a_string(self):
        result = check({"pull_request": {"title": 42, "body": "Refs #1"}})
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_body_not_a_string(self):
        result = check({"pull_request": {"title": "fix: ok", "body": ["Refs", 1]}})
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_github_event_path_fallback(self):
        handle, path = tempfile.mkstemp(suffix=".json")
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(json.dumps(event("fix: parse the rule", "Refs #42")))
        environment = dict(os.environ)
        environment["GITHUB_EVENT_PATH"] = path
        try:
            result = subprocess.run(
                [sys.executable, SCRIPT],
                capture_output=True,
                text=True,
                check=False,
                env=environment,
            )
        finally:
            os.unlink(path)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("OK", result.stdout)

    def test_help_long_flag(self):
        result = subprocess.run(
            [sys.executable, SCRIPT, "--help"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("usage", result.stdout)

    def test_help_short_flag(self):
        result = subprocess.run(
            [sys.executable, SCRIPT, "-h"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("usage", result.stdout)

    def test_extra_positional_arguments_rejected(self):
        result = subprocess.run(
            [sys.executable, SCRIPT, "first.json", "second.json"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("usage", result.stderr)

    def test_deeply_nested_json(self):
        result = check_raw("[" * 100000 + "]" * 100000)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("invalid event input", result.stderr)
        self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
