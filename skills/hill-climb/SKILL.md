---
name: hill-climb
description: Hill climb work toward a goal, one kept or reverted change per round, until a scorer says the goal is met.
---

1. Create temporary evidence storage with round directories and log.md. Record target score or reference to match or beat, decisive scoring command, fixed captures and inputs, and user fallback if any. Use judges only when commands cannot decide. Record categories and references. Capture and score baseline as kept round 0.
2. Each round make one change with highest expected gain per effort from ranked gaps. Recapture all evidence from that version. Score against last kept. Keep and commit only if the command improves with no other output worse, or every judge prefers it with no category worse. Otherwise revert. Log round, change, decision and verdicts or score.
3. Use user-designated judges or one subagent on the strongest available model. For other providers in T3 use delegate_task. Start each fresh with current, last kept and reference evidence and necessary context including intentional choices and placeholders. For images provide crop and diff tools such as `uv run --with pillow`. Withhold your opinion and target score.
4. Ask which is better, scores from 1 to 10 per category for both versions and each reference, and remaining gaps ranked by expected gain. Judges decide taste. Never stop or ask over taste. Require every judge to score every category at target or at least as high as each reference. With one judge require a second fresh confirmation on the same evidence.
5. Stop immediately on success. Otherwise stop at deadline or when two consecutive verdicts rank the same top gap and only the user can unblock it. On that block start named fallback work. Report goal status, best kept commit, log table, gaps and decisions to revisit.
