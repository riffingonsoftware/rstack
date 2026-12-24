import argparse
import ast
import importlib.util
import json
import re
import sys
from pathlib import Path

root = Path(__file__).resolve().parent
skills = root / "skills"


def require(condition, message):
    if not condition:
        sys.exit(message)


require(sys.flags.isolated and sys.flags.no_site and sys.version_info[:2] == (3, 9),
        "Run uv run --no-project --no-cache --python 3.9 python -I -S check.py")
parser = argparse.ArgumentParser(description="Lint rstack and optional recipient artifacts")
parser.add_argument("--features", type=Path, help="new verification skill's features directory")
parser.add_argument("--pr", type=Path, help="PR draft in open-pr's own format, not a repo template, with title on the first line")
parser.add_argument("--proof", type=Path, help="check an evidence directory before a drive")
args = parser.parse_args()
if args.proof:
    require(not args.proof.is_symlink() and (not args.proof.exists() or args.proof.is_dir()),
            f"{args.proof}: choose a directory that isn't a symlink")
if args.features:
    pages = sorted(p for p in args.features.glob("*.md") if p.name != "README.md")
    require(3 <= len(pages) <= 5, f"{args.features}: seed 3 to 5 features")
    index = (args.features / "README.md").read_text(encoding="utf-8")
    for page in pages:
        require(re.search(rf"(?<![\w.-]){re.escape(page.name)}(?![\w.-])", index),
                f"Index {page.name} in features/README.md")
        headings = re.findall(r"^## (.+)$", page.read_text(encoding="utf-8"), re.M)
        require(len(headings) == 4 and headings[:2] == ["Sub-features", "How to get to it (user POV)"]
                and re.fullmatch(r"Driving it with [^<>]+", headings[2]) and headings[3] == "Gotchas",
                f"{page}: use the four create-verification-skill headings in order")
if args.pr:
    draft = args.pr.read_text(encoding="utf-8")
    require(re.match(r"\w+\([^)\n]+\): \S", draft), f"{args.pr}: use type(scope): subject")
    body = draft.partition("\n")[2]
    require(len(body.split()) <= 150, f"{args.pr}: keep the body within 150 words")
    prose = re.sub(r"^ {0,3}(`{3,}|~{3,})[^`\n]*\n.*?(?:^ {0,3}\1[ \t]*$|\Z)", "code", body, flags=re.M | re.S)
    parts = [part.strip() for part in re.split(r"^( {0,3}#{1,6}[ \t].*)$", prose, flags=re.M)]
    require(len(parts) == 3 and all(parts) and parts[1] == "## Verification",
            f"{args.pr}: open without a heading and end with a filled-in Verification as the only one")

stack = root / "STACK.md"
require(stack.is_file() and stack.read_text(encoding="utf-8").strip(), "Restore STACK.md for host installers")
manifest = skills / ".devin-plugin/plugin.json"
plugin = json.loads(manifest.read_text(encoding="utf-8"))
entries = {p.parent.name: p for p in skills.glob("*/SKILL.md")}
require(plugin["name"] == "rstack" and isinstance(plugin["skills"], list)
        and sorted(plugin["skills"]) == sorted(entries),
        f"Set {manifest} name to rstack and list each skill once: {sorted(entries)}")

explicit = {"catch-up", "loose-ends", "model-refresh", "walk-questions"}
forks = {
    "agent-retro": "Matt Pocock", "write-for-agents": "Matt Pocock", "deslop": "Cursor", "catch-up": "Theo Browne",
    "create-verification-skill": "Lauren Tan", "maintain-verification-skill": "Lauren Tan",
    "no-comments": "Lauren Tan", "open-pr": "Lauren Tan", "review": "Lauren Tan", "unslop": "Lauren Tan",
}
required = explicit | forks.keys() | {"babysit-pr", "hill-climb", "init-or-refactor-agents-md", "prune-tests", "ship"}
require(required <= entries.keys(), f"Missing skills: {required - entries.keys()}")
credits = (root / "README.md").read_text(encoding="utf-8")
terms = (root / "LICENSE").read_text(encoding="utf-8").split("\n\n", 2)[2]
for name, path in entries.items():
    header, separator, body = path.read_text(encoding="utf-8").partition("\n---\n")
    lines = header.splitlines()
    require(separator and body.strip() and lines[:2] == ["---", f"name: {name}"]
            and len(lines) >= 3 and lines[2].startswith("description: ")
            and lines[2][13:].split("#", 1)[0].strip(" \t'\"")
            and lines[3:] == (["disable-model-invocation: true"] if name in explicit else []),
            f"{path}: supply matching name, description and instructions")
    policy = path.parent / "agents/openai.yaml"
    require(policy.exists() == (name in explicit), f"{name}: check Codex invocation policy")
    if name in explicit:
        require(policy.read_text(encoding="utf-8").strip() == "policy:\n  allow_implicit_invocation: false",
                f"{name}: require explicit invocation in both agents")
    if name in forks:
        notice = (path.parent / "LICENSE").read_text(encoding="utf-8")
        author = "2026 " + forks[name]
        require(f"Copyright (c) {author}" in notice.splitlines(), f"{name}: restore copyright holder")
        require(notice.endswith(terms) and any(f"`{name}`" in line and line.endswith(f"© {author}.")
                                              for line in credits.splitlines()),
                f"{name}: restore upstream credit and MIT notice")

for name, filename, actions in (("review", "snapshot.py", ("create", "compare", "remove")),
                                ("agent-retro", "collect.py", ("--since",))):
    path = entries[name]
    command = f"uv run --no-project --no-cache scripts/{filename}"
    require((path.parent / "scripts" / filename).is_file()
            and all(f"{command} {action} " in path.read_text(encoding="utf-8") for action in actions),
            f"{path}: supply the script and invoke it with {command}")

retro = entries["agent-retro"].read_text(encoding="utf-8")
require(re.search(r"^1\. .*scripts/collect\.py --since .*\n2\. .*--context .*--grep", retro, re.M),
        "Keep agent-retro collection in step 1 and log searches in step 2")

for script in skills.rglob("*.py"):
    tree = ast.parse(script.read_bytes(), str(script))
    require(tree.body, f"{script}: empty script")
    compile(tree, str(script), "exec")
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            if isinstance(node, ast.ImportFrom):
                require(not node.level, f"{script}:{node.lineno}: use an absolute standard library import")
            modules = [node.module or ""] if isinstance(node, ast.ImportFrom) else [a.name for a in node.names]
            for module in modules:
                require(importlib.util.find_spec(module.split(".")[0]) is not None,
                        f"{script}:{node.lineno}: use a standard library module instead of {module}")
