# Review evidence pilot

A reusable [reviewer guide](reviewer-guide.md) and a small offline validator
for structured independent review evidence, implementing the
[independent review checklist](../../docs/review.md) of the shared
[workflow v0.1](../../docs/workflow.md). This is a self-contained pilot for
the [rollout issue](https://github.com/fluxvale/.github/issues/1) (Refs #1):
it is not an organization default, and moving any part of it into
organization default locations requires a separate maintainer review per
[decision 0001](../../docs/decisions/0001-workflow.md).

The validator is Python 3 standard library only and runs fully offline. It
reads the evidence documents you pass, follows local `supersedes`
references, and with `--repo` runs local read-only `git` commands against
one checkout. It never contacts the network or a remote repository, never
posts or comments, and never approves or merges. A review report alone does
not authorize a merge.

## Contents

| Path | Purpose |
| --- | --- |
| `reviewer-guide.md` | How to produce structured review evidence |
| `validate_review.py` | Offline structural validator (Python 3, stdlib only) |
| `examples/` | Generic public example evidence documents |
| `tests/` | Unit tests, fixtures and negative cases |

## Usage

From a checkout of this repository:

```sh
python3 tools/review/validate_review.py tools/review/examples/no-blockers.json
python3 tools/review/validate_review.py tools/review/examples/re-review.json
python3 tools/review/validate_review.py --repo /path/to/local/checkout evidence.json
```

With `--repo`, the recorded `reviewed_commit` and `merge_base` must exist
in that checkout and the merge base must be an ancestor of the reviewed
commit. Without `--repo`, the report itself surfaces the unverified commit
binding as a tool gap. To write an evidence document, follow
[reviewer-guide.md](reviewer-guide.md); the examples are valid starting
points and stay generic.

Run the tests:

```sh
python3 -m unittest discover -s tools/review/tests
```

The suite needs only Python 3; the repository binding tests additionally
skip when `git` is unavailable. It writes only to a temporary directory.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | all documents valid and none records blockers (gaps may be listed) |
| 1 | usage error, unreadable file, invalid evidence or failed repository binding |
| 2 | all documents valid and at least one records blockers |

Exit code 0 reports evidence structure only. It is never an approval, and
automation must not treat any exit code as authority to merge.

## What the validator checks

- **Commit binding** — full 40/64-hex lowercase ids; optional verification
  against a local repository that the reviewed commit and merge base exist
  and are related, and for re-reviews that the prior reviewed commit is in
  the new head's history (reported as a gap when it is not).
- **Blockers** — each carries `location`, `failure_path`, `impact` and
  `correction`, with unique locations; a failing test must have a blocker.
- **Verification gaps** — skipped or unavailable checks must be recorded.
- **Re-review after revisions** — a new commit binding, a valid superseded
  document, re-verified checks, and an exact disposition of every prior
  blocker as `resolved`, `advisory` or `open`.
- **Schema discipline** — required fields, unknown-field rejection, enum
  values and ISO dates.

## Test fixtures and negative cases

`tools/review/tests/fixtures/` holds invalid documents together with
`manifest.json`, which maps each file to the error the validator must
report: wrong schema id, abbreviated or uppercase commit ids, invalid
merge base and date, missing summary, unknown (for example approval)
fields, incomplete blockers, contradictory test results, hidden gaps,
duplicate blocker locations, and re-reviews that reuse a commit, drop
dispositions, mark blockers open without carrying them, or reference
missing files. The examples under `examples/` double as the positive
fixtures and are validated by the same suite, so they cannot drift.

## Limitations

- Structural validation only. The tool cannot verify that claims are true,
  that commands were run, or that evidence is complete.
- Fully offline. It fetches nothing: issue references are recorded, not
  checked, and `--repo` must be a local checkout. No private repository is
  ever accessed.
- Sanitization stays manual. The tool cannot detect private material in
  evidence documents.
- Schema `fluxvale.review.evidence/0.1` is a pilot format; changes to it
  and to this directory follow the review rules for shared standards.
- No posting or integration. Producing, sharing and acting on evidence
  remain human steps.
- Python 3.9+ with a recent `git` for repository binding; other platforms
  are untested.
