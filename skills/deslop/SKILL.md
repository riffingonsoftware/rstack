---
name: deslop
description: Remove AI-generated code slop from a diff
---

Inspect the caller's diff or all changes against base including staged, unstaged and untracked files. Try deletion first. Remove each introduced instance below unless protected:

- Abnormal defenses on trusted paths, hidden failures, unnecessary catches and fallbacks.
- Type escapes including any, double casts and suppressions.
- Nesting replaceable by early returns.
- One-implementation interfaces, unused options, constant parameters, forwarding wrappers and duplicate names.

Keep edits focused. Preserve behavior except clear bug fixes. Delete guards only for proven redundancy or bugs. Keep trust-boundary validation and data-loss protection. Summarize in one to three sentences.
