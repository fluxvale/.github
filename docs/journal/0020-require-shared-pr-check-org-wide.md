# 0020 — Require the shared pr-check workflow organization-wide

## Links

[Issue #20](https://github.com/fluxvale/.github/issues/20) and its pull
request.

## Problem

pr-check was advisory and copied per repository: every repository kept its
own `.github/workflows/pr-check.yml` pinning the v0.2.0 script at
5ad4660b13f25fd2126b0311014275a8e6bbecdd. Making it merge-blocking needed
one centrally maintained workflow plus a verified understanding of how
ruleset-required workflows run, without ever executing pull-request head
code.

## Findings

What GitHub documents, checked from the live docs on 2026-12-21:

- Organization rulesets reached GitHub Team plans on 2025-06-16, and the
  announcement lists "requiring GitHub Actions workflows" among the
  organization-wide requirements
  ([changelog](https://github.blog/changelog/2025-06-16-organization-rulesets-now-available-for-github-team-plans/)).
  The "Require workflows to pass before merging" rule itself is documented
  in the Enterprise Cloud rendering of
  [Available rules for rulesets](https://docs.github.com/en/enterprise-cloud@latest/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets#require-workflows-to-pass-before-merging);
  the Free/Pro/Team rendering of that page still omits the section, so the
  maintainer should confirm the rule is offered in the organization
  settings before relying on it.
- The rule requires a workflow file under `.github/workflows` of a source
  repository whose visibility covers the targets: a public source workflow
  can run on any repository in the organization, so this public repository
  covers public and private targets (same page, "Using a workflow file").
- The [REST rulesets API](https://docs.github.com/en/rest/orgs/rules)
  accepts one workflow reference per entry with `path`, `ref`,
  `repository_id` and `sha`; the [2023-10-11
  changelog](https://github.blog/changelog/2023-10-11-requiring-workflows-with-repository-rules-is-generally-available/)
  confirms the file can be selected "from a specific branch, tag, or
  SHA". Community reports
  exist of tag-pinned rules never dispatching ("Expected — Waiting for
  workflow to run"), with branch refs working, so the SHA pin must be
  verified on one repository before the ruleset is widened.
- Supported triggers are `pull_request`, `pull_request_target` and
  `merge_group`; the workflow must declare at least one of them in `on:`,
  and ruleset dispatch ignores all filters — `types`, `branches`, `paths` —
  always dispatching the default activity types only (`pull_request`:
  opened, synchronize, reopened; `merge_group`: checks_requested) (same
  "Available rules" page, "Supported event triggers"). Declaring `edited`
  therefore matters only where the file triggers normally, which includes
  this repository's own pull requests.
- [Troubleshooting rules — ruleset
  workflows](https://docs.github.com/en/enterprise-cloud@latest/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/troubleshooting-rules#troubleshooting-ruleset-workflows):
  ruleset workflows must not use `cancel-in-progress` concurrency; they do
  not dispatch on `GITHUB_TOKEN` events; a merge queue needs the
  `merge_group` trigger or merges fail; a rule added or changed while a
  pull request is open does not run until a push, branch update or
  close-and-reopen; creating a repository under the rule may need bypass;
  the workflow file also triggers normally on the source repository's own
  pull requests unless gated with
  `if: github.repository != 'owner/source-repo'` — we want it to run, so
  no gate. "Available rules" adds that the rule blocks direct pushes, so
  the ruleset must target only branches changed through pull requests,
  never all branches.
- The `github`/`job` contexts are documented in the [Contexts
  reference](https://docs.github.com/en/actions/learn-github-actions/contexts):
  `github.workflow_sha` is "the commit SHA for the workflow file";
  `job.workflow_sha` is documented the same way for the workflow file that
  defines the current job, and the reference shows the co-located checkout
  pattern — `repository: ${{ job.workflow_repository }}` with
  `ref: ${{ job.workflow_sha }}` — to "check out its own source code …
  files co-located with the workflow definition". For jobs defined directly
  in a workflow file the values are equal, so the shared workflow uses
  `github.workflow_sha`, which actionlint 1.7.12 also accepts (its
  expression model predates the `job.workflow_*` properties). GitHub does
  not document these properties for ruleset dispatch specifically, so the
  shared workflow logs the resolved identity, falls back to the adopted
  literal SHA if the context is empty, and the first ruleset dispatch must
  be checked in the log before widening the ruleset.
- pr-check dry run: the new `Part of #N` keyword is a strict addition. The
  reference forms of the other keywords are same-repository `#N` only (no
  `owner/repo#N` support existed to extend), so no cross-repository form
  was added. A dry run of the updated checker over the last ten merged
  pull requests (#19, #17, #14, #12, #10, #8, #6, #5, #4, #3) passes ten
  of ten, matching the v0.2.0 result.
- Live dispatch on the pull request for this change (#21): the workflow
  ran as a normal `pull_request` workflow in this repository, the
  identity step logged
  `workflow_ref=fluxvale/.github/.github/workflows/pr-check.yml@refs/pull/21/merge`
  and `workflow_sha=4b1b83a446ebc11e0ddd20ce5cd34bbff42ff003` (the PR
  merge commit), and the checkout step logged
  `HEAD is now at 5ad4660` — the literal adopted SHA, not the PR merge
  SHA. This confirms that `github.workflow_sha` tracks the workflow
  file's own ref, and that for this repository's own runs that ref is
  pull-request-derived, which is exactly why the workflow pins the
  literal adopted SHA there. The v0.2.0 script then validated the pull
  request (OK: conventional title and issue reference).

## Decisions

- One shared workflow replaces the advisory copy:
  `.github/workflows/pr-check.yml` in this repository, stable job name
  `pr-check` (the check context), `pull_request` types
  opened/edited/synchronize/reopened plus `merge_group`
  `checks_requested`, `permissions: contents: read`,
  `actions/checkout` pinned by full SHA with `persist-credentials: false`,
  no concurrency block, and the script always checked out from an
  immutable ref of this repository — pull-request head code is never
  checked out or executed.
- Same-commit reference: ruleset dispatch checks the script out at
  `github.workflow_sha` (the commit the ruleset resolved for the workflow
  file), so one SHA bump in the ruleset releases workflow and script
  together; this repository's own runs use the literal adopted SHA
  (v0.2.0 today) with a fallback to the same literal if the context is
  unexpectedly empty.
- Ruleset dispatch cannot validate pull-request metadata on `merge_group`
  events, so the merge-queue run reports a conclusion only; the metadata
  was already validated on each pull request run.
- Documentation moves to workflow v0.3: `docs/workflow.md` states the
  organization-ruleset model and the no-copy rule, `tools/pr-check/README.md`
  describes the shared workflow, decision 0003 records the trade-off, and
  `docs/knowledge/pr-check.md` records the dispatch invariants.

## Follow-ups

- Maintainer: configure the organization ruleset (workflow path, source
  repository, full commit SHA, target repositories' default branches,
  bypass needs), verify the first dispatch log shows the pinned
  `github.workflow_sha`, then delete per-repository copies of the workflow.
- Maintainer: tag v0.3.0, then adopt it in this repository (update
  `AGENTS.md` and the workflow's literal pin to the release SHA).
- Revisit if GitHub documents different ruleset dispatch semantics.
