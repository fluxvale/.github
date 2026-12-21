# pr-check

The shared checker and its ruleset-required workflow. Code:
[pr_check.py](../../tools/pr-check/pr_check.py) and tests
[test_pr_check.py](../../tools/pr-check/test_pr_check.py); workflow:
[.github/workflows/pr-check.yml](../../.github/workflows/pr-check.yml).

- Ruleset dispatch and normal dispatch behave differently, and ruleset
  dispatch governs this repository too: the ruleset lists this
  repository among its targets, so a pull request here runs the
  ruleset-pinned default-branch copy of this file, never the pull
  request's own workflow file. Ruleset dispatch ignores all
  `pull_request` filters and dispatches the default activity types only
  — opened, synchronize, reopened — so a title or body edit does not
  re-run the check in any targeted repository, this one included; the
  next push does. Where no ruleset governs the file, it triggers
  normally and its declared activity types, `edited` among them, apply.
- The script checkout is never pull-request head code. In ruleset dispatch
  it checks out this repository at `github.workflow_sha` — the commit GitHub
  resolved for the workflow file, which the ruleset pinned — so one SHA
  bump in the ruleset releases workflow and script together. This
  repository's own runs are ruleset dispatches too, but the ruleset pin
  does not necessarily match the release this repository has adopted,
  so those runs pin the adopted release SHA literally instead.
  `github.workflow_sha` is not documented for ruleset dispatch; the fallback
  and the identity log step exist so a mismatch is visible, and the first
  dispatch after any ruleset change should be checked in the log.
- In this repository the check is not self-modifiable while the ruleset
  targets it: a pull request here runs the ruleset-pinned
  default-branch copy of the workflow, never the pull request's own
  file, so a PR cannot weaken the check that gates it — the same
  protection as every other targeted repository. The immutable script
  checkout still bounds what any run executes, and the no-self-merge
  policy still guards the release path: a change reaches the running
  check only through a maintainer's merge and ruleset re-pin.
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
  targeted repositories. After fixing a pull request title or body —
  here as in every other targeted repository, since the ruleset
  dispatch governs this one too — push again or close and reopen.
- Ruleset-dispatched runs — this repository's own included — cannot be
  read with `gh run view --log` (it 404s); fetch the pr-check job log
  through the jobs API instead:
  `gh api repos/<owner>/<repo>/actions/jobs/<id>/logs`.
- This repository's own literal adopted SHA follows the release in a
  separate adoption change (decision 0003); the workflow bump and the
  adoption are deliberately not one change.
