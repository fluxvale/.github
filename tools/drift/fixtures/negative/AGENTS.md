# Sample widget agent guide

Synthetic fixture checkout for the drift checker: a drifted adopter.
The same manifest as the clean fixture, but the checkout moved.

- **Workflow** — FluxVale workflow v0.1, with drifted links:
  [shared workflow](https://github.com/fluxvale/.github/blob/main/docs/workflow.md)
  is unpinned, the
  [review checklist](https://github.com/fluxvale/.github/blob/v0.2/docs/review.md)
  pins the wrong tag, and the
  [archived copy](https://github.com/fluxvale/.github/blob/0123456/docs/workflow.md)
  pins an abbreviated commit SHA.

The recorded workflow notes file is missing from this fixture, and the
justfile no longer defines the documented check recipe.
