# Workflow drift checker (pilot)

An opt-in, offline command that checks a single repository checkout for
drift from the [FluxVale workflow](../../docs/workflow.md) it adopted.
This pilots the reusable tooling evaluation tracked in
[issue #1](https://github.com/fluxvale/.github/issues/1). Like all
agent-facing instructions in this repository, changes here need
maintainer review.

## What it checks

A project opts in by committing a `fluxvale-drift.toml` manifest at the
checkout root that records the adopted baseline. The command then
verifies, offline and read-only:

1. **Documented baseline files** — every path in `baseline_files` exists,
   is a regular file and is non-empty.
2. **Version label** — the `workflow_version` tag appears literally in
   at least one baseline file, so human readers can see the adopted
   version. A missing label is drift, except in one case: when the
   manifest declares a `workflow_commit` and a shared guide link pins
   exactly that commit, the pin already proves the baseline and the
   missing label is only an advisory. Wrong or missing link pins fail
   the run in every case.
3. **Entrypoint** — the documented local check command has a real
   entrypoint defining it: `just <recipe>` (justfile), `make <target>`
   (Makefile) or `npm run <script>` (package.json), detected by parsing
   the file as text. A project may skip this check with an explicit
   reason instead.
4. **Shared guide links** — Markdown links in the baseline files that
   match `shared_links.pattern` carry a ref pinned to the adopted
   baseline: either the exact `workflow_version` tag, or — when the
   manifest declares `workflow_commit` — that exact full 40-hex
   commit. An arbitrary or abbreviated commit SHA never proves a
   baseline match. Links without a ref segment, such as an issue or the
   repository root, cannot carry a pin and are ignored. At least one
   matching versionable link must exist across the baseline files, so a
   checkout that removed its shared guide links fails the run; that
   requirement can be waived only explicitly, with a reason.

Links that stay unpinned on purpose must be covered by an explicit
exception with a pattern, a kind label and a reason — for example a
reference project that tracks the default branch, or an optional alias
entry file that carries no workflow version. An exception that matches
no link is reported as an advisory, so stale exceptions surface too.
Advisories do not fail the run.

## Usage

From a checkout of this repository:

```sh
python3 tools/drift/drift.py --root /path/to/project-checkout
```

`--baseline PATH` overrides the manifest location. The command also
runs against the synthetic fixtures committed next to it:

```sh
python3 tools/drift/drift.py --root tools/drift/fixtures/positive   # exit 0
python3 tools/drift/drift.py --root tools/drift/fixtures/negative   # exit 1
```

Exit codes: `0` no drift, `1` drift found, `2` usage or manifest
error.

## Manifest format

```toml
schema = 1
workflow_version = "v0.1"
# Optional: the full 40-hex workflow commit this baseline adopted.
# When declared, links may pin to that exact commit instead of the tag;
# abbreviated or unrelated SHAs are drift either way.
# workflow_commit = "0123456789abcdef0123456789abcdef01234567"

baseline_files = ["AGENTS.md", "docs/workflow-notes.md"]

[entrypoint]
command = "just check"
# or, with an explicit reason:
# skip = "Reference project; no local gate."

[shared_links]
pattern = 'github\.com/fluxvale/\.github/'
# Optional, with a reason, when no baseline link can carry a pin at all:
# skip_minimum = "Reference project; no versionable guide links."

[[exceptions]]
pattern = '/tree/main/examples/'
kind = "reference-project"
reason = "Reference project examples track the default branch."

[[exceptions]]
pattern = '/blob/main/CLAUDE\.md'
kind = "optional-alias"
reason = "Alias entry files are optional and carry no workflow version."
```

Every key is validated: unknown keys, duplicate entries and exceptions
without a reason are manifest errors. `baseline_files` paths must be
relative and resolve inside the checkout. `workflow_commit`, when
present, must be a full 40-hex commit SHA. Pin extraction understands
GitHub-style ref segments (`/blob/`, `/tree/`, `/raw/`, `/tag/`,
`/commit/`, `/commits/`) and `raw.githubusercontent.com` URLs. The
command is documented in the checked project's guide; this repository
owns only the check logic, never the project's workflow itself.

## Guarantees and limits

- Python 3.11+ from the standard library only (`tomllib`).
- Offline: no network access and no git commands.
- Read-only: the checked checkout is never modified.
- No execution: files are parsed as text; repository code never runs.
- Entrypoint detection covers top-level recipes and targets; namespaced
  or generated entrypoints need `skip` with a reason until supported.
- Links are checked for pins, not liveness: nothing is fetched, and a
  pin only helps when the shared repository published that ref. Only
  the exact `workflow_version` tag or the exact declared
  `workflow_commit` proves a match; a SHA that merely looks like one
  never does, and it cannot be resolved offline.
- The manifest records *what* to verify, never copies of the shared
  documents, so the workflow text can evolve without breaking checks.

## Tests

```sh
python3 tools/drift/test_drift.py
```

The fixtures are synthetic checkouts of a sample project; they contain
no real project data. Fixture links are test data, not documentation,
and are never fetched.
