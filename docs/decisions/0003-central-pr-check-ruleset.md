# 0003 — Enforce pr-check through one organization ruleset

Status — Accepted on merge

## Context

Every repository carried its own copy of the pr-check workflow pinning the
same shared script, and the check was advisory: a red or missing result did
not block a merge, and every standards change had to be copied repository by
repository. Decision 0002 left merge-blocking as a per-repository ruleset
decision, which produced drift instead of enforcement. Organization
rulesets, including the "Require workflows to pass before merging" rule, are
available on GitHub Team plans, so one centrally maintained workflow can
now cover the whole organization.

## Decision

Store the merge-blocking pr-check once, in this repository, as
`.github/workflows/pr-check.yml`, and require it with a single organization
ruleset: the "Require workflows to pass before merging" rule points at that
workflow path in this repository, pinned to a full commit SHA, on the active
repositories' default branches. Repositories delete their own copies of the
workflow and keep only repository-specific PR metadata rules beyond the
shared ones, as separate checks in the repository. In ruleset dispatch the
workflow checks the script out at the commit GitHub resolved for the
workflow file (`github.workflow_sha`), so one SHA bump in the ruleset releases
workflow and script together; in this repository's own runs the workflow
pins the adopted release SHA literally and never executes pull-request head
code.

## Consequences

Standards change in one place and every repository enforces the same
conventional-commit and issue-reference gate before merge, with a stable
check context `pr-check`. The ruleset must target only default branches
(the rule blocks direct pushes), the workflow must not use
`cancel-in-progress`, and ruleset dispatch ignores `pull_request` filters,
so title or body edits do not re-run the check in other repositories.
Open pull requests pick the required run up only after a push, a branch
update or a close-and-reopen, including after a ruleset ref bump. The
workflow declares `merge_group` so merge queues report a conclusion, while
the metadata itself is validated on each pull request run. A release is a
single SHA bump in the ruleset, with this repository's own literal pin
following in the adoption change. Revisit if GitHub documents different
dispatch semantics or a second shared check is needed.
