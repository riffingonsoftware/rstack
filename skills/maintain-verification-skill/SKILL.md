---
name: maintain-verification-skill
description: Audit a project's `verify-*` skill and feature map against current source and live runs, shipping proven doc or harness fixes. Use when asked to audit or maintain a verification skill.
---

1. Find verify-* in the project's .agents, .claude or .cursor skills. Ask which if ambiguous. If absent stop and point to `create-verification-skill`. Edit only this skill, its map and helpers. Keep notes in scratch.
2. Reconcile features/README.md with every feature file exactly once. Dispatch one parallel read-only agent per file to inspect source, summarize behavior, cite drift and give one live recipe without driving or editing. Collect all results. Combine overlapping states, spot-check citations and cite source for unmapped user flows in recent changes.
3. Drive every mapped feature yourself using the documented launch, even on clean source. Run Doctor on each fresh session before driving and after every failed drive. Reset or relaunch hidden wedged states. Clean every attempt including failures and final re-proof, preserving named evidence and shared instances. Confirm proof survives each cleanup.
4. Fix map drift, including missing prerequisites. Fix harness or Doctor drift and update helper invocations. Retry live once before declaring a block. Report product regressions without changing product or disguising them in docs. For `verified-unreachable` give missing prerequisite and attempted route.
5. Report coverage, drift, unreachable prerequisites, regressions and one outcome. For `clean` require full source and live coverage and open no branch or PR. For `changed` reread edits and ship proven fixes in one PR or commit directly if required. For `blocked` name the coverage or shipping blocker without claiming success.
