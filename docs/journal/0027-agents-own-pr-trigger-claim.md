# 0027 — Correct the own-PR trigger claim in AGENTS.md

## Links

[Issue #27](https://github.com/fluxvale/.github/issues/27) and its pull
request.

## Problem

`AGENTS.md` ended its CI paragraph with "the same file also triggers
normally on this repository's own pull requests" — wording carried in by
the v0.3.0 adoption (journal 0022) from the pre-ruleset understanding of
journal 0020, when the workflow really did run here as a normal
`pull_request` workflow (0020's dispatch evidence: pull request #21 ran
from `refs/pull/21/merge`). Journal 0024 settled the actual behavior on
live evidence — a body edit at 2026-12-21T16:03:47Z created no new run —
and #25 corrected the knowledge note, the workflow header and step
comments, and the `tools/pr-check/README.md` Releasing subsection, but
left this protected file as an explicit follow-up, which issue #27
tracks.

## Findings

- [docs/knowledge/pr-check.md](../knowledge/pr-check.md) already carries
  the accurate model: the ruleset lists this repository among its
  targets, so a pull request here runs the ruleset-pinned
  default-branch copy of the workflow, never the pull request's own
  file; ruleset dispatch ignores all `pull_request` filters and uses the
  default activity types only — opened, synchronize, reopened — so
  `edited` does not re-run the check in any targeted repository, this
  one included, and a title or body fix needs a push or a close/reopen.
- A repository-wide grep for "triggers normally", "own pull requests"
  and "edited" leaves `AGENTS.md` as the only file asserting the wrong
  claim. Every other hit is either a historical record or an accurate
  statement: journals 0020 and 0022 describe the pre-ruleset era and
  the adoption decision (journal 0022: journals "are records, not
  current policy"), journal 0024 records this fix as deferred, and the
  workflow comment, the knowledge note and the tool README all state
  the ruleset-dispatch behavior correctly.
- Local gates, run in the foreground from the task worktree: the
  pr-check tool suite (42 tests, OK), a local validation of this pull
  request's title and body through `pr_check.py` with an event JSON
  file, a Markdown link check over the changed files, and
  `git diff --check`.

## Decisions

- Replace the "triggers normally" clause in `AGENTS.md` with a short
  accurate statement — runs here are dispatched by the organization
  ruleset from the default-branch commit the ruleset pins, `edited` does
  not re-run the check, and a title or body fix needs a push or a
  close/reopen — and link to
  [the pr-check knowledge note](../knowledge/pr-check.md) instead of
  duplicating its detail. No other wording in `AGENTS.md` changes.
- The knowledge note stays untouched: it is already accurate, and the
  journal entries stay untouched as historical records.
- This journal entry and its index row record the change.

## Follow-ups

- Maintainer review and merge; agent self-merge is forbidden for
  changes to `AGENTS.md` in this repository.
- After merge: verify pr-check on the merge commit, update the issue
  with the outcome, remove the task worktree and synchronize main.
- No ruleset, workflow or settings change is involved: the dispatch
  behavior itself is unchanged, only the documentation claim.
