---
name: agent-retro
description: Run a retrospective on agent sessions to find improvements to the agent's environment. Takes a timeframe, such as the last 7 days.
---

Change nothing before acceptance.

1. From this skill run `uv run --no-project --no-cache scripts/collect.py --since <date>`. Without timeframe review the current session instead.
2. Skip retro=yes. Search before reading full logs. Look for corrections, interruptions, abandonment, failures, denials, approval or sign-in prompts, avoidable questions, browser use, pasted content, reversions, repeated searches or findings, token or turn outliers, recurring user workflows and repeated commands or scripts. Compare successful skill and scheduled runs for reconstructed steps even when commands differ. Inspect excerpts with --context and search across sessions with --grep. Read every listed PR comment and review.
3. Group by cause. Across multiple sessions require two independent sessions or PRs in any mix. Count children and review threads with their parent. Tag global, repo or tech stack. When evidence suggests the agent copied a wrong pattern or claim from code, comments or docs we maintain in an owned repo, cite the likely source and also propose correcting it.
4. Check each Remove-When: condition and recurrence. Propose removing expired, superseded or misfiring fixes and escalating recurring causes to a higher tier. Audit all routines and, where available, T3 list_scheduled_tasks across projects for needless subhourly runs, long-thread sweeps, missing quiet-on-empty rules, dead, finished or duplicate jobs.
5. Verify every listed memory's file, command, tool and date claims against current files and logs. Assign one outcome: tagged memory cause with deletion proposed after landing, evidence-backed correction of otherwise unrecordable state, deletion proposal for obsolete or covered material, or retention of needed state in a folder later sessions open. Never propose deleting Codex memories. Redact secrets in all excerpts and errors. Claude session counts reflect disk logs, not scratch reuse. Shared autoMemoryDirectory counts all projects there and zero in old folders. Check project overrides before proposing deletion.
6. For each cause choose a category below and propose the earliest viable fix at its tagged scope. Prefer API or type redesign preventing the mistake, config or installed tool, script or lint or compiler deprecation or CI, harness hook, skill, then always-loaded rule. For hooks and later choices name the stronger option rejected. Apply `write-for-agents` to proposed instructions.
   - For new lint or CI migrate existing default-branch callers with an AST codemod to any existing shared helper. Name the past failure and show an error naming the replacement. For broken unchecked rules propose enforcement and moving to checked.
   - Match hooks narrowly, print only on hits and explain other harnesses' gaps. Give missing-capability workarounds a commit trailer `Remove-When:` naming an upstream, tool or model change observable with the fix active. Absence of symptoms proves nothing. For denying hooks instead prefix errors with a fixed tag like [t3-worktree-hook] ending in -hook and require zero tagged denials in 30 days. Check hook counts. For preference or policy omit the trailer and explain why in the commit body.
7. Rank by recurrence and cost. Give category, scope, redacted evidence (dated session or PR with short quote, or memory path) and fix per cause. Mark existing fixes and how to confirm them. Name harnesses read and quote errors. Cover every cause, trailer, routine finding and memory.
8. Subagents and report requests return rankings. Otherwise present evidence and recommendation for one candidate at a time in order. Wait for each decision until all are accepted, rejected or deferred. Implement accepted fixes in owning repos with evidence-citing PRs unless direct commits required.

## Categories

- navigation: point to hidden facts or dependencies where agents looked.
- checks: inspect commands and CI for enforceable mistakes or absent, broken or unwired premerge checks.
- codify: for repeated mechanics propose a repo script or task failing nonzero. For recurring judgment or loops propose a skill or schedule.
- review: automate mechanical misses or repeats. Reserve review rules for judgment.
- instructions: fix wording before placement for ignored, misread, ineffective or mistimed rules and skills.
- memory: share lessons beyond one harness or folder.
- tools: reduce repeated calls, token outliers, noisy or obsolete jobs and costly tooling. Propose dropping failing or sign-in-blocked MCP servers when a CLI works.
- access: replace missing access, browser or paste work with service MCP or an installed working CLI. Name required sign-in.
