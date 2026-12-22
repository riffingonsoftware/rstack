---
name: write-for-agents
description: Write or edit agent instructions, such as skills, AGENTS.md, CLAUDE.md, and docs they point to.
---

Write instructions that make an agent follow the same process on every run.

A document is built from two content types: **steps** (the ordered actions the agent performs) and **reference** (definitions, rules, facts consulted on demand). The two mix freely: all steps (a recipe), all reference (a review's rules), or both.

1. Read the target, its pointers and callers and the files and commands it describes. Check history for observed failures.
2. Start always-loaded pointers with the task word. Keep one trigger per distinct case. Omit target details. If agents skip required material, reword the pointer before inlining.
3. Keep universal steps in the main file. Link conditional material separately. Group each rule, definition and exceptions once. Cut stale, irrelevant, default and single-lookup facts. Keep non-obvious conventions, reasons and pitfalls. Retain fixes for observed failures until a run without them shows the failure gone.
4. Test uncertain sentences with the same substantial applicable task in fresh sessions at least three times each with and without the sentence. Conceal the test and compare actions.
5. Specify every condition and a checkable endpoint per step. Prefer exhaustive criteria. Sharpen rushed steps, then isolate persistent failures in a fresh subagent unaware of later steps.
6. Request desired actions directly. Reserve prohibitions for hard limits. Use one precise established term per concept. Define coined terms. Recheck each sentence, apply `unslop` and verify every caller's steps still work.
