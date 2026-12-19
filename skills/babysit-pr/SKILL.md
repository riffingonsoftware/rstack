---
name: babysit-pr
description: Get a GitHub PR ready to merge. Use after opening a PR or when asked to babysit, watch, or follow one.
---

Use requested PR or current branch PR. Ask on ambiguity. Read intent, repo instructions and diff. Confirm matching checkout and preserve unrelated work.

1. Check mergeability, CI and all review bots. Paginate inline threads including resolution, review bodies and issue comments. Track handled findings.
2. Validate against code and intent. Fix valid findings, CI failures and conflicts minimally in scope. Record reasons for skips. Never weaken checks. Escalate infrastructure and unrelated fixes.
3. Before ambiguous changes explain the conflict and recommendation and ask, especially for expanded scope or contradictory advice. Continue independent work. Promptly surface human feedback with author, link, request and needed decision. Never automatically reply, resolve threads or infer scope authorization.
4. For requested extra agent review use a fresh subagent and process findings likewise. Use `ship` for fixes. Ask before published amendments or force pushes.
5. Only the owning session watches. Await checks and bot reviews on the latest head and repeat. Use the harness watcher when available and end the turn. Otherwise poll in background with backoff and rate limits. Never sleep in foreground. Silence, a new comment or older green review proves nothing.

Require passing required checks, no conflicts, completed bot reviews, each actionable bot finding fixed or explicitly skipped and no blocking human request or decision. Stop at readiness, closure, merge or when only user decisions or reported blockers remain. Report stalls and access failures. Never merge without explicit authorization.

Return URL, purpose, fixes, reasoned skips, check and review status and pending human feedback.
