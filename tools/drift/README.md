# Workflow drift checker (pilot)

An opt-in, offline command that checks one repository checkout for drift from the
[FluxVale workflow](../../docs/workflow.md) it adopted, piloting the reusable tooling
evaluation in [issue #1](https://github.com/fluxvale/.github/issues/1).

**Distribution status:** this tool is not yet distributed at a pinned revision —
the repository publishes no tags. Consumption via a tagged release is tracked
separately in issue #1; run it from a checkout of this repository only.

## What it checks

A project opts in by committing a `fluxvale-drift.toml` manifest at the
checkout root. The command verifies, offline and read-only:

1. **Baseline files** — every path in `baseline_files` exists, is a
   regular file and is non-empty.
2. **Entrypoint** — the documented `just <recipe>` command has a top-level recipe in
   a justfile. Recipes defined only in justfiles reached through `import` are not
   seen; use an explicit `skip`.
3. **Shared guide links** — every Markdown link in the baseline files matching
   `shared_links.pattern` that carries a ref segment must be pinned to the exact
   `workflow_version` tag or the declared full 40-hex `workflow_commit`; anything
   else is drift. Links without a ref segment are ignored, and at least one pinned
   link must exist, so a checkout that removed its shared guide links fails the run.

Fenced code blocks are stripped before scanning, so example links inside fences are
not reported; an unclosed fence at end of file is an advisory, not drift. Links in
indented code blocks or inline code spans are still scanned.

## Usage

```sh
python3 tools/drift/drift.py --root /path/to/project-checkout
python3 tools/drift/drift.py --root tools/drift/fixtures/positive   # exit 0
python3 tools/drift/drift.py --root tools/drift/fixtures/negative   # exit 1
```

`--baseline PATH` overrides the manifest location. Exit codes: `0` no drift,
`1` drift found, `2` usage or environment error (Python < 3.11 included).

## Manifest format

```toml
schema = 1
workflow_version = "v0.1"
workflow_commit = "0123456789abcdef0123456789abcdef01234567"  # optional

baseline_files = ["AGENTS.md", "docs/workflow-notes.md"]

[entrypoint]
command = "just check"

[shared_links]
pattern = 'github\.com/fluxvale/\.github/'
```

`workflow_version` must be a release tag (`v` plus dotted digits, like `v0.1`),
never a branch name. Unknown keys, duplicates, absolute paths and `..` are
manifest errors (exit 2). Files are parsed as text only: repository code never
runs, nothing is fetched, the checkout never changes, and pins are checked for
shape, not liveness.

## Tests

Python 3.11+ (standard library only); fixtures are synthetic. From the repository root:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tools/drift
```
