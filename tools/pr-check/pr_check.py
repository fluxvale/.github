#!/usr/bin/env python3
"""Local pr-check pilot: validate a pull request event JSON file.

Reads a GitHub event payload (from argv[1] or $GITHUB_EVENT_PATH; -h
or --help prints usage) and checks the pull request title and body:

- the title matches a Conventional Commit pattern
  ``type[optional scope][!]: description`` whose description is not
  blank (whitespace-only descriptions fail)
- the body references an issue with ``Closes #N``, ``Fixes #N``,
  ``Resolves #N``, ``Refs #N`` or ``Part of #N`` (case-insensitive;
  ``Fixes`` and ``Resolves`` are accepted for compatibility with the
  reference project's CI gate, and ``Part of #N`` marks a slice pull
  request of an umbrella issue), where ``N`` is a positive, delimited
  number and
  the reference is visible: GitHub renders HTML comments invisible,
  so references hidden inside them do not count

Exits 0 when both checks pass, 1 when a check fails, and 2 on usage or
input errors, including wrong-shaped event JSON. Standard library
only: no network access, no side effects.
"""

import json
import os
import re
import sys

TYPES = "feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert"
TITLE_RE = re.compile(rf"^({TYPES})(\([\w.\-]+\))?(!)?: (?=.*\S).+$")
ISSUE_RE = re.compile(r"(?i)\b(?:closes|fixes|resolves|refs|part\s+of)\s+#[1-9]\d*(?!\w)")
COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
OPEN_COMMENT_RE = re.compile(r"<!--.*$", re.DOTALL)

USAGE = "usage: pr_check.py [-h] [event.json] (or set GITHUB_EVENT_PATH)"


def load_event(path):
    """Parse the event JSON from path and check its overall shape."""
    with open(path, encoding="utf-8") as stream:
        event = json.load(stream)
    check_shape(event)
    return event


def check_shape(event):
    """Raise ValueError unless event looks like a pull_request payload.

    A missing or null pull_request is left to the checks (a well-formed
    but non-PR event fails with exit 1); anything else with the wrong
    type is an input error.
    """
    if not isinstance(event, dict):
        raise ValueError(f"event JSON is not an object ({type(event).__name__})")
    pull = event.get("pull_request")
    if pull is None:
        return
    if not isinstance(pull, dict):
        raise ValueError(f"pull_request is not an object ({type(pull).__name__})")
    for key in ("title", "body"):
        value = pull.get(key)
        if value is not None and not isinstance(value, str):
            raise ValueError(f"pull_request.{key} is not a string ({type(value).__name__})")


def visible_body(body):
    """Return body without HTML comments, which GitHub renders hidden.

    Complete comments and an unterminated comment (hidden up to the end
    of the body) are both removed.
    """
    body = COMMENT_RE.sub("", body)
    return OPEN_COMMENT_RE.sub("", body)


def problems(event):
    """Return a list of human-readable validation failures."""
    pull = event.get("pull_request") or {}
    if not pull:
        return ["event JSON has no pull_request object"]
    failures = []
    title = pull.get("title") or ""
    if not TITLE_RE.match(title):
        failures.append(f"title is not a conventional commit: {title!r}")
    body = visible_body(pull.get("body") or "")
    if not ISSUE_RE.search(body):
        failures.append("body has no issue reference (Closes/Fixes/Resolves/Refs/Part of #N)")
    return failures


def main(argv):
    """Run the checks and return the process exit code."""
    args = argv[1:]
    if "-h" in args or "--help" in args:
        print(USAGE + "\n\n" + __doc__)
        return 0
    if len(args) > 1:
        print(USAGE, file=sys.stderr)
        return 2
    path = args[0] if args else os.environ.get("GITHUB_EVENT_PATH")
    if not path:
        print(USAGE, file=sys.stderr)
        return 2
    try:
        event = load_event(path)
    except (OSError, ValueError, RecursionError) as error:
        print(f"invalid event input: {error}", file=sys.stderr)
        return 2
    failures = problems(event)
    for failure in failures:
        print(f"FAIL: {failure}")
    if failures:
        return 1
    print("OK: conventional title and issue reference")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
