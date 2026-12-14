# rstack

Keep shared engineering rules in `STACK.md` and procedures in `skills/*/SKILL.md`. Leave provider settings, machine paths and employer instructions in the host configuration.

## Git workflow

- Work directly on `trunk`; commit and push early and often, one coherent change per commit.

## Rules

- Keep skills short and imperative. Apply `write-for-agents` whenever you edit a skill,
  `AGENTS.md`, or `CLAUDE.md`.
- When adding, renaming, or removing a skill, update `skills/.devin-plugin/plugin.json`.
- Preserve attribution for forked skills (see README).
- No build or tests. Skill scripts use only the standard library, run on Python 3.9 or later (uv may pick macOS's
  system Python), and run with `uv run --no-project --no-cache`. Ask before adding any other dependency or tooling.
