# 0002 — Publish profile requirements

Status — Accepted on merge

Where the workflow left a practice optional, agents skipped it: journals,
knowledge notes and independent review were the first to go. The reference
project carried the full set and its later tasks reused that recorded
context instead of rediscovering it.

The required-practices table lives in the workflow. Journal, knowledge
notes, reviewer procedure, self-merge policy and pr-check are required in
every profile. Release history, decision records and post-merge
verification follow the profile columns. Templates for the release
history, decision records, journal, knowledge notes and reviewer
procedure live in docs/templates/.

Each repository adopts through a pinned adoption PR and records deviations
in its local guide. Making pr-check block merges stays a per-repository
ruleset decision. Revisit the table after adoption.
