---
name: prune-tests
description: Delete tests that do not uniquely protect a contract, shipped bug, or critical invariant. Use when behavior or tests change or the user requests a test audit.
---

For changes inspect only added or edited tests and those covering changed or removed code. Expand to all tests only for a suite audit.

1. Run scoped tests and investigate failures. Never weaken checks for a pass.
2. Group by unique protection: API, CLI, protocol, workflow or artifact contracts others rely on, bugs shipped to users or the default branch that could recur, and critical security, permission, compatibility, concurrency, migration, protocol or data-loss invariants. Always keep required tests.
3. Group the rest together. Private mechanics, duplicates, equivalent branches, dead behavior, framework or type guarantees, implementation assertions and coverage targets alone do not qualify.
4. Name a realistic break and harmless refactor per group. Check history for unclear intent. If unsure of uniqueness reproduce the break in isolation or use an installed mutation tester. Check which other tests catch it.
5. Mark each group keep, consolidate or delete. Use the fewest tests preserving protection. Prefer integration, contract, golden, property, fuzz or differential checks. Rule out defects before removing failures. Propose removing another author's failing test and wait for approval.
6. Apply one group at a time without production changes. Rerun scoped tests and users of removed fixtures until passing. Report deletions and consolidations with reasons.
