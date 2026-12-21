# pr-check local pilot

[pr_check.py](pr_check.py) is a compact, standard-library-only pilot that
validates pull request metadata from a local GitHub event JSON file: the
title must match a Conventional Commit pattern, and the body must
reference an issue with `Closes #N` or `Refs #N` (case-insensitive). It
makes no network calls and changes nothing on disk.

## Usage

```sh
python3 tools/pr-check/pr_check.py path/to/event.json
GITHUB_EVENT_PATH=path/to/event.json python3 tools/pr-check/pr_check.py
```

Exit codes: `0` valid, `1` a check failed, `2` usage or input error.
Run the [tests](test_pr_check.py) from the repository root:

```sh
python3 -B -m unittest discover -s tools/pr-check -v
```

## Advisory workflow example

This pilot ships no workflow file and activates nothing. If it is ever
promoted, keep the trust properties shown below: the script comes from an
immutable checkout of the trusted repository pinned by full commit SHA,
the token is read-only, and nothing from the pull request is ever
checked out or executed — only the event JSON is read.

```yaml
# Advisory example only; placeholders stay generic.
name: pr-check
on:
  pull_request:
    types: [opened, edited]
permissions:
  contents: read
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - name: Trusted script at an immutable ref (never PR code)
        uses: actions/checkout@<full-commit-sha-of-the-action>
        with:
          repository: example-org/.github
          ref: <full-commit-sha-of-tools/pr-check>
          sparse-checkout: |
            tools/pr-check
      - name: Validate PR title and body
        run: python3 tools/pr-check/pr_check.py "$GITHUB_EVENT_PATH"
```

Promotion would be a change to automation and trust boundaries, so it
needs maintainer review per the repository guide.
