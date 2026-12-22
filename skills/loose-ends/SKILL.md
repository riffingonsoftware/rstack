---
name: loose-ends
description: Check whether everything in the current thread is done.
disable-model-invocation: true
---

Reread the whole thread. Check each request, promise and deferral made here, including work by subagents and delegates you started, against current worktree, unpushed commits, PRs, CI and background tasks.

Don't check or mention work another top-level thread owns, even one you launched or handed work to, or checkout changes and commits this thread neither made nor was asked to handle, even as done, waiting or context. If an item here is blocked by either, list only that item and what blocks it.

For this thread's work, open or watched PRs, running work, anything you couldn't check and waits nobody else tracks are loose ends. If this first check is clear, say so in one line and, in T3 Code, settle this thread with `t3_thread_organize` as the last tool call. Otherwise number open items with reasons and never settle, even if you close them all. Finish independent work, then present one decision at a time with context and recommendation until each item is done or decided.
