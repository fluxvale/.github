# Independent review checklist

Review the issue, relevant project decisions and diff from the target merge
base to the proposed head. Record the full head commit SHA and describe what
you tested. Recheck the head before posting; if it moved, inspect the new
diff first. Keep review artifacts free of private data. Follow local review
budgets.

- Does the change solve the stated problem without unrelated changes?
- Which previously working case could fail? Test a boundary or failure case.
- Check affected callers, compatibility, data handling and recovery.
- For workflow changes, trace what runs on a fresh checkout and on a PR.
  Look for skipped gates, unexpected access and missing dependencies.
- Check that documentation and test expectations agree with actual behavior.

For each blocker, identify a location, reproduction or concrete failure path,
impact and smallest useful correction. Separate advisory suggestions from
correctness issues. If there are no blockers, state that and list any gaps.
A check that was skipped or not run is recorded as a gap, never omitted. A
pre-existing failure is recorded as such, not as a blocker of this change.
That rule classifies findings only; required checks and merge gates still
apply. After changes, verify fixes and review the delta under the project
protocol. Do not edit a review of an earlier head: record each round under
the project protocol as a new review on the new head, stating for each
earlier blocker whether it is resolved, downgraded to advisory, or still
open. A review report alone does not authorize a merge.
