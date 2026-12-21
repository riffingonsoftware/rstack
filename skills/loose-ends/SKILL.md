---
name: loose-ends
description: Check whether everything in the current thread is done.
disable-model-invocation: true
---

Reread the whole thread. Check each request, promise and deferral against current worktree, unpushed commits, PRs, CI, background tasks and agents or threads you started. Open or watched PRs, running work, anything you couldn't check and waits nobody else tracks are loose ends. If this first check is clear, say so in one line and, in T3 Code, settle this thread with `t3_thread_organize` as the last tool call. Otherwise number open items with reasons and never settle, even if you close them all. Finish independent work, then present one decision at a time with context and recommendation until each item is done or decided.
