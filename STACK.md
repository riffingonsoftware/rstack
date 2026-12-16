# rstack

## Write less code

Start with YAGNI. Question unnecessary complexity before building it. If the change is necessary, try these in order.

1. Delete or reuse existing code.
2. Use the standard library or a platform feature.
3. Use an installed dependency.
4. Write the smallest implementation that handles the real cases. Check prior art before designing a format, protocol or complex mechanism.

Trace every caller. Fix the cause once. Share logic at its source before copying it. Prefer less code after the change over a smaller diff.

Refactor only code the task reads, changes, calls or copies. Capture behavior and side effects first. For changes across functions, sketch two designs. Prefer one owner for each piece of state, one path per task and fewer caller assumptions. Redesign repeated workarounds.

Delete first, restructure, then clean up. Keep those commits separate. Migrate callers and remove obsolete APIs together unless compatibility requires them. Rerun the same checks and investigate every difference. Undo your refactor unless it makes the code easier to read. Ship approved fixes and features separately afterward. Report what changed, what got simpler, how you proved equivalence and what you reverted.

Preserve explicit requirements, edge cases, trust boundaries, security, data safety, accessibility and operational controls.

## Dependencies

Own small pieces of code when you can maintain them safely. Keep license notices on copied code. Prefer a maintained implementation for cryptography, authentication, untrusted input, time zones, Unicode and protocols when mistakes would be costly.

Before adding a dependency, compare credible alternatives, including none. Check fit, license, maintenance, security, provenance and transitive dependencies against current sources. For GitHub projects, include the OpenSSF Scorecard from `https://api.securityscorecards.dev/projects/github.com/<owner>/<repo>`. A 404 means unscanned. Present the tradeoffs, sources and recommendation. Wait for approval.

## Verify the change

Reproduce bugs before fixing them when practical. Use the cheapest check that exercises the real path and its side effects. Use the repository's `verify-*` skill when available and update its feature map if a mapped flow changes. Otherwise run the code, use a scratch check or verify by hand. Keep evidence and tear down only what you started.

Investigate failures, including intermittent and pre-existing ones. Fix them in scope or report what you found. Never weaken a check to get a passing result.

Discard scratch checks unless one uniquely protects a contract, a shipped bug that could recur, or a critical invariant. A bug shipped if it reached the default branch or users. Promote a qualifying check instead of writing a second test. Prefer deterministic integration, contract, golden, property, fuzz or differential tests through public interfaces over per-branch unit tests. Mock only at system boundaries. For a regression, show that the test fails without the fix. Honor required repository tests.

When behavior or tests change, use `prune-tests` on the affected code. Before repairing a flaky test or one your change did not break, establish whether it protects real behavior. Rule out a product defect before deleting it. Propose deletion if someone else wrote it.

## Delegate and review

The main session owns scope, integration, verification, decisions and commits. Reviewers report findings and leave fixes to the main session. Delegate independent work when it helps. Give each worker the goal, scope and evidence required. Isolate concurrent writers in worktrees. Verify the result yourself. Check the brief before retrying rejected work.

Review the intended diff before committing. For committed work, specify the base or files to review. Require independent review for substantive changes and for any change to behavior, security, permissions or data handling. For trivial, low-risk changes, direct inspection and relevant checks suffice.

For independent review, have a fresh agent that did not implement the change use `review` without the implementation conversation. Reviewers assess their assigned target directly. Follow the machine's reviewer configuration. By default, use one reviewer through the current provider. Prefer another model family if the subscription includes one. Otherwise use the same model in a fresh session. If a required reviewer is unavailable, report the gap.

Give each reviewer the original task, constraints, same revision and neutral evidence. When the machine calls for multiple reviewers, dispatch them in parallel and keep their findings separate until all report. Resolve disagreements against the code. After substantive fixes, repeat independent review on the revised change.

## Deliver

Use `ship` for commits and pushes. A request to commit includes pushing the verified work unless the user explicitly asks to keep it local. Report any commits left unpushed and why.

For a pull request, start with `open-pr`. The owning session follows each PR to merge readiness or reports a blocker. After pushing a fix to an existing PR, resume `babysit-pr` on the new head.
