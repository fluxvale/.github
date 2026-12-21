# FluxVale development workflow v0.3

**Status** — Organization baseline. Existing project requirements remain in force.
Repositories adopt profile requirements through their own pinned adoption PR.
pr-check is merge-blocking organization-wide: one organization ruleset requires
the shared workflow in fluxvale/.github, and repositories keep no copy of it.
Adopt changes to review authority and branch protections explicitly.

## Start with the issue

Find or open an issue describing the problem, acceptance criteria and scope.
Settle design questions that affect other projects before implementation.
Read the repository guide, relevant decisions and subsystem notes. Keep
unrelated cleanup separate.

From the main checkout, use a unique sibling worktree for each task.
For example, for issue 42 in a repository named sample, run

```sh
git fetch origin main
git worktree add --no-track -b fix/retry-limit ../sample-wt-42-retry-limit origin/main
cd ../sample-wt-42-retry-limit
```

Leave other worktrees untouched. Isolate ports, caches and state where
concurrent tasks could interfere. Stop on contention. Stage explicit paths
and inspect both the staged diff and the complete branch diff.

## Verify locally

Use mise for deliberate tool pins and commit supported lockfiles. Prefer
`mise install` and `mise x -- just check` from the project root. Wrap existing
native checks. Document any setup dependencies, network use or exceptions.

| Command | Contract |
| --- | --- |
| `just` | List available recipes |
| `just check` | Run local PR verification without production access or deployment |
| `just fmt` | Apply supported formatting on request |
| `just lint` | Report static analysis and formatting failures without modifying sources |
| `just test` | Run repeatable tests with isolated fixtures |
| `just hygiene` | Check repository-specific file and generated artifact rules |

Expose relevant recipes only. CI may split the same checks into separate jobs.
List privileged, platform-specific and live integration checks separately.
Report failed or unavailable checks explicitly. Add regression coverage for
bug fixes and tests for changed behavior.

## Open a draft

Use a Conventional Commit title such as `fix(api): bound retries`.
Use `Closes #42` for completed work, `Refs #42` for partial work and
`Part of #42` for a slice of an umbrella issue.
Describe the reason, affected behavior, evidence and any recovery steps.
Include before and after evidence where it improves review. Sanitize artifacts.

pr-check is merge-blocking across the organization. An organization ruleset
requires the shared pr-check workflow stored in fluxvale/.github, pinned to a
full commit SHA, on the default branches of the active repositories. The
shared workflow validates the conventional title and issue reference on every
pull request; repositories must not keep their own copy of it, and
repository-specific PR metadata rules beyond the shared ones stay in the
repository as additional checks. Change the shared rules in one place; a
release is a single SHA bump in the ruleset.

Update documentation in the same change. A decision records a durable
trade-off, knowledge describes current invariants, a journal preserves
investigation results and a runbook explains an operation. Use existing
locations, starting new ones from the [templates](templates/). Link
between them and write only what future readers need. Record notable
changes in the project's release history as the profile requires.

## Review and merge

1. Get an independent review of substantive changes using the project's
   reviewer procedure, built from the [reviewer template](templates/pr-review/SKILL.md)
   and [review checklist](review.md). Review the full diff against the
   target branch. Record the reviewed commit, findings and verification gaps.
2. Fix blocking defects or resolve disagreements with evidence. Track
   actionable advice that falls outside scope. Review subsequent changes
   before readiness. Escalate ambiguous risks or three consecutive rounds
   with blockers to a maintainer.
3. Resolve threads, mark ready and verify required checks for the latest
   revision. Revalidate if changes to the base could affect the result.
   A skipped required check needs investigation.
4. Confirm merge authority below. Squash merge through a PR. Verify CI
   for the merge commit and any project-specific rollout checks. Report
   failures and follow the project's recovery procedure.
5. Remove only the task's clean worktree and merged branch, synchronize
   main when safe and update the issue with the outcome.

### Merge authority

| Change | Required decision |
| --- | --- |
| Routine, isolated work | Agent self-merge only where explicitly permitted by the project and task |
| Review rules, CI, agent instructions, trust boundaries, breaking contracts or production impact | Maintainer approval of the current change |
| Destructive migration, credential operation or irreversible action | Explicit authorization for the operation and review of recovery steps |

Use the stricter rule when categories overlap. Automated review never grants
additional authority. Document any exceptions for bots or incident response
in the owning project.

## Repository profiles

| Profile | Evidence to add to the shared workflow |
| --- | --- |
| Application | Behavior tests, compatibility and user-visible evidence where relevant |
| Infrastructure | Rendered changes, affected environments, reconciliation and recovery |
| Library or provider | Consumer compatibility, examples and release checks |
| Distribution or documentation | Focused installation, link or content checks as appropriate |

### Required practices

| Practice | Application | Infrastructure | Library or provider | Distribution or documentation |
| --- | --- | --- | --- | --- |
| Release history: Unreleased section, entry per notable change, PR link | Recommended | Optional | Required | Optional |
| Decision records: numbered, from the shared template | Required | Optional | Recommended | Optional |
| Issue journal and subsystem knowledge notes | Required | Required | Required | Required |
| In-repo reviewer agent procedure | Required | Required | Required | Required |
| Self-merge policy: explicit conditions, protected paths | Required | Required | Required | Required |
| Context slices from the shared context export tool | Optional | Optional | Optional | Optional |
| Before and after evidence for visual or behavioral changes | Recommended | Optional | Optional | Optional |
| Post-merge verification and worktree teardown | Required | Required | Required | Recommended |
| pr-check: shared workflow required by an organization ruleset; repositories keep no copy, repo-specific PR metadata rules stay in the repo | Required | Required | Required | Required |

Required applies in every repository of the profile, Recommended unless the
local guide records a deviation, Optional where useful and N/A where the
practice does not fit the profile. Lightweight repositories may document a
native check directly. Record deviations in the local guide.
