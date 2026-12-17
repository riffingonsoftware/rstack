---
name: review
description: Review a PR, branch, commit, or uncommitted change. Use when asked to review one or whether anything jumps out.
---

# Review

Review adversarially. Try to break the change, and take the goal as given. Check for storage, files, or caches that nothing cleans up, and for input size, work, or request rate a caller can drive without limit; reviews have missed both, and one leak shipped and grew to 177 GB. Report a defect only when you can demonstrate the failure. Prefer a reproduction against the real code. When a run is impractical, trace a reachable input through the exact lines to a necessary contradiction with the contract. State what you did and did not execute. Keep style, naming and speculative risks out of findings. If the brief requests deletion suggestions, put them in a separate section after the verdict. They never block the change.

If you wrote or changed the target in this session, hand this skill and the target to a fresh subagent and relay its report.

Don't comment on, approve, or request changes on a PR; draft any comment for the user, with the line to put it on.

## Snapshot

Read and run everything in a snapshot of the target's head, never in the user's checkout. In the checkout, run only `git rev-parse` and this skill's `scripts/snapshot.py`; even `git status` and `git diff` can rewrite its index.

1. Find the checkout. For a PR, it's `~/projects/<repo>`; if that path doesn't exist, clone the repository there with `gh repo clone <owner>/<repo> ~/projects/<repo>`. Resolve any other ref, such as a branch's base, with `git rev-parse` in the checkout, because the snapshot's `origin/<branch>` is the checkout's local branch.
2. From this skill's directory, run `uv run --no-project --no-cache scripts/snapshot.py create <checkout>` with `--pr <url>` for a PR, `--rev <rev>` for a commit or branch, or neither for uncommitted changes. Work in the `repo:` path it prints.
   - For a PR, read the change as `git diff <base>...<head>` with the printed SHAs, because the checkout's branches can be weeks old. Pass the PR URL to every `gh pr` command, because `gh` can't find the repository from the snapshot.
   - For a merge commit, read the change with `git show --first-parent`.
3. Run the repository's focused checks and rerun any checks you were told passed. Before you drop a suspected defect, including one you found only by reading code, try to prove it with a small throwaway command in the snapshot. If neither a run nor a trace proves it because the snapshot lacks something, such as credentials or a cluster, list it as unverified instead of dropping it. Install dependencies only with the repository's locked install command, such as `npm ci`. `create` prints an `untrusted:` path for mise config when the snapshot's mise config differs from the checkout's working tree or the checkout doesn't trust it, and mise skips that config. To use it, read its config files, and only if no line runs code or exports a secret, prefix commands with `MISE_TRUSTED_CONFIG_PATHS=<file>:<file>` naming those files. A folder there would also trust every config below it. If a check needs ignored config such as `.env`, list it as unverified instead of copying the config.
4. Rerun each reproduction and recheck each trace. Keep only findings whose output or trace still proves the defect. Merge findings that share a root cause.
5. Record the head SHA. Before reporting, rerun `create` and compare the new snapshot with the one you reviewed: the head SHA and, for uncommitted changes, every file `git ls-files -co --exclude-standard` lists in either. If anything changed, review the new snapshot.

Before you return, even if you stop early, run `uv run --no-project --no-cache scripts/snapshot.py remove <path>` for each snapshot you created in this review. Use only the exact `repo:` paths your `create` calls printed. Never use globs. If cleanup fails, report the path and error.

## Report

Open with one sentence on what the change does, then `Reviewed <target> at <short head SHA>.`

Number the findings, most severe first. For each:

- Tag its priority, `[P0]` for a universal blocker or `[P1]` to `[P3]` from urgent to nice to have, and whether the change introduced it or it was already there.
- Give every line it rests on, including both sides when one place accepts what another rejects. For a PR, link each line: one in the diff to `https://github.com/<owner>/<repo>/pull/<number>/files#diff-<SHA-256 of path>R<line>` (`L<line>` for a removed line), any other to `https://github.com/<owner>/<repo>/blob/<head SHA>/<path>#L<line>`. Otherwise give `path:line`.
- Describe the failure as a concrete scenario in plain words: the input or sequence, then what goes wrong. Then show what the fix looks like.
- Give the command, actual and expected output, or the complete trace. Cite the requirement, prior behavior or documented contract.

Report open questions, verification limits and how many suspicions you dropped and why. Use "Not yet" for a confirmed introduced defect, "Inconclusive" for a concrete unresolved risk with a plausible trigger and significant impact, and "Ship" otherwise. For an inconclusive review, name the missing evidence and the check that would settle it.
