#!/usr/bin/env python3
"""Detect workflow drift in a single repository checkout (pilot).

A checkout opts in by carrying a ``fluxvale-drift.toml`` baseline manifest
that records the FluxVale workflow it adopted. The command then verifies,
offline and read-only:

* documented baseline files exist and are non-empty;
* the documented local check command has an entrypoint that defines it;
* Markdown links to the shared guide in the baseline files are pinned to
  the adopted baseline — the exact ``workflow_version`` tag, or the exact
  full 40-hex ``workflow_commit`` when the manifest declares one — with
  explicitly declared exceptions. Arbitrary or abbreviated commit SHAs
  never prove a baseline match, and at least one matching versionable
  link must exist unless the requirement is waived with a reason.

Only the Python standard library is used. Code from the checked checkout
is never executed, the checkout is never modified, and no network or git
commands are involved.

Usage::

    python3 tools/drift/drift.py --root /path/to/checkout

Exit codes: 0 no drift, 1 drift found, 2 usage or manifest error.
See README.md next to this file for the manifest format and limits.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

MANIFEST_NAME = "fluxvale-drift.toml"
SUPPORTED_SCHEMA = 1

TOP_LEVEL_KEYS = {
    "schema",
    "workflow_version",
    "workflow_commit",
    "baseline_files",
    "entrypoint",
    "shared_links",
    "exceptions",
}

JUST_FILES = ("justfile", "Justfile", ".justfile")
MAKE_FILES = ("GNUmakefile", "makefile", "Makefile")
NPM_FILE = "package.json"

SUPPORTED_COMMANDS = "'just <recipe>', 'make <target>', 'npm run <script>'"

# Markdown link targets: inline [text](url "title") and reference
# definitions [label]: url. Fenced code blocks are stripped first.
INLINE_LINK_RE = re.compile(r'\[[^\]\n]*\]\(\s*<?([^)\s>]+)>?(?:\s+"[^"]*")?\s*\)')
REF_DEF_RE = re.compile(r"(?m)^[ \t]{0,3}\[[^\]\n]+\]:\s*<?([^>\s]+)>?")

# Ref segments that can carry a version pin.
WEB_REF_RE = re.compile(r"(?:blob|tree|raw|tag|commit|commits)/([^/?#]+)")
RAW_HOST_REF_RE = re.compile(
    r"^https?://raw[.]githubusercontent[.]com/[^/\s]+/[^/\s]+/([^/\s?#]+)"
)
VERSIONISH_RE = re.compile(r"v?\d+(?:[.]\d+)+[\w.-]*")
SHA_RE = re.compile(r"[0-9a-fA-F]{7,40}")
FULL_SHA_RE = re.compile(r"[0-9a-fA-F]{40}")
MIN_VERSIONABLE_LINKS = 1


@dataclass
class ExceptionRule:
    """A declared exception covering specific shared guide links."""

    pattern: str
    reason: str
    kind: str
    compiled: "re.Pattern[str]"
    used: bool = False


@dataclass
class Manifest:
    """A validated baseline manifest."""

    workflow_version: str
    baseline_files: list[str]
    entrypoint_command: str | None
    entrypoint_skip: str | None
    link_pattern: "re.Pattern[str]"
    link_skip_minimum: str | None
    exceptions: list[ExceptionRule]
    workflow_commit: str | None = None


@dataclass
class Finding:
    """One report line. Levels: drift, advise, exempt, skip, ok, info."""

    level: str
    message: str


def _is_filled_str(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def unsafe_path_reason(rel: str) -> str | None:
    """Return why a manifest path is unsafe, or None when it is fine."""
    path = PurePosixPath(rel)
    if path.is_absolute() or rel.startswith(("/", "\\")):
        return "must be a relative path"
    if not path.parts:
        return "must name a file"
    if ".." in path.parts:
        return "must not contain '..'"
    return None


def resolve_under(root: Path, rel: str) -> Path | None:
    """Resolve rel under root, or None when it escapes the checkout."""
    root = root.resolve()
    candidate = (root / rel).resolve()
    if candidate == root or root in candidate.parents:
        return candidate
    return None


def read_text(path: Path) -> str:
    """Read a file as UTF-8 text; unreadable content reads as empty."""
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def strip_fenced_code(text: str) -> str:
    """Drop fenced code blocks so links inside them are not scanned."""
    kept: list[str] = []
    fence: str | None = None
    for line in text.splitlines(keepends=True):
        stripped = line.lstrip()
        if fence is None and stripped.startswith(("```", "~~~")):
            fence = stripped[:3]
            continue
        if fence is not None and stripped.startswith(fence):
            fence = None
            continue
        kept.append(line)
    return "".join(kept)


def extract_links(text: str) -> list[str]:
    """Extract Markdown link URLs from text, ignoring fenced code."""
    text = strip_fenced_code(text)
    urls = [match.group(1) for match in INLINE_LINK_RE.finditer(text)]
    urls.extend(match.group(1) for match in REF_DEF_RE.finditer(text))
    return urls


def parse_entrypoint_command(command: str) -> tuple[str, str] | None:
    """Map a documented command to (kind, name), or None if unsupported."""
    parts = command.split()
    if len(parts) == 2 and parts[0] in ("just", "make"):
        return parts[0], parts[1]
    if len(parts) == 3 and parts[0] == "npm" and parts[1] == "run":
        return "npm", parts[2]
    return None


def just_defines(text: str, recipe: str) -> bool:
    """Whether a justfile text defines a top-level recipe, text only."""
    pattern = rf"(?m)^@?{re.escape(recipe)}(?=[\s:])[^:\n]*:(?!=)"
    return re.search(pattern, text) is not None


def make_defines(text: str, target: str) -> bool:
    """Whether a Makefile text defines a top-level target, text only."""
    pattern = rf"(?m)^{re.escape(target)}\s*:(?!=)"
    return re.search(pattern, text) is not None


def classify_ref(url: str) -> str | None:
    """Extract a ref segment from a URL, or None when there is none."""
    match = RAW_HOST_REF_RE.match(url) or WEB_REF_RE.search(url)
    return match.group(1) if match else None


def load_manifest(path: Path) -> tuple[Manifest | None, list[str]]:
    """Load and strictly validate a baseline manifest."""
    try:
        with open(path, "rb") as handle:
            data = tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        return None, [f"cannot read baseline manifest {path}: {exc}"]

    errors: list[str] = []
    unknown = sorted(set(data) - TOP_LEVEL_KEYS)
    if unknown:
        errors.append(f"unknown manifest key(s): {', '.join(unknown)}")

    schema = data.get("schema")
    if schema != SUPPORTED_SCHEMA:
        errors.append(
            f"manifest must declare schema = {SUPPORTED_SCHEMA} (got {schema!r})"
        )

    version = data.get("workflow_version")
    if not _is_filled_str(version):
        errors.append("workflow_version must be a non-empty string")

    commit = data.get("workflow_commit")
    if commit is not None and not (
        isinstance(commit, str) and FULL_SHA_RE.fullmatch(commit)
    ):
        errors.append(
            "workflow_commit must be a full 40-hex workflow commit SHA "
            f"(got {commit!r})"
        )
        commit = None

    baseline_files = data.get("baseline_files")
    if not isinstance(baseline_files, list) or not baseline_files:
        errors.append("baseline_files must be a non-empty array of relative paths")
        baseline_files = []
    seen_files: set[str] = set()
    for entry in baseline_files:
        if not _is_filled_str(entry):
            errors.append(
                f"baseline_files entries must be non-empty strings (got {entry!r})"
            )
            continue
        if entry in seen_files:
            errors.append(f"duplicate baseline_files entry: {entry}")
        seen_files.add(entry)
        reason = unsafe_path_reason(entry)
        if reason:
            errors.append(f"baseline_files entry {entry!r}: {reason}")

    command: str | None = None
    skip: str | None = None
    entrypoint = data.get("entrypoint")
    if not isinstance(entrypoint, dict):
        errors.append("entrypoint must be a table with 'command' or 'skip'")
    else:
        unknown_entry = sorted(set(entrypoint) - {"command", "skip"})
        if unknown_entry:
            errors.append(f"unknown entrypoint key(s): {', '.join(unknown_entry)}")
        if ("command" in entrypoint) + ("skip" in entrypoint) != 1:
            errors.append("entrypoint must set exactly one of 'command' or 'skip'")
        command = entrypoint.get("command")
        skip = entrypoint.get("skip")
        if command is not None and not _is_filled_str(command):
            errors.append("entrypoint.command must be a non-empty string")
            command = None
        if skip is not None and not _is_filled_str(skip):
            errors.append("entrypoint.skip must state a non-empty reason")
            skip = None
        if command is not None and parse_entrypoint_command(command) is None:
            errors.append(
                f"entrypoint.command must be one of: {SUPPORTED_COMMANDS}"
            )
            command = None

    link_pattern = None
    link_skip_minimum = None
    shared = data.get("shared_links")
    if not isinstance(shared, dict):
        errors.append("shared_links must be a table with a 'pattern' key")
    else:
        unknown_shared = sorted(set(shared) - {"pattern", "skip_minimum"})
        if unknown_shared:
            errors.append(f"unknown shared_links key(s): {', '.join(unknown_shared)}")
        value = shared.get("pattern")
        if not _is_filled_str(value):
            errors.append("shared_links.pattern must be a non-empty regular expression")
        else:
            try:
                link_pattern = re.compile(value)
            except re.error as exc:
                errors.append(
                    f"shared_links.pattern is not a valid regular expression: {exc}"
                )
        link_skip_minimum = shared.get("skip_minimum")
        if link_skip_minimum is not None and not _is_filled_str(
            link_skip_minimum
        ):
            errors.append(
                "shared_links.skip_minimum must state a non-empty reason "
                "for waiving the minimum versionable link requirement"
            )
            link_skip_minimum = None

    rules: list[ExceptionRule] = []
    exceptions = data.get("exceptions", [])
    if not isinstance(exceptions, list):
        errors.append("exceptions must be an array of tables")
    else:
        seen_patterns: set[str] = set()
        for index, item in enumerate(exceptions):
            if not isinstance(item, dict):
                errors.append(f"exceptions[{index}] must be a table")
                continue
            unknown_exception = sorted(set(item) - {"pattern", "kind", "reason"})
            if unknown_exception:
                errors.append(
                    f"exceptions[{index}] has unknown key(s): "
                    f"{', '.join(unknown_exception)}"
                )
            ex_pattern = item.get("pattern")
            ex_reason = item.get("reason")
            ex_kind = item.get("kind", "exception")
            if not _is_filled_str(ex_pattern):
                errors.append(
                    f"exceptions[{index}].pattern must be a non-empty "
                    "regular expression"
                )
                continue
            if not _is_filled_str(ex_reason):
                errors.append(
                    f"exceptions[{index}].reason must state why the exception exists"
                )
                continue
            if not _is_filled_str(ex_kind):
                errors.append(f"exceptions[{index}].kind must be a non-empty label")
                continue
            if ex_pattern in seen_patterns:
                errors.append(f"duplicate exception pattern: {ex_pattern}")
                continue
            seen_patterns.add(ex_pattern)
            try:
                compiled = re.compile(ex_pattern)
            except re.error as exc:
                errors.append(f"exceptions[{index}].pattern is invalid: {exc}")
                continue
            rules.append(
                ExceptionRule(
                    pattern=ex_pattern, reason=ex_reason, kind=ex_kind, compiled=compiled
                )
            )

    if errors:
        return None, errors
    return (
        Manifest(
            workflow_version=version,
            baseline_files=baseline_files,
            entrypoint_command=command,
            entrypoint_skip=skip,
            link_pattern=link_pattern,
            link_skip_minimum=link_skip_minimum,
            exceptions=rules,
            workflow_commit=commit,
        ),
        [],
    )


def check_baseline_files(
    root: Path, manifest: Manifest
) -> tuple[list[Finding], dict[str, str]]:
    findings: list[Finding] = []
    texts: dict[str, str] = {}
    for rel in manifest.baseline_files:
        path = resolve_under(root, rel)
        if path is None:
            findings.append(
                Finding("drift", f"baseline path escapes the checkout: {rel}")
            )
            continue
        if not path.exists():
            findings.append(Finding("drift", f"missing baseline file: {rel}"))
            continue
        if not path.is_file():
            findings.append(
                Finding("drift", f"baseline path is not a regular file: {rel}")
            )
            continue
        if path.stat().st_size == 0:
            findings.append(Finding("drift", f"empty baseline file: {rel}"))
            continue
        findings.append(Finding("ok", f"baseline file: {rel}"))
        texts[rel] = read_text(path)
    return findings, texts


def has_exact_commit_pin(manifest: Manifest, texts: dict[str, str]) -> bool:
    """Whether a versionable baseline link pins the declared commit.

    Scans the same Markdown links as the shared-guide link check, so an
    advisory version-label finding never rests on a link that the link
    check itself would reject, exempt or fence off.
    """
    commit = manifest.workflow_commit
    if commit is None:
        return False
    for text in texts.values():
        for url in extract_links(text):
            if not manifest.link_pattern.search(url):
                continue
            ref = classify_ref(url)
            if (
                ref is not None
                and FULL_SHA_RE.fullmatch(ref)
                and ref.lower() == commit.lower()
            ):
                return True
    return False


def check_version_documented(
    manifest: Manifest, texts: dict[str, str]
) -> list[Finding]:
    documented = next(
        (rel for rel, text in texts.items() if manifest.workflow_version in text),
        None,
    )
    if documented is not None:
        return [
            Finding(
                "ok",
                f"workflow version {manifest.workflow_version} "
                f"documented in {documented}",
            )
        ]
    if has_exact_commit_pin(manifest, texts):
        return [
            Finding(
                "advise",
                f"workflow version {manifest.workflow_version} not documented "
                "in any baseline file, but a shared guide link pins the exact "
                "declared workflow commit; document the human-readable "
                "version label too",
            )
        ]
    return [
        Finding(
            "drift",
            f"workflow version {manifest.workflow_version} "
            "not documented in any baseline file",
        )
    ]


def check_entrypoint(root: Path, command: str) -> list[Finding]:
    kind, name = parse_entrypoint_command(command)
    assert kind is not None, "command was validated at manifest load time"

    if kind in ("just", "make"):
        candidates = JUST_FILES if kind == "just" else MAKE_FILES
        found = next((fname for fname in candidates if (root / fname).is_file()), None)
        if found is None:
            return [
                Finding(
                    "drift",
                    f"no entrypoint file for command '{command}' "
                    f"(looked for: {', '.join(candidates)})",
                )
            ]
        text = read_text(root / found)
        defines = (
            just_defines(text, name) if kind == "just" else make_defines(text, name)
        )
        label = "recipe" if kind == "just" else "target"
        if defines:
            return [
                Finding(
                    "ok",
                    f"entrypoint {found} defines {label} '{name}' "
                    f"(command: {command})",
                )
            ]
        return [Finding("drift", f"{found} does not define {label} '{name}'")]

    path = root / NPM_FILE
    if not path.is_file():
        return [
            Finding(
                "drift",
                f"no entrypoint file for command '{command}' "
                f"(looked for: {NPM_FILE})",
            )
        ]
    try:
        data = json.loads(read_text(path))
    except json.JSONDecodeError:
        return [Finding("drift", f"{NPM_FILE} is not valid JSON")]
    scripts = data.get("scripts") if isinstance(data, dict) else None
    if isinstance(scripts, dict) and name in scripts:
        return [
            Finding(
                "ok",
                f"entrypoint {NPM_FILE} defines script '{name}' (command: {command})",
            )
        ]
    return [Finding("drift", f"{NPM_FILE} does not define script '{name}'")]


def classify_pin(
    ref: str, manifest: Manifest, url: str, rel: str
) -> tuple[str, str]:
    """Classify one versionable ref against the declared baseline.

    Returns ``(level, message)`` for the report line about this link.
    Only an exact ``workflow_version`` tag match or, when declared, an
    exact full 40-hex ``workflow_commit`` match is a pin; anything else
    — including abbreviated or unrelated commit SHAs — is drift.
    """
    where = f"{url} ({rel})"
    if ref == manifest.workflow_version:
        return "ok", f"shared guide link pinned to {ref}: {where}"
    commit = manifest.workflow_commit
    if commit is not None and FULL_SHA_RE.fullmatch(ref):
        if ref.lower() == commit.lower():
            return (
                "ok",
                f"shared guide link pinned to workflow commit {ref}: {where}",
            )
        return (
            "drift",
            f"shared guide link pinned to commit {ref}, expected the "
            f"declared workflow commit {commit}: {where}",
        )
    if SHA_RE.fullmatch(ref):
        if commit is not None:
            return (
                "drift",
                f"shared guide link pinned to abbreviated commit {ref}, "
                f"which cannot prove a baseline match; pin the full "
                f"40-hex workflow commit {commit} or the "
                f"{manifest.workflow_version} tag: {where}",
            )
        return (
            "drift",
            f"shared guide link pinned to commit {ref}, but the manifest "
            f"declares no workflow_commit to compare it with; pin the "
            f"{manifest.workflow_version} tag or declare workflow_commit: "
            f"{where}",
        )
    if VERSIONISH_RE.fullmatch(ref):
        return (
            "drift",
            f"shared guide link pinned to {ref}, "
            f"expected {manifest.workflow_version}: {where}",
        )
    return (
        "drift",
        f"shared guide link not pinned to "
        f"{manifest.workflow_version}: {where}",
    )


def check_links(manifest: Manifest, texts: dict[str, str]) -> list[Finding]:
    findings: list[Finding] = []
    ignored = 0
    versionable = 0
    for rel, text in texts.items():
        for url in extract_links(text):
            if not manifest.link_pattern.search(url):
                continue
            ref = classify_ref(url)
            if ref is None:
                # No ref segment (issue tracker, repository root, ...):
                # the link cannot carry a pin, so it is not versionable.
                ignored += 1
                continue
            versionable += 1
            rule = next(
                (r for r in manifest.exceptions if r.compiled.search(url)), None
            )
            if rule is not None:
                rule.used = True
            level, message = classify_pin(ref, manifest, url, rel)
            if level == "ok":
                findings.append(Finding("ok", message))
            elif rule is not None:
                findings.append(
                    Finding(
                        "exempt",
                        f"{rule.kind} exception: {url} ({rel}) — {rule.reason}",
                    )
                )
            else:
                findings.append(Finding("drift", message))
    if ignored:
        findings.append(
            Finding(
                "info",
                f"{ignored} shared guide link(s) without a ref segment ignored "
                "as non-versionable",
            )
        )
    # A checkout that removed its shared guide links must not read as
    # clean: require at least one matching versionable link by default.
    if versionable:
        findings.append(
            Finding(
                "ok",
                f"{versionable} matching versionable shared guide link(s) "
                f"across baseline files (minimum {MIN_VERSIONABLE_LINKS})",
            )
        )
    elif manifest.link_skip_minimum:
        findings.append(
            Finding(
                "skip",
                "minimum versionable link requirement waived (explicit): "
                f"{manifest.link_skip_minimum}",
            )
        )
    else:
        findings.append(
            Finding(
                "drift",
                f"no matching versionable shared guide link in any baseline "
                f"file (minimum {MIN_VERSIONABLE_LINKS}); shared guide links "
                "may have been removed — waive with shared_links.skip_minimum "
                "and a reason only if that is intended",
            )
        )
    for rule in manifest.exceptions:
        if not rule.used:
            findings.append(
                Finding(
                    "advise",
                    f"exception '{rule.kind}' matched no versionable links "
                    f"(pattern: {rule.pattern})",
                )
            )
    return findings


def run_checks(root: Path, manifest: Manifest) -> list[Finding]:
    findings: list[Finding] = []

    file_findings, texts = check_baseline_files(root, manifest)
    findings.extend(file_findings)
    findings.extend(check_version_documented(manifest, texts))

    if manifest.entrypoint_skip:
        findings.append(
            Finding(
                "skip",
                f"entrypoint check skipped (explicit): {manifest.entrypoint_skip}",
            )
        )
    elif manifest.entrypoint_command:
        findings.extend(check_entrypoint(root, manifest.entrypoint_command))

    findings.extend(check_links(manifest, texts))
    return findings


def print_report(
    root: Path, baseline: Path, manifest: Manifest, findings: list[Finding]
) -> None:
    print("fluxvale drift check")
    print(f"root: {root}")
    print(
        f"baseline: {baseline} (schema {SUPPORTED_SCHEMA}, "
        f"workflow {manifest.workflow_version})"
    )
    print()
    for finding in findings:
        print(f"[{finding.level}] {finding.message}")
    drift = sum(1 for finding in findings if finding.level == "drift")
    advise = sum(1 for finding in findings if finding.level == "advise")
    print()
    if drift:
        print(f"summary: {drift} drift, {advise} advisory — drift detected")
    else:
        print(f"summary: {drift} drift, {advise} advisory — no drift")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="drift.py",
        description=(
            "Check one checkout for drift from its adopted FluxVale "
            "workflow baseline. Offline, read-only, standard library only."
        ),
    )
    parser.add_argument(
        "--root", default=".", help="checkout to check (default: current directory)"
    )
    parser.add_argument(
        "--baseline",
        default=None,
        help=f"baseline manifest path (default: <root>/{MANIFEST_NAME})",
    )
    args = parser.parse_args(argv)

    root = Path(args.root).expanduser().resolve()
    if not root.is_dir():
        print(f"error: --root is not a directory: {root}", file=sys.stderr)
        return 2
    baseline = (
        Path(args.baseline).expanduser().resolve()
        if args.baseline
        else root / MANIFEST_NAME
    )

    if not baseline.is_file():
        print(f"error: no baseline manifest at {baseline}", file=sys.stderr)
        print(
            "note: drift checking is opt-in; commit fluxvale-drift.toml to the "
            "checkout root, or pass --baseline",
            file=sys.stderr,
        )
        return 2

    manifest, errors = load_manifest(baseline)
    if manifest is None:
        for error in errors:
            print(f"error: {error}", file=sys.stderr)
        return 2

    findings = run_checks(root, manifest)
    print_report(root, baseline, manifest, findings)
    drift = sum(1 for finding in findings if finding.level == "drift")
    return 1 if drift else 0


if __name__ == "__main__":
    sys.exit(main())
