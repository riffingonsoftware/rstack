---
name: create-verification-skill
description: Create a project-local `verify-<app>` skill and feature map that drive a real app and prove user-facing behavior. Use when asked to create a verification skill for a repo.
---

1. Inspect code, scripts and docs. Identify the primary and other user interfaces, launch command, ports, environment, seed, auth, controls, observable proof and whether runs can coexist. Ask only for missing facts. Fix or report broken setup first. Mark temporary substitutes for missing assets and remove them in cleanup.
2. Use existing harnesses first, otherwise browser or CDP, isolated PTY or tmux, or HTTP as appropriate. Under the repo's local skills root (default `.agents/skills/`) write `verify-<app>/SKILL.md` with matching YAML name and description naming app, interface and trigger. Claude Code only loads project skills from `.claude/skills/`, so if the root is elsewhere commit a relative symlink there to the skill folder. Supply real commands and stable handles throughout:
   - Launch from empty isolated data with migrations, seed, usable readiness and teardown. Separate ports and data or refuse concurrent drives. Build short-lived CLIs and TUIs once and drive each in its own PTY or tmux session.
   - Doctor with one read-only check of process, build or commit, owned port and valid auth or data source.
   - Drive by accessible name, role, data attribute, route or CLI flag. Avoid CSS, coordinates and tab order.
   - Evidence at named paths. Capture user actions and results, including side effects and what dry runs actually skip. No internal setters or test endpoints. Mock only external systems at production boundaries.
   - Cleanup of owned PIDs only, never by name. Remove scratch instances and state. Preserve proof.
   - Helpers with exact invocations. Make every script executable.
3. Put baseline prerequisites, driving, proof and skip rules and a complete index in `features/README.md` inside the skill. Start with 3 to 5 primary features, one file each. Give a user summary paragraph then four H2s in order: `Sub-features`, `How to get to it (user POV)`, `Driving it with <harness>`, `Gotchas`. Use actual entry points, prerequisites, literal commands and observable outcomes. Fail missing seed prerequisites and document them in Gotchas. Never weaken the journey.
4. Run Launch, Doctor, one mapped drive, Evidence and Cleanup. Clean failed attempts too. Fix and repeat until proof survives cleanup. List any setup the stand-in supplied that the target lacks. Then have a fresh agent repeat the run using only the skill. Fix anything it had to guess and repeat until it guesses nothing. Point to `maintain-verification-skill`.
