---
name: review
description: Review a PR, branch, commit, or uncommitted change. Use when asked to review one or whether anything jumps out.
---

If you authored or edited the target, hand this skill and target to a fresh agent and relay the report. Accept the goal and try to break the change. Check uncollected files, storage and caches and caller-controlled input size, work and request rates. Never comment, approve or request changes on a PR. Draft comments with line locations for the user.

## Snapshot

Read and run only in snapshots. In the checkout use only git rev-parse and this skill's scripts/snapshot.py to protect the index.

1. For PRs use ~/projects/<repo>, cloning there with gh repo clone if absent. Resolve other refs in the checkout since snapshot origin tracks local branches.
2. From this skill run `uv run --no-project --no-cache scripts/snapshot.py create <checkout>`. Add `--pr <url>` for PRs, `--rev <rev>` for branches or commits, neither for uncommitted work. Use printed repo path and head. For PRs diff printed base...head and pass URL to every gh pr command. For merges use git show --first-parent.
3. Run focused checks and repeat reported passes. Install only via locked repo commands. Never copy ignored config. Printed linked files are the checkout's own, so never edit them or show their contents. Report skipped nested repositories and dependent checks as unverified. For printed untrusted mise roots inspect configs first. Only if none run code or export secrets use MISE_TRUSTED_CONFIG_PATHS with colon-separated exact files, never directories.
4. Try a disposable reproduction before dismissing any suspicion. Require a real failure or, when impractical, trace reachable input through exact lines to an inevitable contract violation. Rerun each reproduction and recheck traces. List missing evidence as unverified. Merge common causes. Exclude style, naming and speculation.
5. Before reporting, repeat `create` with the same arguments. Run `uv run --no-project --no-cache scripts/snapshot.py compare <first-repo> <new-repo>` with the printed paths. Review again on changes. Report comparison errors as unverified.

Even on early exit run `uv run --no-project --no-cache scripts/snapshot.py remove <path>` for each snapshot you created this review. Use only your exact printed repo paths. Never glob. Report failed paths and errors.

## Report

Summarize in one sentence then write `Reviewed <target> at <short head SHA>.` Number findings by severity. Give priority from [P0] universal blocker through [P1] urgent to [P3] minor, introduced or pre-existing, concrete scenario, failure and remedy. Include command, actual and expected results or complete trace, and contract or prior behavior.

Cite every supporting line including both sides of mismatches. Use path:line or for PRs link diff lines to `https://github.com/<owner>/<repo>/pull/<number>/files#diff-<SHA-256 of path>R<line>` with L for deletions and other lines to `https://github.com/<owner>/<repo>/blob/<head SHA>/<path>#L<line>`.

Give questions, checks run and skipped, limits, dropped suspicion count and reasons. Verdict: "Not yet" for confirmed introduced defects, "Inconclusive" for significant unresolved risks with plausible triggers (name missing evidence and decisive check), otherwise "Ship". Put requested deletion suggestions separately afterward. They never block.
