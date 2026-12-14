# rstack

My engineering defaults and skills for coding agents.

Load [STACK.md](STACK.md) with your global instructions and install the [skills](skills/) together. The skills call each other. Keep personal permissions, model choices and repository conventions in your own configuration.

A commit includes a push unless you ask to keep it local. Use `ship` for work without a pull request. For a pull request, `open-pr` calls `ship` and the owning session follows the PR to merge readiness. Merging requires permission.

## Layout

- `skills/` contains the workflow instructions.
- `skills/.devin-plugin/plugin.json` lets Devin install `skills/` as a plugin without the repo's maintenance instructions. Load `STACK.md` separately.

## Tool requirements

- Gemini CLI should be configured to load `AGENTS.md` as a project context file.
- The official Gemini CLI `context.fileName` setting accepts a string or an array. To prefer `AGENTS.md` while retaining existing `GEMINI.md` support, use:

```json
{
  "context": {
    "fileName": ["AGENTS.md", "GEMINI.md"]
  }
}
```

- Skills that ship scripts, such as `agent-retro`, run them with [uv](https://docs.astral.sh/uv/), which downloads Python if none is installed.

## Credits

Nine skills are adapted from MIT-licensed upstreams. Each keeps the upstream copyright and permission notice in its own `LICENSE` file, so the notice travels with the skill.

- `agent-retro` is inspired by and includes portions of Matt Pocock's [`retro` skill](https://github.com/mattpocock/skills/tree/49dd158d1076134a641b33efb035946536778336/skills/engineering/retro), © 2026 Matt Pocock.
- `create-verification-skill` is adapted from pstack's [`create-verification-skill` skill](https://github.com/cursor/plugins/tree/c49b37a2c0e7bede60a71ad7322e3f12c337a3da/pstack/skills/create-verification-skill), © 2026 Lauren Tan.
- `deslop` comes from the [`deslop` skill](https://github.com/cursor/plugins/tree/99559f2f52047978602ef365589275831e76af07/cursor-team-kit/skills/deslop) in Cursor's cursor-team-kit, © 2026 Cursor.
- `maintain-verification-skill` is adapted from pstack's [`maintain-verification-skill` skill](https://github.com/cursor/plugins/tree/6714489fa233263f00e419f6cfc4759b07c81056/pstack/skills/maintain-verification-skill), © 2026 Lauren Tan.
- `no-comments` comes from pstack's [`no-comments` skill](https://github.com/cursor/plugins/tree/99559f2f52047978602ef365589275831e76af07/pstack/skills/no-comments) and [Comment Sicko agent](https://github.com/cursor/plugins/blob/99559f2f52047978602ef365589275831e76af07/pstack/agents/comment-sicko.md), © 2026 Lauren Tan.
- `open-pr` is inspired by and includes portions of pstack's [opening-a-pr playbook](https://github.com/cursor/plugins/blob/99559f2f52047978602ef365589275831e76af07/pstack/skills/poteto-mode/playbooks/opening-a-pr.md), © 2026 Lauren Tan.
- `review` is inspired by OpenAI's [Codex review rubric](https://github.com/openai/codex/blob/922510f4d7570b42838e015787ed53abfa8761a1/codex-rs/prompts/templates/review/rubric.md) and [adversarial-review prompt](https://github.com/openai/codex-plugin-cc/blob/db52e28f4d9ded852ab3942cea316258ae4ef346/plugins/codex/prompts/adversarial-review.md), and includes portions of pstack's [`interrogate` skill](https://github.com/cursor/plugins/tree/6ea74587e384e1a8035c09ae33a46fe3f881eb9b/pstack/skills/interrogate), © 2026 Lauren Tan.
- `unslop` comes from pstack's [`unslop` skill](https://github.com/cursor/plugins/tree/aaeb0ea3a0584995aa8f55ce44c6c5259414b896/pstack/skills/unslop), © 2026 Lauren Tan.
- `write-for-agents` is inspired by and includes portions of Matt Pocock's [`writing-for-agents` skill](https://github.com/mattpocock/skills/tree/49dd158d1076134a641b33efb035946536778336/skills/productivity/writing-for-agents), © 2026 Matt Pocock.
