---
name: ship
description: Commit scoped changes and push them to the upstream branch, with or without a PR.
---

# Ship

Use the caller's scope. When asked to ship without a narrower scope, inspect all local changes. Stop if ownership is unclear or a push would publish unrelated commits. Push verified commits by default. Honor an explicit request to keep them local. For a push-only request, leave uncommitted changes alone.

1. Inspect status, staged and unstaged diffs, every untracked file and every unpushed commit. Never commit an uninspected file. Scan for credentials, keys, tokens, environment files, personal data and other sensitive content. Stop before committing or pushing if you find suspect content. Name the file and kind of data without quoting it. Ask how to proceed.
2. For each new commit, group related changes and separate structural work. Run `deslop` on the intended diff. If behavior or tests changed, ensure `prune-tests` covered the affected code. If cleanup changed the diff, rescan it for sensitive content and repeat affected checks and required review before committing.
3. Follow the repository's commit convention. Otherwise use `type(scope): subject`. Name the area and use a short imperative subject without a trailing period. Add a body only for facts the subject omits. Apply `unslop` to both, preserving the format.
4. Stage only the intended hunks. Check the staged diff, commit and recheck status after each group. Leave unrelated changes untouched.
5. Verify the change. Report skipped checks. Stop on failure. Skip the push if the user explicitly requested local commits only.
6. Confirm the upstream is the intended destination and push the current branch to it. Ask before setting one. Confirm the remote branch contains the intended commits. If the push or confirmation fails, identify the affected commits and the blocker.

Ask before destructive cleanup, reset, checkout or deletion. Report the commits, sensitive-data scan, tests pruned, verification and the confirmed remote branch or any commits left local and why.
