# Independent review checklist

Review the issue, relevant project decisions and diff from the target merge
base to the proposed head. Record the head SHA and describe what you tested.
Keep review artifacts free of private data. Follow local review budgets.

- Does the change solve the stated problem without unrelated changes?
- Which previously working case could fail? Test a boundary or failure case.
- Check affected callers, compatibility, data handling and recovery.
- For workflow changes, trace what runs on a fresh checkout and on a PR.
  Look for skipped gates, unexpected access and missing dependencies.
- Check that documentation and test expectations agree with actual behavior.

For each blocker, identify a location, reproduction or concrete failure path,
impact and smallest useful correction. Separate advisory suggestions from
correctness issues. If there are no blockers, state that and list any gaps.
After changes, verify fixes and review the delta under the project protocol.
A review report alone does not authorize a merge.
