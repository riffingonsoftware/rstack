---
name: open-pr
description: Prepare a pull request, open it ready for review and watch it to merge readiness.
---

Follow repo workflow, tooling, conventions and templates. Check base, remote, status, untracked files, ancestry and full diff. Reuse a focused worktree or isolate. Stop for unclear scope, mixed work, conflicts, sensitive data, missing permission or unsafe history. Preserve user work.

Plan small ordered commits that land independently. Amend only the just-made unshared commit for a related fix. Ask before rewriting published history or force-pushing. Branch independent work from base. Use configured stacking tools for dependencies. Rebase on latest base before substantial stack work.

Run `deslop` on commits that missed it and `no-comments` on the full PR diff before review. Verify and obtain required independent review. Repeat affected checks and review after cleanup changes code. Use `ship` for commits and pushes.

Write a short imperative `type(scope): subject` title with required keys and useful symbols. Write the body for a reviewer who has the diff. Aim for 100 words, stay within 150 and use `## Verification` as the only heading.

1. Open with what was wrong or missing, with a concrete failure if any, and what this changes.
2. Add only what the diff can't show, such as what could break, what must ship first, what is left out on purpose or a rejected alternative the reviewer would ask about. Omit any that don't apply.
3. End with `## Verification`. State what you ran, the result and what is untested. Omit test names and routine lint and CI checks.

Apply `unslop` to both. Attach visuals that prove claims.

Use configured author and tool with `draft: false`. Check the live PR, correct draft status and match head to push. On GitHub run `gh pr view <number>` before reporting. Subagents return URL, head SHA, checks and reviews to the parent. The parent owns monitoring for every PR its subagents open. The owner starts `babysit-pr` immediately for one PR or on every layer once the stack is open. Report each URL and status through readiness or blocker. Opening never authorizes merging.
