# 0018 — Adopt shared workflow v0.2.0

## Links

[Issue #18](https://github.com/fluxvale/.github/issues/18) and its pull
request.

## Problem

This repository publishes workflow v0.2
(5ad4660b13f25fd2126b0311014275a8e6bbecdd) but had not adopted the
practices that revision requires: no issue journal, no knowledge notes,
no in-repo reviewer procedure, no self-merge policy and no pr-check
workflow. #17 deferred the repository's own adoption to a separate
change.

## Findings

- The distribution or documentation profile requires the journal and
  knowledge notes, the reviewer procedure, the self-merge policy and
  pr-check; post-merge verification is recommended, release history and
  decision records optional. `docs/decisions/` already exists, so
  decision records reuse it.
- pr-check dry run over the last ten merged PRs (#17, #14, #12, #10,
  #8, #6, #5, #4, #3, #2) before adding the workflow: ten of ten pass.
  Every merged title is a Conventional Commit and every body carries a
  visible issue reference, so the checker at the pinned revision would
  have rejected none of the merged history.
- The repository has no justfile; the workflow lets lightweight
  repositories document native checks, so the local gates stay
  `git diff --cached --check`, Markdown link verification and, for tool
  or workflow changes, the tool tests and YAML validation.

## Decisions

- `AGENTS.md` pins v0.2.0 at the full SHA above and states the
  practices, the self-merge policy (no agent self-merge without
  maintainer permission for the task) and the post-merge steps.
- `.github/workflows/pr-check.yml` becomes the first workflow,
  advisory and non-required: it checks out this repository at the
  v0.2.0 SHA and never runs pull-request code. Promoting it to a
  required check stays a maintainer ruleset decision.
- The reviewer procedure links this repository's own `docs/review.md`
  at the pinned revision.
- `tools/README.md` keeps the placeholder pinned SHA (per #11 and #12)
  and moves its tag references from v0.1.0 to v0.2.0.

## Follow-ups

- Maintainer review and merge of the adoption pull request; the
  standard text itself does not change.
- Optional later: a ruleset decision to make pr-check merge-blocking,
  and release history if this repository starts cutting versions.
