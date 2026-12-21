# tools

Shared checks for FluxVale repositories, distributed at pinned revisions
([decision 0001](../docs/decisions/0001-workflow.md)):

- [pr-check](pr-check/README.md) — validates PR titles and issue
  references from a local GitHub event JSON file.
- [context](context/README.md) — exports committed files from `HEAD` for
  an outside helper with no repository access.
- [drift](drift/README.md) — checks one checkout for drift from its
  adopted workflow baseline.

## Conventions

Python 3 standard library only; every tool is offline and read-only.
Python floor: pr-check 3.6+, context 3.7+, drift 3.11+ (`tomllib`). Exit
codes: `0` ok, `1` findings or rejection, `2` usage or environment error.
Tests, from the repository root (leaves no `__pycache__`):

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tools/<name>
```

## Consume at a pinned revision

Never track `main`: two checkouts would give different verdicts for the
same input. Pin the tag or, better, its full commit SHA
(`git rev-parse v0.2.0^{commit}`).

pr-check is not consumed by copy: workflow v0.3 requires it
organization-wide through the shared workflow in this repository (see
[pr-check](pr-check/README.md)), and repositories keep no workflow copy.
A repo-specific check beyond the shared ones is owned locally — the
repository's own script in its own workflow, not a copy of the shared
checker:

CI, in the consuming repository (`example-org/my-repo`):

```yaml
# repo-specific PR metadata rules, beyond the shared ones
- run: python3 tools/check_pr_metadata.py "$GITHUB_EVENT_PATH"
```

`context` and `drift` are still consumed at a pinned revision. Local,
from the consuming repository's root:

```sh
git clone --depth 1 --branch v0.2.0 https://github.com/fluxvale/.github.git \
  /tmp/fluxvale-standards
python3 /tmp/fluxvale-standards/tools/context/export_context.py
```

## Upgrade

Bump the pin through a deliberate PR in the consuming repository that
states what changed between tags. Never track `main`.
