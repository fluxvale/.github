# FluxVale engineering standards

Follow [the shared workflow](docs/workflow.md), adopted at v0.3.0
(f3a87eac78e80aa01432ca887bdff4e389f891f0). This repository uses the
distribution or documentation profile: journal and knowledge notes, the
reviewer procedure, the self-merge policy and pr-check are required;
post-merge verification is recommended. Release history and decision
records are optional here; `docs/decisions/` is the existing record.

## Verify locally

No build and no justfile; the workflow lets lightweight repositories
document native checks. Check staged whitespace with
`git diff --cached --check` and verify Markdown links. For tool changes
run the tool tests from the root with
`PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tools/<name>`;
for workflow changes validate the YAML first (actionlint, else a
Python parse). CI is the shared pr-check workflow: the organization
ruleset requires it, pinned to the adopted SHA above, on this
repository's default branch, so pr-check is required and merge-blocking
here as well. Runs here are dispatched by the organization ruleset from
the default-branch commit the ruleset pins, so `edited` does not re-run
the check: a title or body fix needs a push or a close/reopen. See
[the pr-check knowledge note](docs/knowledge/pr-check.md). The ruleset
model and the no-copy rule live in
[the shared workflow](docs/workflow.md).

## Practices

- Record investigation results in `docs/journal/` (index first) and
  subsystem invariants in `docs/knowledge/`; start entries from the
  journal template.
- Substantive changes get an independent review under
  `.agents/skills/pr-review/SKILL.md` before readiness.
- New decision records follow `docs/templates/decisions/` and continue
  the existing numbering.

## Self-merge

Agents never self-merge here. Changes to the standard, its templates,
shared tooling, automation or agent instructions need maintainer
approval of the current change, so leave PRs open for a maintainer to
merge. Self-merge is allowed only when the maintainer explicitly
permits it for the specific task. Protected paths: `AGENTS.md`,
`README.md`, `docs/`, `templates/`, `tools/` and `.github/workflows/` —
this repository is standards end to end, so treat every change as a
change to organization defaults.

## After merge

Verify the pr-check workflow on the merge commit, update the issue with
the outcome, remove only the task's clean worktree and merged branch,
and synchronize main. This repository has no deploy or rollout steps.

Keep public examples generic: never name private repositories, private
projects or operational details. Review changes to organization
defaults separately.
