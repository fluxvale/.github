# pr-check

[pr_check.py](pr_check.py) is a compact, standard-library-only checker that
validates pull request metadata from a local GitHub event JSON file: the
title must match a Conventional Commit pattern with a non-blank subject,
and the body must reference an issue. References are matched
case-insensitively with a positive, delimited number, so `Refs #0no` and
`Closes #12abc` fail, and references hidden inside HTML comments do not
count: GitHub's issue-closing parser reads the raw body, but the checker
deliberately ignores comment-hidden references so the visible description
carries the link. The checker makes no network calls and changes nothing
on disk.

Shared conventions and pinned consumption: [tools/README.md](../README.md).

`Closes #N` and `Refs #N` are the documented convention; `Fixes #N` and
`Resolves #N` are also accepted for compatibility with the reference
project's CI gate. The title check accepts the full Conventional Commit
type list; repositories may enforce a narrower set (the reference
project's CI omits `style` and `revert`).

## Usage

A minimal event file (`event.json`) to try the checks locally:

```json
{
  "pull_request": {"title": "fix: parse the rule", "body": "Fixes #42"}
}
```

```sh
python3 tools/pr-check/pr_check.py event.json
GITHUB_EVENT_PATH=event.json python3 tools/pr-check/pr_check.py
python3 tools/pr-check/pr_check.py --help
```

Exit codes: `0` valid, `1` a check failed, `2` a usage or input error
(missing file, invalid JSON, wrong-shaped event JSON, or extra
positional arguments). Run the
[tests](test_pr_check.py) from the repository root:

```sh
python3 -B -m unittest discover -s tools/pr-check -v
```

## Workflow example

Workflow v0.2 requires pr-check in every profile. Repositories adopt it
through a pinned workflow like the one below, added in their own adoption
PR; this repository ships no workflow file itself. Keep the trust
properties shown below: the script comes from an immutable checkout of
the trusted repository pinned by full commit SHA, the token is read-only,
and nothing from the pull request is ever checked out or executed — only
the event JSON is read.

```yaml
# Example only; placeholders stay generic.
name: pr-check
on:
  pull_request:
    types: [opened, edited, synchronize, reopened]
permissions:
  contents: read
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - name: Trusted script at an immutable ref (never PR code)
        uses: actions/checkout@<full-commit-sha-of-the-action>
        with:
          repository: example-org/.github
          ref: <full-commit-sha-of-tools/pr-check>
          persist-credentials: false
          sparse-checkout: |
            tools/pr-check
      - name: Validate PR title and body
        run: python3 tools/pr-check/pr_check.py "$GITHUB_EVENT_PATH"
```

Making pr-check block merges stays a per-repository ruleset decision.
Changes to automation and trust boundaries need maintainer review per
the repository guide.
