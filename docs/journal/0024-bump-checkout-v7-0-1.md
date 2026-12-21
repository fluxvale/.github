# 0024 — Bump actions/checkout in the shared pr-check workflow

## Links

[Issue #24](https://github.com/fluxvale/.github/issues/24) and its pull
request. [Issue #26](https://github.com/fluxvale/.github/issues/26) is
settled by the dispatch evidence below.

## Problem

The shared, ruleset-required workflow pinned `actions/checkout` at
11d5960a326750d5838078e36cf38b85af677262 (v4.4.0), three major
versions behind the latest release. A full-SHA pin does not pick up
backported fixes automatically, and the releases in between contain
changes that had to be audited against this workflow's trust posture
before bumping. The release procedure for the ruleset-required
workflow also existed only as scattered remarks, and issue #24 asked
for it in one place.

## Findings

- Latest release at the time of work: v7.0.1, published 2026-07-20
  (`gh api repos/actions/checkout/releases/latest`). The tag resolves
  to 3d3c42e5aac5ba805825da76410c181273ba90b1, and the v4.4.0 tag
  resolves to the previously pinned 11d5960a…, confirming the old pin.
- Breaking changes audited against this workflow's usage
  (`pull_request`/`merge_group` triggers, `repository`/`ref`/`path`
  inputs, `persist-credentials: false`, multi-line sparse-checkout,
  `runs-on: ubuntu-latest`), from the release notes and the action.yml
  at v7.0.1:
  - v5.0.0 moved to the Node 24 runtime and requires runner v2.327.1
    or newer; GitHub-hosted `ubuntu-latest` satisfies it, so this
    matters only for self-hosted runners.
  - v6.0.0 persists credentials to a separate file instead of
    `.git/config`; moot here because `persist-credentials: false`
    means nothing is ever persisted.
  - v7.0.0 refuses to fetch fork pull-request head/merge code under
    `pull_request_target` and `workflow_run` unless
    `allow-unsafe-pr-checkout: true` is set (changelog 2026-06-18:
    "Safer pull_request_target defaults for GitHub Actions checkout").
    This workflow uses neither trigger and never checks out
    pull-request code, and the changelog states "Same-repository pull
    requests aren't affected, and the pull_request event is
    unchanged", so the refusal never fires here and the opt-out stays
    unset.
  - The action.yml at v7.0.1 still defines every input this workflow
    uses (`repository`, `ref`, `path`, `persist-credentials`,
    `sparse-checkout`) with unchanged defaults — cone-mode sparse
    checkout still defaults to true — and `runs: node24`.
- The pr-check run for this pull request's head (run 50839764817) is
  itself a ruleset dispatch: its job log, fetched through the jobs API,
  shows `workflow_ref` at the ruleset-pinned default-branch commit
  40fe61f and downloads the old `actions/checkout@11d5960a` pin, so the
  pull request's own workflow file never ran. The body edit at
  2026-12-21T16:03:47Z created no new run — `edited` does not re-run
  pr-check in this repository either; a title or body fix here needs a
  push or a close/reopen, as in every other targeted repository.
- The same run's log carries GitHub's "Node.js 20 is deprecated …
  forced to run on Node.js 24" warning against the old 11d5960a pin;
  v7.0.1 runs natively on node24, so the bump also removes that
  warning.
- No doc or example in this repository shows the checkout pin: a
  repository-wide grep for the old SHA, `checkout@` and `v4.4.0`
  matches only `.github/workflows/pr-check.yml`, so no documentation
  pin needed updating.
- Local gates, run in the foreground from the task worktree: the three
  tool test suites (pr-check 42, context 21, drift 29 tests, all OK),
  actionlint 1.7.12 with shellcheck 0.10.0 on the workflow (OK), a
  Markdown link check over the changed files, and `git diff --check`.

## Decisions

- Bump the pin to 3d3c42e5aac5ba805825da76410c181273ba90b1 with the
  `# v7.0.1` version comment, and leave the trust logic untouched:
  same triggers, same immutable-ref script checkout,
  `persist-credentials: false`, and `allow-unsafe-pr-checkout` unset —
  the step comment now records that the v7 default refusal is
  deliberate, so future bumps keep the opt-out unset.
- Document the release procedure in
  [docs/knowledge/pr-check.md](../knowledge/pr-check.md) as one list
  (merge to `main`; the maintainer re-pins the organization ruleset to
  the merge commit SHA; re-pinning invalidates the pr-check result on
  every open pull request in the targeted repositories, each needing a
  push, branch update or close/reopen; `edited` does not re-run
  ruleset-dispatched runs, so title or body fixes need a push or
  reopen; and ruleset-dispatched run logs 404 through
  `gh run view --log`, in this repository as elsewhere, so fetch them
  with `gh api repos/<owner>/<repo>/actions/jobs/<id>/logs`), with a
  shorter Releasing subsection in
  [tools/pr-check/README.md](../../tools/pr-check/README.md).
- Correct the `edited` claim wherever the repository documents it, on
  the dispatch evidence above: the knowledge note's dispatch bullets
  and release procedure, the workflow header and step comments
  (comment-only, no logic change), and the README Releasing
  subsection. Issue #26 is closed on that evidence.
- This journal entry and its index row record the release-note audit
  and the procedure.

## Follow-ups

- Maintainer review and merge; agent self-merge is forbidden for
  automation changes in this repository.
- After merge, the maintainer re-pins the organization ruleset to the
  merge commit SHA — that re-pin is the release. It invalidates the
  pr-check result on every open pull request in the targeted
  repositories; each needs a push or a close/reopen to re-run.
- This repository's own literal adopted SHA follows the release in a
  separate adoption change, as journal 0022 did for v0.3.0; it is
  deliberately not part of this change.
- `AGENTS.md` still says the workflow triggers normally on this
  repository's own pull requests; updating that protected file is left
  as a follow-up change.
