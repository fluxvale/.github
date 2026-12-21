# Sample widget agent guide

Synthetic fixture checkout for the drift checker: a drifted adopter.
The adopted version is still named, but the checkout drifted.

- **Workflow** — FluxVale workflow v0.1, with drifted links:
  [shared workflow](https://github.com/fluxvale/.github/blob/main/docs/workflow.md)
  is unpinned and the
  [review checklist](https://github.com/fluxvale/.github/blob/v0.2/docs/review.md)
  pins the wrong tag.
- **False pin** — the
  [archived copy](https://github.com/fluxvale/.github/commit/0123456789abcdef0123456789abcdef01234567)
  points at an arbitrary commit SHA, which proves no baseline match.
- **Reference** — the
  [sample reference project](https://github.com/fluxvale/.github/tree/main/examples/sample-reference)
  still tracks the default branch under its exception.

The recorded workflow notes file is missing from this fixture, and the
justfile no longer defines the documented check recipe.
