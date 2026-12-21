# FluxVale engineering standards

[Read the v0.1 proposal](docs/workflow.md) · [Track the pilot](https://github.com/fluxvale/.github/issues/1)

A contributor moving between projects should know how to start work, verify a
change and get it reviewed. This public repository holds the common workflow.
Projects own their implementation, architecture and operational procedures.

## Try it in a repository

1. Pick the closest [profile](docs/workflow.md#repository-profiles). Compare the
   proposed workflow with the project's existing checks and review rules.
2. Open a focused adoption PR. Adapt the [agent guide](templates/AGENTS.md)
   and [PR template](templates/pull_request_template.md). Record the version,
   differences and rationale locally. Keep stricter controls in place.
3. Give contributors a single local check command. Exercise it from a clean
   worktree and verify that CI runs the same underlying checks.
4. Try one ordinary change and one change requiring maintainer review.
   Record missing checks, unexpected permissions and redundant steps in the
   project issue. Share sanitized lessons in the pilot.

The proposal is opt-in. Templates stay under `templates/` during the pilot.
Moving them into organization default locations requires a separate review.
See [decision 0001](docs/decisions/0001-pilot.md).

## Contribute here

Use the [workflow](docs/workflow.md) and link the rollout issue or a focused
follow-up. Check relative links and run `git diff --cached --check` before
pushing. This documentation bootstrap has no build. Keep examples public
and generic. Never include internal project names, private links or deployment
details in issues or changes here.
