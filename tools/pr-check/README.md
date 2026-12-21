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
project's CI gate, and `Part of #N` (case-insensitive) is accepted for
slice pull requests of an umbrella issue. The title check accepts the full
Conventional Commit type list; repositories may enforce a narrower set (the
reference project's CI omits `style` and `revert`).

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

## Shared workflow

Workflow v0.3 makes pr-check merge-blocking organization-wide. The shared
workflow [.github/workflows/pr-check.yml](../../.github/workflows/pr-check.yml)
in this repository is the single copy: an organization ruleset's "Require
workflows to pass before merging" rule requires it, pinned to a full commit
SHA of this repository, on the active repositories' default branches.
Repositories must not keep their own copy of the workflow, and
repository-specific PR metadata rules beyond the shared ones stay in the
repository as separate checks. Changing the shared rules happens here, and
a release is a single SHA bump in the ruleset.

Trust properties: the script comes from an immutable checkout of this
repository, the token is read-only (`contents: read`), and nothing from the
pull request is ever checked out or executed — only the event JSON is read.
In ruleset dispatch the workflow checks the script out at the same commit
GitHub resolved for the workflow file (`github.workflow_sha`), so the workflow
and the script always come from one release commit; in this repository's
own runs the workflow pins the adopted release SHA literally, so
pull-request head code is never executed. The documented ruleset
constraints — dispatch ignores `pull_request` filters and uses the default
activity types, `merge_group` must be declared for merge queues, no
`cancel-in-progress`, and the ruleset must target only default branches —
are recorded in
[decision 0003](../../docs/decisions/0003-central-pr-check-ruleset.md)
and the
[issue journal](../../docs/journal/INDEX.md).

### Releasing

A release is a merge to `main`, then the maintainer re-pins the
organization ruleset to the merge commit SHA. Re-pinning invalidates
the pr-check result on every open pull request in the targeted
repositories — each needs a push, a branch update, or a close/reopen to
run again — and ruleset-dispatched runs ignore `edited`, so a fixed
title or body needs a push or a reopen here as in every other targeted
repository. Logs of ruleset-dispatched runs, this repository's own
included, are not readable with `gh run view --log` (404); fetch them
with `gh api repos/<owner>/<repo>/actions/jobs/<id>/logs`.
The full procedure and its invariants live in
[knowledge: pr-check](../../docs/knowledge/pr-check.md).

Making pr-check block merges is an organization-level decision: the
maintainer configures and bumps the ruleset. Changes to automation and
trust boundaries need maintainer review per the repository guide.
