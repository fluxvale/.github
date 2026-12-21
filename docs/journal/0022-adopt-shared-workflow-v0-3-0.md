# 0022 — Adopt shared workflow v0.3.0

## Links

[Issue #22](https://github.com/fluxvale/.github/issues/22) and its pull
request.

## Problem

This repository publishes workflow v0.3.0
(f3a87eac78e80aa01432ca887bdff4e389f891f0) but still adopted v0.2.0
(5ad4660b13f25fd2126b0311014275a8e6bbecdd): `AGENTS.md` pinned the old
revision and described the organization ruleset as merge-blocking "in
the other repositories"; the workflow's literal adopted SHA — used for
this repository's own runs, because here the workflow file comes from
the pull request — still checked out the v0.2.0 script; the reviewer
skill linked `docs/review.md` at the v0.2.0 SHA; and the
`tools/README.md` example pins showed v0.2.0. Journal 0020 left exactly
this adoption as a follow-up, and the organization ruleset now requires
the shared workflow on this repository's default branch as well.

## Findings

- The ruleset lists this repository among its targets, so pr-check is
  required and merge-blocking here too, not only in the other
  repositories. The old `AGENTS.md` wording implied otherwise; it is
  replaced, and no current policy document keeps advisory or
  failure-exception wording.
- The workflow needs no structural change: its security logic —
  same-commit checkout in ruleset dispatch, literal adopted SHA for
  this repository's own runs, read-only token, never checking out or
  executing pull-request head code — is untouched. Only the literal
  adopted SHA and its pin comment move to the v0.3.0 SHA, and the file
  is kept: it is the shared workflow itself.
- Local gates for this change, run in the foreground: actionlint on
  the changed workflow, a Markdown link check over the changed files,
  and `git diff --check`. The pr-check tool itself is unchanged; its
  unit tests still pass at this revision.
- pr-check validated the pull request: conventional title and a
  visible issue reference (`Closes #22`).

## Decisions

- `AGENTS.md` pins v0.3.0 at
  f3a87eac78e80aa01432ca887bdff4e389f891f0 and states pr-check is
  required and merge-blocking through the organization ruleset,
  including on this repository, while the same file also triggers
  normally on this repository's own pull requests. The ruleset model
  and the no-copy rule stay in `docs/workflow.md` rather than being
  restated here.
- `.github/workflows/pr-check.yml` bumps only the literal adopted SHA
  (and the pin comment) to
  f3a87eac78e80aa01432ca887bdff4e389f891f0.
- `.agents/skills/pr-review/SKILL.md` links `docs/review.md` at the
  v0.3.0 SHA, and `tools/README.md` example pins move to v0.3.0.
- `templates/pull_request_template.md` notes `Part of #N` as an
  accepted issue reference, matching the v0.3.0 checker and
  `docs/workflow.md`.
- The journal entries for #18 and #20 keep their historical account of
  the advisory era; they are records, not current policy.

## Follow-ups

- Maintainer review and merge; this repository's policy forbids agent
  self-merge for standards changes.
- After merge: verify pr-check on the merge commit, update the issue
  with the outcome, remove the task worktree and synchronize main.
- Ruleset configuration and bumps stay maintainer-owned
  (decision 0003).
