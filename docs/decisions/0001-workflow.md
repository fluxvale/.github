# 0001 — Adopt a shared development workflow

Status — Accepted on merge

Projects use different test commands and review mechanisms. Copying a complete
project setup would also copy its assumptions about languages, access and risk.

Publish a small workflow with local adoption PRs. Keep examples in a neutral
directory and preserve local requirements. Review updates to shared automation
through pinned revisions when introducing reusable checks.

This requires some manual synchronization across projects. Revisit after two
different projects have exercised the workflow. Compare local and CI results,
review effort and exceptions before expanding automation.
