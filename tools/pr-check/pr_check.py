#!/usr/bin/env python3
"""Local pr-check pilot: validate a pull request event JSON file.

Reads a GitHub event payload (from argv[1] or $GITHUB_EVENT_PATH) and
checks the pull request title and body:

- the title matches a Conventional Commit pattern
  ``type[optional scope][!]: description``
- the body references an issue with ``Closes #N`` or ``Refs #N``
  (case-insensitive)

Exits 0 when both checks pass, 1 when a check fails, and 2 on usage or
input errors. Standard library only: no network access, no side effects.
"""

import json
import os
import re
import sys

TYPES = "feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert"
TITLE_RE = re.compile(rf"^({TYPES})(\([\w.\-]+\))?(!)?: .+$")
ISSUE_RE = re.compile(r"(?i)\b(?:closes|refs)\s+#\d+")

USAGE = "usage: pr_check.py [event.json] (or set GITHUB_EVENT_PATH)"


def load_event(path):
    """Parse and return the event JSON object from path."""
    with open(path, encoding="utf-8") as stream:
        return json.load(stream)


def problems(event):
    """Return a list of human-readable validation failures."""
    pull = event.get("pull_request") or {}
    if not pull:
        return ["event JSON has no pull_request object"]
    failures = []
    title = pull.get("title") or ""
    if not TITLE_RE.match(title):
        failures.append(f"title is not a conventional commit: {title!r}")
    body = pull.get("body") or ""
    if not ISSUE_RE.search(body):
        failures.append("body has no issue reference (Closes #N or Refs #N)")
    return failures


def main(argv):
    """Run the checks and return the process exit code."""
    path = argv[1] if len(argv) > 1 else os.environ.get("GITHUB_EVENT_PATH")
    if not path:
        print(USAGE, file=sys.stderr)
        return 2
    try:
        event = load_event(path)
    except (OSError, ValueError) as error:
        print(f"cannot read event file: {error}", file=sys.stderr)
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
