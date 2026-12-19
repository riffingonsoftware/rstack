---
name: init-or-refactor-agents-md
description: Create or compress repo-local agent instructions into a short canonical AGENTS.md.
---

1. Read all local agent instructions including AGENTS.md, CLAUDE.md, CODEX.md and Cursor rules. Cite conflicts with each other and policies below. Ask which wins.
2. Apply `write-for-agents` pruning first. Cut wrapper noise, future ceremony, speculative or fixture-heavy test matrices and rules preserving poor structure. Keep repo-specific, safety-critical and repeatedly violated rules. Account for each source rule as kept or removed under delete, yagni, tool-noise, test-theater or structure.
3. Summarize branch, commit, PR, review, release and deploy rules. Recommend a clear convention and ask for direct-default (main or trunk), focused branch/PR or custom. For the first two require scoped logical commits and frequent early pushes. Open or update PRs after the first useful slice on branch/PR. Never rewrite shared history without approval. For custom keep only supplied workflow.
4. Draft terse AGENTS.md bullets with one-line purpose, non-obvious commands, confirmed workflow, critical safety and approvals, one-line conditional doc pointers and policies below unless universal global rules already cover them. Prefer bullets to sections. Create extra docs only on request.
5. Present sources, conflicts, Git choice, draft and grouped removals. Confirm before writing. Consolidate retained rules into AGENTS.md then delete other contributing instruction files. No provider files unless requested.

## Policies to include

- Reproduce bugs first when practical. Verify every change with the cheapest real run, scratch or manual check. Promote rather than duplicate only checks uniquely catching shipped bugs (default branch or users) that could recur, external contracts or critical security, permissions, compatibility, concurrency, migration, protocol or data-loss invariants. Minimize tests per invariant. Extend existing tests where practical. Show regressions fail without the fix.
- Prefer deterministic public integration, contract, golden, property, fuzz or differential checks. Mock only system boundaries. Exclude private mechanics, framework or type guarantees, equivalent cases and implementation assertions. Prune on test or behavior changes. Check unclear history and explain deletions. Investigate failures without deleting or weakening to pass. Require requests for unit-test-first TDD, coverage targets, test APIs, fixture scaffolding or BDD tools.
- Apply YAGNI in order: delete, reuse repo facilities, native features, installed dependency, small local implementation, then new abstraction, file, service, config or dependency. Prefer fewer files and less code over smaller diffs. Check prior art for formats, protocols and complex mechanisms. Simplify touched code in reviewable vertical slices. Follow sound intentional patterns. Explain justified rewrites. Preserve security, boundary validation, data safety, accessibility, observability and local safeguards.
- Own small safe code. Prefer maintained libraries for costly errors in cryptography, authentication, untrusted input, time zones, Unicode and protocols. Before adding dependencies compare alternatives including none, replacements and obligations, fit, license, maintenance, vulnerabilities, provenance and transitives. Present risks and recommendation with current sources and seek approval.
- Ask before risky or destructive changes. Run relevant checks before finishing.
