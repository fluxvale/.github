# pr-check

The shared checker and its ruleset-required workflow. Code:
[pr_check.py](../../tools/pr-check/pr_check.py) and tests
[test_pr_check.py](../../tools/pr-check/test_pr_check.py); workflow:
[.github/workflows/pr-check.yml](../../.github/workflows/pr-check.yml).

- Ruleset dispatch and normal dispatch behave differently. In the source
  repository (this one) the file triggers normally on `pull_request` with
  its declared activity types, including `edited`. In every other
  repository it only runs as a ruleset workflow, where GitHub ignores all
  `pull_request` filters and dispatches the default activity types only —
  opened, synchronize, reopened. A title or body edit in a target
  repository does not re-run the check; the next push does.
- The script checkout is never pull-request head code. In ruleset dispatch
  it checks out this repository at `github.workflow_sha` — the commit GitHub
  resolved for the workflow file, which the ruleset pinned — so one SHA
  bump in the ruleset releases workflow and script together. In this
  repository's own runs the workflow file itself comes from the pull
  request, so those runs pin the adopted release SHA literally instead.
  `github.workflow_sha` is not documented for ruleset dispatch; the fallback
  and the identity log step exist so a mismatch is visible, and the first
  dispatch after any ruleset change should be checked in the log.
- In this repository the check remains self-modifiable: a
  `pull_request` run executes the pull request's own workflow file, so
  a PR here can weaken the check in that same PR and pass itself (the
  immutable script checkout bounds what the run executes, not what the
  workflow file may do), mitigated by the no-self-merge policy — while
  ruleset dispatch in other repositories always runs the ruleset-pinned
  copy, never the pull request's.
- `merge_group` runs cannot validate pull-request metadata (the event has
  no `pull_request` object), so the run just reports a conclusion for the
  merge queue; each pull request was already validated on its
  `pull_request` runs. Removing the `merge_group` trigger would break
  merge queues in target repositories.
- No `cancel-in-progress` in the workflow, ever: documented as unsupported
  for ruleset workflows, and a cancelled run leaves the required check
  without a conclusion.
- The check context is the job name `pr-check`; renaming the job breaks
  the ruleset requirement and any local references to the check.
- Open pull requests do not pick a newly required (or re-pinned) workflow
  until they receive a push, a branch update, or a close-and-reopen. Plan
  release bumps accordingly.
- The checker accepts `Closes`, `Fixes`, `Resolves`, `Refs` and `Part of`
  before `#N` (case-insensitive, positive delimited number, visible text
  only). `Part of #N` exists for slice pull requests of an umbrella
  issue. Same-repository `#N` references only: no `owner/repo#N` form is
  accepted for any keyword.

## Release procedure

A release of the shared workflow is two maintainer steps, in order:

1. Merge the change to `main` in this repository.
2. Re-pin the organization ruleset's "Require workflows to pass before
   merging" entry to the merge commit SHA.

What to expect around a re-pin:

- Re-pinning invalidates the pr-check result on every open pull request
  in the targeted repositories: each needs a new push, a branch update,
  or a close-and-reopen before pr-check reports again. List the open
  pull requests before re-pinning so none are forgotten.
- Ruleset-dispatched runs use the default activity types only, so an
  `edited` event (a title or body fix) does not re-run the check in the
  targeted repositories. After fixing a pull request title or body
  there, push again or close and reopen. In this repository the
  workflow also triggers normally, so `edited` still re-runs here.
- Ruleset-dispatched runs in other repositories cannot be read with
  `gh run view --log` (it 404s); fetch the pr-check job log through the
  jobs API instead: `gh api repos/<owner>/<repo>/actions/jobs/<id>/logs`.
- This repository's own literal adopted SHA follows the release in a
  separate adoption change (decision 0003); the workflow bump and the
  adoption are deliberately not one change.
