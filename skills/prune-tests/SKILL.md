---
name: prune-tests
description: Delete tests that do not uniquely protect a contract, shipped bug, or critical invariant. Use when behavior or tests change or the user requests a test audit.
---

# Prune tests

Reduce test-suite cost without weakening meaningful protection.

## Keep

Keep a test only when it uniquely protects:

- A contract another repo, service, or user relies on.
- A shipped bug that could recur.
- A critical security, permissions, compatibility, concurrency, migration, protocol, or data-loss invariant, with the fewest tests needed to enforce it, not one per branch.

For qualifying behavior, prefer integration, contract, golden, property, fuzz, or differential tests over per-branch unit tests.

Also keep every test the repository's instructions require.

A contract sits at an API, CLI, protocol, workflow, or artifact boundary. A bug shipped if it reached the default branch or users. Tests that cover private mechanics, duplicate stronger coverage, enumerate equivalent cases, preserve dead behavior, test framework or type guarantees, restate the code as assertions, or depend on structure rather than behavior do not qualify. Coverage percentage is not a reason to keep a test.

## Scope

For a change, consider only tests the diff adds or changes and tests that cover code it changes or removes. Check the whole suite only for a suite-wide audit.

## Workflow

1. Run the in-scope tests. Investigate failures before pruning. Never delete or weaken a test to get a passing result.
2. Group every in-scope test by what it protects under Keep. Put tests that protect nothing in one group.
3. For each group, name a realistic behavior change that should fail it and an implementation change that should leave it passing. Check history when intent is unclear. If uniqueness is doubtful, reproduce the break in isolation, or run the repository's mutation tester when installed, and check which other tests catch it.
4. Classify each group as `keep`, `consolidate` (merge into fewer tests with the same protection), or `delete`. Preserve repository requirements. Before deleting a failing test, rule out a product bug. For a failing test someone else wrote, propose deletion and wait for approval. Finish when every group has a class.
5. Apply the changes one group at a time; do not alter production behavior.
6. Rerun the in-scope tests and every test that used a fixture you removed. Finish when they pass.

Report what you deleted or consolidated and why.
