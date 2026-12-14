---
name: open-pr
description: Prepare a pull request, open it ready for review and watch it to merge readiness.
---

# Open a PR

Follow repository instructions for branches, tooling, commit conventions and PR templates. Check the base, remote, status, untracked files, ancestry and full proposed diff. Use the current worktree when it contains only the intended change. Otherwise prefer an isolated worktree. Stop on ambiguous scope, mixed work, conflicts, sensitive data, missing permissions or unsafe history changes. Never discard user work.

Plan small, ordered, independently landable commits. Amend only a just-made unshared commit when the fix belongs in it. Ask before rewriting shared history or force-pushing. Use the configured stacking tool for dependent PRs. Branch independent work from the base. Rebase on the latest base before substantial stack work.

Run `deslop` on any previously committed changes that skipped it. Use `no-comments` on the complete PR diff before review. Verify and independently review the final change as required. Use `ship` for scoped commits and pushes. If cleanup changes the reviewed code, repeat affected verification and review before publication.

## Write the PR

Use a short imperative `type(scope): subject` title. Name a real symbol when useful. Preserve required issue keys. Write a one-minute briefing under 40 lines. Use these level-two headings in order. Drop empty sections. Always include Verification.

1. Why. State the goal and a concrete failing case when one exists.
2. What changed. Explain how the change solves the problem.
3. Scope. Name boundaries a reviewer could misunderstand.
4. Tradeoffs. Explain rejected alternatives a reviewer would ask about.
5. Blast Radius. Identify what could break and who would notice.
6. Verification. State what you ran, how closely it exercised the real path and what happened. Name any checks you could not run.

Apply `unslop` to the title and description. Attach visual evidence when it proves a claim.

## Open and watch

Use the configured PR author and tool. Open each PR ready for review with `draft: false`. Check the actual PR, correct draft status and confirm its head matches the pushed commit. On GitHub, run `gh pr view <number>` before reporting status.

A subagent returns the URL, head SHA, checks and reviews to the parent. The parent owns monitoring for every PR its subagents open. For one PR, the owner starts `babysit-pr` immediately. For a stack, open every PR first, then watch each. Report each URL and current status. Finish at merge readiness or a reported blocker. Opening a PR never authorizes merging.
