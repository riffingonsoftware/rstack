---
name: ship
description: Commit scoped changes and push them to the upstream branch, with or without a PR.
---

Use caller scope or inspect all local changes when asked to ship. Stop on unclear ownership or unrelated commits in the push. For push-only leave uncommitted work alone. Ask before destructive cleanup, reset, checkout or deletion.

1. Inspect status, staged and unstaged diffs, all untracked files and unpushed commits. Never commit unread files. Scan for credentials, keys, tokens, environment files, personal or sensitive data. On suspicion stop before commit or push. Give only filename and data kind and ask how to proceed.
2. Group related changes. Separate structural work. Run `deslop` per diff and confirm `prune-tests` for behavior or test changes. After cleanup edits rescan and repeat affected checks and required review before committing.
3. Follow repo convention or use `type(scope): subject` with area, short imperative subject and no final period. Add only missing facts in the body. Apply `unslop` preserving format.
4. Verify before committing, or before pushing when push-only. Report skipped checks. Stop on failure. Stage only intended hunks. Check staged diff, commit and recheck status per group. Preserve unrelated work.
5. Stop on explicit local-only scope. Otherwise confirm intended upstream, asking before setting one. Push current branch and confirm remote contains intended commits.

Report commits, sensitive-data scan, tests pruned, verification, confirmed remote branch and any unpushed or unconfirmed commits with blockers.
