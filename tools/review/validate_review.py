#!/usr/bin/env python3
"""Offline validator for FluxVale independent review evidence (schema v0.1).

Reads one or more JSON review-evidence documents produced with the reviewer
guide (reviewer-guide.md) and checks their structure and internal consistency:
binding to the exact reviewed commit, separation of blockers from advisory
suggestions, recording of verification gaps, and re-review evidence after
revisions. ``--expected-head`` pins the top-level reviewed commit to the
exact head of an active review (for example a PR head), so evidence recorded
against an older, stale head fails even when it is otherwise valid.

The validator is deliberately offline. It reads only the files you pass (plus
local ``supersedes`` references, which must stay within the directory of the
initial evidence document) and, when ``--repo`` is given, runs local git read
commands against one local checkout with ``GIT_NO_LAZY_FETCH=1`` so a
partial-clone checkout never fetches missing objects. It never contacts the
network, never posts anything and never approves or merges a change: a valid
review report is evidence for humans, not authorization.

Exit codes:
  0  all documents valid and none records blockers (gaps may still exist)
  1  usage error, unreadable file, invalid evidence, stale head or failed
     repo binding
  2  all documents valid and at least one records blockers
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

SCHEMA_ID = "fluxvale.review.evidence/0.1"
SHA_PATTERN = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
DATE_PATTERN = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
TEST_RESULTS = ("pass", "fail", "not-run")
DISPOSITION_STATUSES = ("resolved", "advisory", "open")

REQUIRED_FIELDS = (
    "schema", "reviewed_commit", "merge_base", "date", "reviewer", "scope",
    "tested", "blockers", "advisories", "gaps", "summary",
)
OPTIONAL_FIELDS = ("issue", "re_review")

TESTED_FIELDS = ("what", "how", "result")
BLOCKER_FIELDS = ("location", "failure_path", "impact", "correction")
ADVISORY_FIELDS = ("location", "suggestion")
GAP_FIELDS = ("check", "reason")
RE_REVIEW_FIELDS = ("supersedes", "delta", "reverified", "blocker_dispositions")
DISPOSITION_FIELDS = ("prior_location", "status", "evidence")

EXIT_OK = 0
EXIT_INVALID = 1
EXIT_BLOCKED = 2

NOT_APPROVED_NOTE = "A review report alone does not authorize a merge."
NO_REPO_GAP = ("commit binding not verified against a repository "
               "(pass --repo with a local checkout to verify)")
NOT_ANCESTOR_GAP = ("prior reviewed commit is not an ancestor of the current "
                    "reviewed commit; the re-review delta basis is not "
                    "machine-verified")


class UsageError(Exception):
    """Raised for command-line usage problems (never exits with code 2)."""


class Context:
    """Shared validation context; ``repo`` is a local checkout or None."""

    def __init__(self, repo, expected_head=None):
        self.repo = repo
        self.expected_head = expected_head


class FileResult:
    """Validation outcome for one evidence document."""

    def __init__(self, path, label):
        self.path = path
        self.label = label
        self.errors = []
        self.tool_gaps = []
        self.doc = None
        self.info = None
        self.prior = None


def nonempty_str(value):
    return isinstance(value, str) and value.strip() != ""


def _is_iso_date(value):
    if not isinstance(value, str) or not DATE_PATTERN.fullmatch(value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


# ---------------------------------------------------------------------------
# Document validation


def validate_document(doc, label, errors):
    """Validate one evidence document; return normalized info or None."""
    if not isinstance(doc, dict):
        errors.append(f"{label}: document must be a JSON object")
        return None
    info = {"sha": None, "merge_base": None, "tested": [], "blockers": [],
            "advisories": [], "gaps": [], "dispositions": []}
    for key in sorted(set(doc) - set(REQUIRED_FIELDS) - set(OPTIONAL_FIELDS)):
        errors.append(f"{label}: unknown field '{key}'")
    for field in REQUIRED_FIELDS:
        if field not in doc:
            errors.append(f"{label}: missing required field '{field}'")
    if "schema" in doc and doc["schema"] != SCHEMA_ID:
        errors.append(f"{label}: 'schema' must be '{SCHEMA_ID}'")
    if "reviewed_commit" in doc:
        sha = doc["reviewed_commit"]
        if not isinstance(sha, str) or not SHA_PATTERN.fullmatch(sha):
            errors.append(f"{label}: 'reviewed_commit' must be a full 40- or "
                          "64-character lowercase hex commit id")
        else:
            info["sha"] = sha
    if "merge_base" in doc and doc["merge_base"] is not None:
        base = doc["merge_base"]
        if not isinstance(base, str) or not SHA_PATTERN.fullmatch(base):
            errors.append(f"{label}: 'merge_base' must be null or a full "
                          "lowercase hex commit id")
        else:
            info["merge_base"] = base
    if "date" in doc and not _is_iso_date(doc["date"]):
        errors.append(f"{label}: 'date' must be an ISO YYYY-MM-DD date")
    for field in ("reviewer", "scope", "summary"):
        if field in doc and not nonempty_str(doc[field]):
            errors.append(f"{label}: '{field}' must be a non-empty string")
    if "issue" in doc and not nonempty_str(doc["issue"]):
        errors.append(f"{label}: 'issue' must be a non-empty string")
    info["tested"] = _validate_entries(
        doc, "tested", TESTED_FIELDS, label, errors,
        enum_fields={"result": TEST_RESULTS})
    info["blockers"] = _validate_entries(doc, "blockers", BLOCKER_FIELDS,
                                         label, errors)
    info["advisories"] = _validate_entries(doc, "advisories", ADVISORY_FIELDS,
                                           label, errors)
    info["gaps"] = _validate_entries(doc, "gaps", GAP_FIELDS, label, errors)
    _check_consistency(doc, info, label, errors)
    _validate_re_review(doc, info, label, errors)
    return info


def _validate_entries(doc, field, entry_fields, label, errors,
                      enum_fields=None):
    """Validate an array of objects; return the well-formed entries."""
    value = doc.get(field)
    if value is None:
        return []
    if not isinstance(value, list):
        errors.append(f"{label}: '{field}' must be an array")
        return []
    entries = []
    for index, entry in enumerate(value):
        entry_label = f"{label}.{field}[{index}]"
        if not isinstance(entry, dict):
            errors.append(f"{entry_label}: must be an object")
            continue
        for key in sorted(set(entry) - set(entry_fields)):
            errors.append(f"{entry_label}: unknown field '{key}'")
        well_formed = True
        for name in entry_fields:
            if not nonempty_str(entry.get(name)):
                errors.append(f"{entry_label}: '{name}' must be a non-empty "
                              "string")
                well_formed = False
        for name, allowed in (enum_fields or {}).items():
            if name in entry and entry[name] not in allowed:
                errors.append(f"{entry_label}: '{name}' must be one of "
                              f"{'|'.join(allowed)}")
                well_formed = False
        if well_formed:
            entries.append(entry)
    return entries


def _check_consistency(doc, info, label, errors):
    """Cross-field rules from docs/review.md."""
    blockers = info["blockers"]
    locations = [blocker["location"] for blocker in blockers]
    if len(locations) != len(set(locations)):
        errors.append(f"{label}: 'blockers' must have unique 'location' "
                      "values; locations key re-review dispositions")
    if "tested" in doc and "blockers" in doc:
        results = [entry.get("result") for entry in info["tested"]]
        if "fail" in results and not blockers:
            errors.append(f"{label}: 'tested' records a failing check but "
                          "'blockers' is empty")
    if "tested" in doc and "gaps" in doc:
        results = [entry.get("result") for entry in info["tested"]]
        if ("not-run" in results or not info["tested"]) and not info["gaps"]:
            errors.append(f"{label}: checks were skipped or not run but "
                          "'gaps' is empty")


def _validate_re_review(doc, info, label, errors):
    if "re_review" not in doc:
        return
    re_review = doc["re_review"]
    if not isinstance(re_review, dict):
        errors.append(f"{label}: 're_review' must be an object")
        return
    for key in sorted(set(re_review) - set(RE_REVIEW_FIELDS)):
        errors.append(f"{label}.re_review: unknown field '{key}'")
    for field in ("supersedes", "delta"):
        if not nonempty_str(re_review.get(field)):
            errors.append(f"{label}.re_review: '{field}' must be a non-empty "
                          "string")
    reverified = re_review.get("reverified")
    if (not isinstance(reverified, list) or not reverified
            or not all(nonempty_str(item) for item in reverified)):
        errors.append(f"{label}.re_review: 'reverified' must be a non-empty "
                      "array of strings")
    if "blocker_dispositions" in re_review:
        dispositions = re_review["blocker_dispositions"]
        if not isinstance(dispositions, list):
            errors.append(f"{label}.re_review: 'blocker_dispositions' must "
                          "be an array")
            return
    else:
        dispositions = []
    for index, entry in enumerate(dispositions):
        entry_label = f"{label}.re_review.blocker_dispositions[{index}]"
        if not isinstance(entry, dict):
            errors.append(f"{entry_label}: must be an object")
            continue
        for key in sorted(set(entry) - set(DISPOSITION_FIELDS)):
            errors.append(f"{entry_label}: unknown field '{key}'")
        well_formed = True
        for field in DISPOSITION_FIELDS:
            if not nonempty_str(entry.get(field)):
                errors.append(f"{entry_label}: '{field}' must be a non-empty "
                              "string")
                well_formed = False
        if entry.get("status") not in DISPOSITION_STATUSES:
            errors.append(f"{entry_label}: 'status' must be one of "
                          f"{'|'.join(DISPOSITION_STATUSES)}")
            well_formed = False
        if well_formed:
            info["dispositions"].append(entry)


# ---------------------------------------------------------------------------
# File-level validation (loading, supersedes chains, repo binding)


def validate_file(path, label, ctx, chain=None, allowed_dir=None):
    """Validate one evidence file, following its supersedes chain.

    ``allowed_dir`` is the directory of the initial (top-level) evidence
    document; every supersedes reference in the chain must resolve within
    it. ``None`` means this is the initial document.
    """
    result = FileResult(path, label)
    chain = chain or []
    resolved = path.resolve()
    if allowed_dir is None:
        allowed_dir = resolved.parent
    if resolved in chain:
        result.errors.append(f"{label}: supersedes cycle through {path}")
        return result
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        result.errors.append(f"{label}: cannot read file: {exc}")
        return result
    try:
        doc = json.loads(raw)
    except json.JSONDecodeError as exc:
        result.errors.append(f"{label}: invalid JSON: {exc}")
        return result
    result.doc = doc
    result.info = validate_document(doc, label, result.errors)
    if result.info is not None:
        _validate_supersedes(result, doc, label, ctx, chain + [resolved],
                             allowed_dir)
        if not chain:
            _check_expected_head(result, ctx)
            if ctx.repo is not None:
                _check_repo_binding(result, ctx)
            elif result.info["sha"]:
                result.tool_gaps.append(NO_REPO_GAP)
    return result


def _validate_supersedes(result, doc, label, ctx, chain, allowed_dir):
    re_review = doc.get("re_review")
    if not isinstance(re_review, dict):
        return
    supersedes = re_review.get("supersedes")
    if not nonempty_str(supersedes):
        return
    if Path(supersedes).is_absolute():
        result.errors.append(f"{label}.re_review: 'supersedes' must be a "
                             f"relative path, not absolute: {supersedes}")
        return
    prior_path = (result.path.parent / supersedes).resolve()
    if not prior_path.is_relative_to(allowed_dir):
        result.errors.append(f"{label}.re_review: 'supersedes' must stay "
                             f"within the evidence directory "
                             f"({allowed_dir}): {supersedes}")
        return
    if not prior_path.exists():
        result.errors.append(f"{label}.re_review: supersedes file not found: "
                             f"{supersedes}")
        return
    prior = validate_file(prior_path, f"{label} -> {supersedes}", ctx, chain,
                          allowed_dir)
    result.prior = prior
    if prior.errors:
        result.errors.append(f"{label}.re_review: superseded evidence "
                             f"'{supersedes}' is invalid")
        return
    _check_rereview_semantics(label, result.info, prior.info, result.errors)


def _check_rereview_semantics(label, info, prior_info, errors):
    """A re-review must bind to a new commit and disposition old blockers."""
    if (info["sha"] and prior_info["sha"]
            and info["sha"] == prior_info["sha"]):
        errors.append(f"{label}.re_review: re-review must bind to a new "
                      "commit; extend the original evidence instead")
    prior_locations = [blocker["location"] for blocker in prior_info["blockers"]]
    covered = [entry["prior_location"] for entry in info["dispositions"]]
    if len(covered) != len(set(covered)):
        errors.append(f"{label}.re_review: duplicate 'prior_location' in "
                      "blocker_dispositions")
    for location in prior_locations:
        if location not in covered:
            errors.append(f"{label}.re_review: prior blocker '{location}' "
                          "has no disposition")
    for location in covered:
        if location not in prior_locations:
            errors.append(f"{label}.re_review: disposition '{location}' "
                          "matches no prior blocker")
    if not prior_locations and info["dispositions"]:
        errors.append(f"{label}.re_review: prior review had no blockers but "
                      "dispositions are recorded")
    current_locations = {blocker["location"] for blocker in info["blockers"]}
    for entry in info["dispositions"]:
        if (entry["status"] == "open"
                and entry["prior_location"] not in current_locations):
            errors.append(f"{label}.re_review: disposition "
                          f"'{entry['prior_location']}' is 'open' but no "
                          "current blocker matches it")


def _check_expected_head(result, ctx):
    """The top-level reviewed commit must equal the expected head exactly.

    Superseded documents in the chain are exempt: they legitimately record
    earlier heads. A mismatch means the evidence is stale for the current
    review (the head moved after the evidence was written).
    """
    expected = ctx.expected_head
    if expected is None:
        return
    sha = result.info.get("sha")
    if sha is None:
        return
    if sha != expected:
        result.errors.append(f"{result.label}: reviewed_commit {sha} does "
                             f"not match --expected-head {expected}: stale "
                             "evidence (the head moved after this review)")


def _check_repo_binding(result, ctx):
    """Verify the recorded commits exist in the given local repository."""
    repo = ctx.repo
    info = result.info
    sha = info.get("sha")
    if not sha:
        return
    if not commit_exists(repo, sha):
        result.errors.append(f"{result.label}: reviewed commit {sha} not "
                             f"found in repository {repo}")
        return
    base = info.get("merge_base")
    if base:
        if not commit_exists(repo, base):
            result.errors.append(f"{result.label}: merge base {base} not "
                                 f"found in repository {repo}")
        elif not is_ancestor(repo, base, sha):
            result.errors.append(f"{result.label}: merge base {base} is not "
                                 "an ancestor of the reviewed commit")
    prior = result.prior
    if prior is not None and prior.info and prior.info.get("sha"):
        prior_sha = prior.info["sha"]
        if not commit_exists(repo, prior_sha):
            result.errors.append(f"{result.label}.re_review: prior reviewed "
                                 f"commit {prior_sha} not found in "
                                 f"repository {repo}")
        elif not is_ancestor(repo, prior_sha, sha):
            result.tool_gaps.append(NOT_ANCESTOR_GAP)


# ---------------------------------------------------------------------------
# Local git helpers (read-only, no network)


def run_git(repo, args):
    # GIT_NO_LAZY_FETCH=1 keeps git from fetching missing objects from a
    # promisor remote (partial clone); validation stays offline.
    env = dict(os.environ)
    env["GIT_NO_LAZY_FETCH"] = "1"
    try:
        proc = subprocess.run(["git", "-C", str(repo)] + list(args),
                              capture_output=True, text=True, timeout=30,
                              check=False, env=env)
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except subprocess.TimeoutExpired:
        return 124, "", "git command timed out"
    except OSError as exc:
        return 127, "", str(exc)


def prepare_repo(repo, out):
    if not shutil.which("git"):
        print("error: --repo given but git is not available", file=out)
        return False
    if not repo.is_dir():
        print(f"error: --repo path is not a directory: {repo}", file=out)
        return False
    code, _, _ = run_git(repo, ["rev-parse", "--git-dir"])
    if code != 0:
        print(f"error: --repo path is not a git repository: {repo}", file=out)
        return False
    return True


def commit_exists(repo, sha):
    code, _, _ = run_git(repo, ["rev-parse", "--verify", f"{sha}^{{commit}}"])
    return code == 0


def is_ancestor(repo, ancestor, descendant):
    code, _, _ = run_git(repo, ["merge-base", "--is-ancestor", ancestor,
                                descendant])
    return code == 0


# ---------------------------------------------------------------------------
# Reporting


def print_report(result, out):
    if result.prior is not None:
        print_report(result.prior, out)
    print(f"== {result.label} ==", file=out)
    if result.errors:
        print("status: INVALID", file=out)
        for error in result.errors:
            print(f"  error: {error}", file=out)
        print("", file=out)
        return
    doc = result.doc or {}
    info = result.info or {}
    print(f"reviewed commit: {info.get('sha')}", file=out)
    base = info.get("merge_base")
    print(f"merge base:      {base if base else 'null'}", file=out)
    if nonempty_str(doc.get("issue")):
        print(f"issue:           {doc['issue']}", file=out)
    print(f"summary:         {doc.get('summary')}", file=out)
    if isinstance(doc.get("re_review"), dict):
        re_review = doc["re_review"]
        print(f"re-review of:    {re_review.get('supersedes')}", file=out)
        print(f"delta:           {re_review.get('delta')}", file=out)
        reverified = re_review.get("reverified") or []
        print(f"re-verified:     {', '.join(reverified)}", file=out)
        for entry in info.get("dispositions") or []:
            print(f"  disposition:   {entry['status']} - "
                  f"{entry['prior_location']}", file=out)
    _print_entries(out, "tested", info.get("tested") or [],
                   lambda i, e: f"  {i}. [{e['result']}] {e['what']} - "
                                f"{e['how']}")
    _print_entries(out, "blockers", info.get("blockers") or [],
                   lambda i, e: f"  {i}. location: {e['location']}\n"
                                f"     failure path: {e['failure_path']}\n"
                                f"     impact: {e['impact']}\n"
                                f"     smallest correction: {e['correction']}")
    _print_entries(out, "advisories", info.get("advisories") or [],
                   lambda i, e: f"  {i}. location: {e['location']}\n"
                                f"     suggestion: {e['suggestion']}")
    _print_entries(out, "gaps", info.get("gaps") or [],
                   lambda i, e: f"  {i}. check: {e['check']}\n"
                                f"     reason: {e['reason']}")
    _print_entries(out, "tool gaps", result.tool_gaps,
                   lambda i, g: f"  {i}. {g}")
    if info.get("blockers"):
        print("status: VALID - blockers recorded; evidence only, does not "
              "authorize a merge", file=out)
    else:
        print("status: VALID - no blockers recorded; evidence only, does "
              "not authorize a merge", file=out)
    print("", file=out)


def _print_entries(out, name, entries, render):
    print(f"{name} ({len(entries)}):", file=out)
    for index, entry in enumerate(entries, 1):
        print(render(index, entry), file=out)
    if not entries:
        print("  none recorded", file=out)


# ---------------------------------------------------------------------------
# Command line


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise UsageError(message)


def build_parser():
    parser = _Parser(
        prog="validate_review.py",
        description=("Offline validator for FluxVale independent review "
                     f"evidence (schema {SCHEMA_ID}). Reads local JSON "
                     "evidence documents, checks structure and consistency, "
                     "and prints blockers and gaps. Never posts, approves "
                     "or merges; a review report alone does not authorize a "
                     "merge."),
        epilog=("exit codes: 0 valid with no blockers recorded; 1 usage "
                "error, unreadable or invalid evidence, stale head, or "
                "failed repository binding; 2 valid with blockers "
                "recorded."))
    parser.add_argument("paths", nargs="+", metavar="EVIDENCE",
                        help="review evidence JSON document(s) to validate")
    parser.add_argument("--repo", metavar="PATH",
                        help="optional local git checkout used to verify "
                             "that recorded commits exist and are related")
    parser.add_argument("--expected-head", metavar="SHA",
                        help="expected full commit id of the current review "
                             "head (for example the PR head); the top-level "
                             "reviewed_commit must match it exactly or the "
                             "evidence is stale")
    return parser


def main(argv=None, out=None):
    if out is None:
        out = sys.stdout
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except UsageError as exc:
        print(f"usage error: {exc}", file=out)
        return EXIT_INVALID
    repo = Path(args.repo).resolve() if args.repo else None
    if repo is not None and not prepare_repo(repo, out):
        return EXIT_INVALID
    if args.expected_head is not None and not SHA_PATTERN.fullmatch(
            args.expected_head):
        print("usage error: --expected-head must be a full 40- or "
              "64-character lowercase hex commit id", file=out)
        return EXIT_INVALID
    ctx = Context(repo, args.expected_head)
    results = [validate_file(Path(raw_path), raw_path, ctx)
               for raw_path in args.paths]
    for result in results:
        print_report(result, out)
    invalid = sum(1 for r in results if r.errors)
    blocked = sum(1 for r in results
                  if not r.errors and r.info is not None and r.info["blockers"])
    print(f"result: {len(results)} document(s), {len(results) - invalid} "
          f"valid, {blocked} with blockers, {invalid} invalid", file=out)
    print(NOT_APPROVED_NOTE, file=out)
    if invalid:
        print("exit 1: invalid evidence, stale head, unreadable file or "
              "failed repository binding", file=out)
        return EXIT_INVALID
    if blocked:
        print("exit 2: valid evidence with blockers recorded (not an "
              "approval)", file=out)
        return EXIT_BLOCKED
    print("exit 0: valid evidence with no blockers recorded (not an "
          "approval)", file=out)
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
