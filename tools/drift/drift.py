#!/usr/bin/env python3
"""Detect workflow drift in a single repository checkout (pilot).

A checkout opts in by carrying a ``fluxvale-drift.toml`` baseline manifest recording
the FluxVale workflow it adopted. Offline and read-only, the command checks that
documented baseline files exist and are non-empty, the documented ``just <recipe>``
command has a justfile recipe, and that every shared-guide Markdown link carrying
a ref segment is pinned to the exact ``workflow_version`` tag or the declared full
40-hex ``workflow_commit``, with at least one pinned link existing.

Exit codes: 0 no drift, 1 drift found, 2 usage or environment error; see README.md.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11
    tomllib = None

MANIFEST_NAME = "fluxvale-drift.toml"
SUPPORTED_SCHEMA = 1
TOP_LEVEL_KEYS = {"schema", "workflow_version", "workflow_commit", "baseline_files",
                  "entrypoint", "shared_links"}
JUST_FILES = ("justfile", "Justfile", ".justfile")

# Markdown links: inline [text](url) and [label]: url; fences stripped first.
INLINE_LINK_RE = re.compile(r'\[[^\]\n]*\]\(\s*<?([^)\s>]+)>?(?:\s+"[^"]*")?\s*\)')
REF_DEF_RE = re.compile(r"(?m)^[ \t]{0,3}\[[^\]\n]+\]:\s*<?([^>\s]+)>?")

# Ref segments that can carry a version pin.
WEB_REF_RE = re.compile(r"(?:blob|tree|raw|tag|commit|commits)/([^/?#]+)")
RAW_HOST_REF_RE = re.compile(
    r"^https?://raw[.]githubusercontent[.]com/[^/\s]+/[^/\s]+/([^/\s?#]+)"
)
FULL_SHA_RE = re.compile(r"[0-9a-fA-F]{40}")
TAG_RE = re.compile(r"v\d+(?:\.\d+)+")


@dataclass
class Manifest:
    """A validated baseline manifest."""

    workflow_version: str
    baseline_files: list[str]
    entrypoint_command: str | None
    entrypoint_skip: str | None
    link_pattern: "re.Pattern[str]"
    workflow_commit: str | None = None


# One report line: (level, message), level "ok" or "drift"; advisories travel separately.
Finding = tuple[str, str]


def _filled_str(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def read_text(path: Path) -> str:
    """Read a file as UTF-8 text; unreadable content reads as empty."""
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def strip_fenced_code(text: str) -> tuple[str, bool]:
    """Drop fenced code blocks; True when a fence is open at EOF."""
    kept: list[str] = []
    fence: str | None = None
    for line in text.splitlines(keepends=True):
        stripped = line.lstrip()
        if fence is not None:
            fence = None if stripped.startswith(fence) else fence
            continue
        if stripped.startswith(("```", "~~~")):
            fence = stripped[:3]
            continue
        kept.append(line)
    return "".join(kept), fence is not None


def extract_links(text: str) -> list[str]:
    """Extract Markdown link URLs from fence-stripped text."""
    matches = list(INLINE_LINK_RE.finditer(text)) + list(REF_DEF_RE.finditer(text))
    return [match.group(1) for match in matches]


def load_manifest(path: Path) -> tuple[Manifest | None, list[str]]:
    """Load and strictly validate a baseline manifest."""
    try:
        with open(path, "rb") as handle:
            data = tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        return None, [f"cannot read baseline manifest {path}: {exc}"]

    errors: list[str] = []
    if unknown := sorted(set(data) - TOP_LEVEL_KEYS):
        errors.append(f"unknown manifest key(s): {', '.join(unknown)}")

    if data.get("schema") != SUPPORTED_SCHEMA:
        errors.append(f"schema must be {SUPPORTED_SCHEMA} (got {data.get('schema')!r})")

    version = data.get("workflow_version")
    if not _filled_str(version):
        errors.append("workflow_version must be a non-empty string")
    elif not TAG_RE.fullmatch(version):
        errors.append(f"workflow_version must be a release tag, not a branch "
                      f"name (got {version!r})")

    commit = data.get("workflow_commit")
    if commit is not None and not (isinstance(commit, str) and FULL_SHA_RE.fullmatch(commit)):
        errors.append(f"workflow_commit must be a full 40-hex workflow commit "
                      f"SHA (got {commit!r})")
        commit = None

    baseline_files = data.get("baseline_files")
    if not isinstance(baseline_files, list) or not baseline_files:
        errors.append("baseline_files must be a non-empty array of relative paths")
        baseline_files = []
    seen: set[str] = set()
    for entry in baseline_files:
        pure = PurePosixPath(entry) if _filled_str(entry) else None
        if pure is None:
            errors.append(f"baseline_files entries must be non-empty strings (got {entry!r})")
        elif entry in seen:
            errors.append(f"duplicate baseline_files entry: {entry}")
        elif pure.is_absolute() or ".." in pure.parts:
            errors.append(f"baseline_files entry {entry!r} must be a relative path without '..'")
        else:
            seen.add(entry)

    command, skip = None, None
    entrypoint = data.get("entrypoint")
    if not isinstance(entrypoint, dict):
        errors.append("entrypoint must be a table with 'command' or 'skip'")
    else:
        if unknown := sorted(set(entrypoint) - {"command", "skip"}):
            errors.append(f"unknown entrypoint key(s): {', '.join(unknown)}")
        if ("command" in entrypoint) + ("skip" in entrypoint) != 1:
            errors.append("entrypoint must set exactly one of 'command' or 'skip'")
        command, skip = entrypoint.get("command"), entrypoint.get("skip")
        if command is not None and not _filled_str(command):
            errors.append("entrypoint.command must be a non-empty string")
            command = None
        if skip is not None and not _filled_str(skip):
            errors.append("entrypoint.skip must state a non-empty reason")
            skip = None
        if command is not None:
            parts = command.split()
            if len(parts) != 2 or parts[0] != "just":
                errors.append("entrypoint.command must be of the form 'just <recipe>'")
                command = None

    link_pattern = None
    shared = data.get("shared_links")
    if not isinstance(shared, dict):
        errors.append("shared_links must be a table with a 'pattern' key")
    else:
        if unknown := sorted(set(shared) - {"pattern"}):
            errors.append(f"unknown shared_links key(s): {', '.join(unknown)}")
        value = shared.get("pattern")
        if not _filled_str(value):
            errors.append("shared_links.pattern must be a non-empty regular expression")
        else:
            try:
                link_pattern = re.compile(value)
            except re.error as exc:
                errors.append(f"shared_links.pattern is not a valid regular expression: {exc}")

    if errors:
        return None, errors
    return Manifest(version, baseline_files, command, skip, link_pattern, commit), []


def check_baseline_files(root: Path, manifest: Manifest) -> tuple[list[Finding], dict[str, str]]:
    """Check each baseline file; return findings and readable texts."""
    findings: list[Finding] = []
    texts: dict[str, str] = {}
    base = root.resolve()
    for rel in manifest.baseline_files:
        path = (base / rel).resolve()
        if path != base and base not in path.parents:
            findings.append(("drift", f"baseline path escapes the checkout: {rel}"))
        elif not path.exists():
            findings.append(("drift", f"missing baseline file: {rel}"))
        elif not path.is_file():
            findings.append(("drift", f"baseline path is not a regular file: {rel}"))
        elif path.stat().st_size == 0:
            findings.append(("drift", f"empty baseline file: {rel}"))
        else:
            findings.append(("ok", f"baseline file: {rel}"))
            texts[rel] = read_text(path)
    return findings, texts


def check_entrypoint(root: Path, command: str) -> list[Finding]:
    """Check that a justfile defines the recipe the command names."""
    recipe = command.split()[1]
    found = next((fname for fname in JUST_FILES if (root / fname).is_file()), None)
    if found is None:
        return [("drift", f"no entrypoint file for command '{command}' "
                          f"(looked for: {', '.join(JUST_FILES)})")]

    pattern = rf"(?m)^@?{re.escape(recipe)}(?=[\s:])[^:\n]*:(?!=)"
    if re.search(pattern, read_text(root / found)) is not None:
        return [("ok", f"entrypoint {found} defines recipe '{recipe}' (command: {command})")]
    return [("drift", f"{found} does not define recipe '{recipe}'")]


def check_links(manifest: Manifest, texts: dict[str, str]) -> tuple[list[Finding], list[str]]:
    """Check shared guide link pins; return findings and advisories."""
    findings: list[Finding] = []
    advisories: list[str] = []
    commit = manifest.workflow_commit
    expected = manifest.workflow_version + (f" or workflow_commit {commit}" if commit else "")
    pinned = 0
    for rel, text in texts.items():
        stripped, unclosed = strip_fenced_code(text)
        if unclosed:
            advisories.append(f"unclosed code fence at end of {rel}: rest of file not scanned")
        for url in extract_links(stripped):
            if not manifest.link_pattern.search(url):
                continue
            match = RAW_HOST_REF_RE.match(url) or WEB_REF_RE.search(url)
            if match is None:
                continue  # no ref segment (issue tracker, repository root, ...)
            ref = match.group(1)
            if ref == manifest.workflow_version or (commit and FULL_SHA_RE.fullmatch(ref)
                                                    and ref.lower() == commit.lower()):
                pinned += 1
                label = f"workflow commit {ref}" if FULL_SHA_RE.fullmatch(ref) else ref
                findings.append(("ok", f"shared guide link pinned to {label}: {url} ({rel})"))
            else:
                findings.append(("drift", f"shared guide link not pinned to "
                                          f"{expected}: {url} ({rel})"))
    if pinned:
        findings.append(("ok", f"{pinned} shared guide link(s) pinned across baseline files"))
    else:
        findings.append(("drift", f"no shared guide link pinned to {expected} in any "
                                  "baseline file; at least one is required"))
    return findings, advisories


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="drift.py", description="Check one checkout for drift from its adopted "
        "FluxVale workflow baseline. Offline, read-only, standard library only.")
    parser.add_argument("--root", default=".",
                        help="checkout to check (default: current directory)")
    parser.add_argument("--baseline", default=None,
                        help=f"baseline manifest path (default: <root>/{MANIFEST_NAME})")
    args = parser.parse_args(argv)

    if tomllib is None:
        print(f"error: Python 3.11+ is required (tomllib is unavailable); "
              f"this interpreter is {sys.version.split()[0]}", file=sys.stderr)
        return 2

    root = Path(args.root).expanduser().resolve()
    if not root.is_dir():
        print(f"error: --root is not a directory: {root}", file=sys.stderr)
        return 2
    baseline = Path(args.baseline).resolve() if args.baseline else root / MANIFEST_NAME
    if not baseline.is_file():
        print(f"error: no baseline manifest at {baseline}", file=sys.stderr)
        print("note: opt-in; commit a fluxvale-drift.toml or pass --baseline", file=sys.stderr)
        return 2

    manifest, errors = load_manifest(baseline)
    if manifest is None:
        print("\n".join(f"error: {error}" for error in errors), file=sys.stderr)
        return 2

    findings, texts = check_baseline_files(root, manifest)
    if manifest.entrypoint_skip:
        findings.append(("ok", f"entrypoint check skipped (explicit): {manifest.entrypoint_skip}"))
    elif manifest.entrypoint_command:
        findings.extend(check_entrypoint(root, manifest.entrypoint_command))
    link_findings, advisories = check_links(manifest, texts)
    findings.extend(link_findings)

    report = [f"[{lvl}] {msg}" for lvl, msg in findings] + [f"[advisory] {a}" for a in advisories]
    drift = sum(1 for level, _ in findings if level == "drift")
    print(f"fluxvale drift check\nroot: {root}\nbaseline: {baseline} (schema "
          f"{SUPPORTED_SCHEMA}, workflow {manifest.workflow_version})\n")
    print("\n".join(report))
    print(f"\nsummary: {drift} drift — {'drift detected' if drift else 'no drift'}")
    return 1 if drift else 0


if __name__ == "__main__":
    sys.exit(main())
