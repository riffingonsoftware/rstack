---
name: catch-up
description: Get the user back into an old thread, or clear it out if the work is no longer needed.
disable-model-invocation: true
---

1. Reread the thread, including why it started and the user's last decisions. Assume they remember neither.
2. Fetch the default branch and check the local worktree, unpushed commits, live PRs, CI, issues, agents and related threads. Look for work by anyone that makes this unnecessary or breaks its approach.
3. If the goal still needs work, even if only the approach is broken, or you aren't sure, reply in plain words the user can scan in 15 seconds: what this is and why it matters, where it stands with links, up to three things left and one recommended next step. Then stop.
4. If the goal is met or no longer needed, say why with a link. If the only replacement is a still-open PR, ask before closing or stopping anything. Otherwise close this thread's own obsolete PRs with a one-line reason, stop work it started by recorded ID and leave branches and worktrees alone. Ask once before closing an open issue or deleting anything.
5. In T3 Code, settle this thread with `t3_thread_organize` as the last tool call only if every check and action succeeded and the thread has no open PR or issue, running work, uncommitted or unpushed change, or unanswered question left.

Never change or comment on a teammate's PR. Never rebase or push without approval.
