# Reviewer guide for structured independent review evidence

This guide turns the [independent review checklist](../../docs/review.md)
into a repeatable procedure with machine-checkable evidence documents. It is
written for any FluxVale reviewer; projects may adapt it and record local
deviations. The companion [validator](validate_review.py) checks the
structure of what you write; it does not check the truth of it.

Keep evidence generic and public: no private repository names, internal
links, credentials, customer data or deployment details. The examples under
[examples/](examples/) use a fictional `sample-org/widgets-service` and
placeholder commit ids.

## Authority

A review report informs humans; it approves nothing. Merge authority follows
the [workflow](../../docs/workflow.md#review-and-merge). The validator never
posts, comments, approves or merges, and no exit code grants additional
authority. Reviews of changes to review rules, CI, agent instructions or
trust boundaries require a maintainer regardless of evidence.

## Procedure

1. **Frame the review.** Read the issue, relevant decisions and the full
   diff from the target merge base to the proposed head. Record the exact
   head commit with `git rev-parse HEAD` in the reviewed checkout —
   abbreviated ids are not accepted because they do not bind to one commit.
2. **Test deliberately.** Run the project's local checks, then pick at least
   one boundary or failure case from the checklist and test it. Record what
   you ran, how, and the result (`pass`, `fail` or `not-run`). Record every
   check you could not run and why — a skipped check with no recorded gap
   is a defect in the evidence.
3. **Write blockers.** For each correctness issue record the location, a
   reproduction or concrete failure path, the impact and the smallest useful
   correction. One blocker per distinct defect; locations must be unique
   because re-reviews key dispositions to them.
4. **Separate advisories.** Advice that does not affect correctness goes in
   `advisories`, never in `blockers`.
5. **State the outcome.** Write `summary` explicitly. If there are no
   blockers, say so there, and still list verification gaps. A failing
   check must correspond to a blocker, or the evidence is contradictory.
6. **Validate offline.** Run the validator and fix every structural error
   before sharing. With `--repo <local checkout>` it also verifies that the
   recorded commits exist and the merge base is an ancestor of the head.
   Without it, the report itself flags the unverified binding as a gap.
   When validating evidence for an active PR, pin the head as well: pass
   `--expected-head <full commit id>` (the PR head, or `git rev-parse HEAD`
   in a checkout of the PR branch) so evidence recorded against an older
   head fails as stale once the PR is updated.
7. **Re-review after revisions.** Do not edit evidence for a commit that
   was already reviewed. Create a new document that supersedes the earlier
   one, binds to the new head commit, describes the delta, lists the checks
   you re-ran, and gives every prior blocker exactly one disposition:
   `resolved` (with evidence), `advisory` (downgraded, with rationale) or
   `open` (which must still appear as a current blocker). Escalate ambiguous
   risks or three consecutive rounds with blockers to a maintainer.
8. **Share.** Attach or link the evidence document in the PR after
   sanitizing it. Evidence may live in the project's private tracking only
   in generic form; the owning project decides storage.

## Evidence document reference

A document is a single JSON object. The schema id is
`fluxvale.review.evidence/0.1`.

| Field | Required | Content |
| --- | --- | --- |
| `schema` | yes | exactly `fluxvale.review.evidence/0.1` |
| `reviewed_commit` | yes | full 40- or 64-character lowercase hex id of the exact head reviewed |
| `merge_base` | yes | full commit id of the merge base, or `null` when not applicable |
| `date` | yes | ISO `YYYY-MM-DD` date of the review |
| `reviewer` | yes | public-safe reviewer name or role |
| `scope` | yes | diff range and the files or areas reviewed |
| `issue` | no | public issue or PR reference |
| `tested` | yes | array of `{what, how, result}`; `result` is `pass`, `fail` or `not-run` |
| `blockers` | yes | array of `{location, failure_path, impact, correction}` |
| `advisories` | yes | array of `{location, suggestion}` |
| `gaps` | yes | array of `{check, reason}` |
| `summary` | yes | explicit outcome statement, including "no blockers" when true |
| `re_review` | no | re-review block, see below |

All string values must be non-empty. Unknown fields are rejected so that
documents cannot grow unreviewed meaning.

### Re-review block

| Field | Required | Content |
| --- | --- | --- |
| `supersedes` | yes | relative path to the superseded document; must resolve within the initial evidence directory |
| `delta` | yes | what changed between the two reviewed commits |
| `reverified` | yes | array of check names re-run for this round (at least one) |
| `blocker_dispositions` | as needed | array of `{prior_location, status, evidence}`; one per prior blocker |

`status` is `resolved`, `advisory` or `open`.

### Consistency rules

The validator enforces, at minimum:

- the schema id matches and no unknown fields are present;
- commit ids are full, lowercase hex, and (with `--repo`) exist in the given
  local checkout, with the merge base an ancestor of the reviewed commit;
- with `--expected-head`, the top-level `reviewed_commit` equals the
  expected head exactly (superseded documents in the chain are exempt);
- a `fail` in `tested` implies at least one blocker;
- a `not-run` (or empty `tested`) implies at least one recorded gap;
- blocker locations are unique within a document;
- `supersedes` paths are relative and resolve within the directory of the
  initial evidence document — absolute, `..` and symlink escapes are
  rejected;
- a re-review binds to a new commit, its prior evidence is valid, every
  prior blocker has exactly one disposition, and an `open` disposition
  matches a current blocker;
- when the prior commit is not an ancestor of the new head (for example
  after history rewriting), the tool reports the unprovable delta basis as
  a gap rather than an error.

## Sanitization and review budgets

Remove private material before writing evidence: internal host names,
repository paths, credentials, customer identifiers and anything covered by
the project's confidentiality rules. The validator cannot detect private
data; sanitization is the reviewer's responsibility. Follow local review
budgets. Reviews of organization defaults and agent instructions always
require a maintainer, per the repository guide.

## What the validator cannot check

Whether the reviewer actually ran the commands, whether the claims match
the code, whether referenced issues exist, and whether the evidence is
free of private data. Treat validation as a floor, not a substitute for
reading the diff.
