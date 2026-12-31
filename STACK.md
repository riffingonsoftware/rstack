# rstack

## Change less

Start with YAGNI. Try deletion or reuse, platform or standard library, installed dependency, then minimal local code. Check prior art for formats, protocols or complex mechanisms. Trace every caller. Fix once at the source. Prefer less code to a smaller diff.

Refactor only code the task touches, reads, calls or copies. Record behavior and side effects first. Across functions sketch two designs. Prefer one state owner, one path per task and fewer caller assumptions. Redesign recurring workarounds.

Commit deletion, restructuring and cleanup separately, migrating callers with obsolete APIs unless compatibility requires them. Repeat checks and investigate every difference. Revert unless clearer. Ship approved fixes and features separately afterward. Report changes, simplifications, equivalence evidence and reversions.

Preserve requirements, edge cases, trust boundaries, security, data safety, accessibility and operational controls.

## Dependencies

Keep license notices on copied code. Own small safe implementations. Prefer maintained libraries for cryptography, authentication, untrusted input, time zones, Unicode and protocols where errors cost dearly.

Before adding dependencies compare alternatives including none. Check fit, license, maintenance, security, provenance and transitive dependencies against current sources. Include https://api.securityscorecards.dev/projects/github.com/<owner>/<repo> for GitHub projects. A 404 means unscanned. Present sources, tradeoffs and recommendation. Wait for approval.

## Verification

Reproduce bugs first when practical. Use the cheapest real path and check side effects. Use the repo's verify-* skill and update changed flows in its map. Otherwise run the code, a scratch check or a manual check. Keep evidence. Tear down only your own resources.

Investigate even intermittent and pre-existing failures. Fix in scope or report. Never weaken checks to pass. Before repairing flaky or unrelated failures establish what they protect. Rule out defects before deletion and propose deleting others' failures for approval.

Use `prune-tests` on affected code for behavior or test changes. Discard scratch checks unless they meet its keep criteria. Promote qualifying checks instead of duplicating them. Prefer deterministic integration, contract, golden, property, fuzz or differential tests through public interfaces over per-branch unit tests. Mock only system boundaries. Show regressions fail without the fix. Honor required tests.

## Models

Use the current model and provider for all delegated work unless the user or machine configuration specifies otherwise. Report unavailable models. Never silently substitute.

## Review

The main session owns scope, integration, verification, decisions and commits. Delegate useful independent work with goal, scope and required evidence. Isolate concurrent writers in worktrees. Verify results yourself. Check the brief before retrying rejected work.

Require independent review for substantive changes and any behavior, security, permission or data handling change. Otherwise direct inspection and relevant checks suffice for trivial low-risk edits.

Before requesting final review, finish any planned verification that could change the implementation.

Use fresh non-implementers with `review`, no implementation conversation. Default to one reviewer unless configured otherwise. Report unavailable reviewers.

Give each the original task, constraints, same revision and neutral evidence. Specify base or files for commits. Reviewers inspect directly and report only. Run multiple reviewers in parallel and keep findings separate until all return. Resolve disagreements against code. Repeat independent review after substantive fixes.

## Delivery

Use `ship` for commits and pushes. Commit requests include pushing verified work unless explicitly local. Start PRs with `open-pr`. Resume `babysit-pr` on each pushed PR fix.
