#!/usr/bin/env python3
"""Collect agent session signals for the agent-retro skill.

Usage:
  collect.py --since YYYY-MM-DD [--until YYYY-MM-DD] [--repo PATH]...
  collect.py --context SESSION_ID_PREFIX REGEX [--around N]
  collect.py --grep REGEX [--since YYYY-MM-DD] [--until YYYY-MM-DD] [--around N] [--include-retro]

Reads the session logs of each supported harness that exists on this machine
and skips the rest. Prints tab-separated sections: harnesses, sessions,
signals, repeated commands, PR comments, routines, memories, Remove-When trailers, and
denials of the hook tags those trailers name.
PR comments need an authenticated gh and are skipped without one. Subagent sessions are
folded into the session that started them. Linked T3 sessions share an assignment
for recurrence counts but keep their own IDs for --context. Sessions that ran agent-retro, or a skill
named like it (see RETRO_SKILL), are listed but their signals are skipped; one-shot sessions (see one_shot) are dropped. Exits 2 when a log line can't be parsed.

Supported: Claude Code (~/.claude/projects), Codex (~/.codex/sessions), Cursor (~/.cursor/projects).
Repeated-command detection is a heuristic: it groups shell commands by program
and subcommand, and inline scripts by the paths and hosts they touch.
"""
import argparse
import collections
import concurrent.futures
import contextlib
import datetime as dt
import glob
import json
import os
import plistlib
import re
import shlex
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

HOME = os.path.expanduser("~")
CLAUDE = os.path.join(HOME, ".claude", "projects")
CODEX = os.path.join(HOME, ".codex", "sessions")
CODEX_AUTOMATIONS = os.path.join(HOME, ".codex", "automations")
CURSOR = os.path.join(HOME, ".cursor", "projects")
LAUNCH_AGENTS = os.path.join(HOME, "Library", "LaunchAgents")

CORRECTION = re.compile(
    r"^(no\b|nope|wait\b|hmm|stop\b|actually\b|again\b)|\b(didn'?t|don'?t|doesn'?t|wrong|instead|i said|i asked|"
    r"remind me|why did|why are|that'?s not|not what|you forgot|you missed|still)\b",
    re.I,
)
AUTH = re.compile(
    r"\b(401|403|unauthori[sz]ed|not authenticated|authentication required|(sign|log) ?in again|"
    r"(token|session|credentials?) (has |have )?expired|expired (token|session|credentials?)|re-?authenticate)\b",
    re.I,
)
# Failures hidden behind exit 0. Check shell line endings to avoid quoted source examples.
MASKED = re.compile(
    r"(?:\b(?:ba|z)?sh: (?:line \d+: )?[\w./+-]+: command not found|"
    r'exec: "cat": executable file not found in %PATH%|'
    r"\(127, '', '[^'\n]*: command not found'\)|"
    r"""(?:zsh|\(eval\)):(?:\d+:)? command not found: [^\s"']+)$|"""
    r"aws: \[ERROR\]: An error occurred \(\w+\)|\(HTTP 40[13]\)"
)
DENIED = re.compile(r"doesn'?t want to proceed|rejected by user|permission denied by|denied by (the )?user|blocked by hook|not approved", re.I)
# checkout --, restore and stash also undo the deliberate breaks of a fail-without-the-fix check.
REVERT = re.compile(r"\bgit (revert\b|reset --hard)")
# agent-retro, or a wrapper skill that runs it, such as team-retro.
RETRO_SKILL = r"[\w:-]+-retro"
RETRO_PROMPT = re.compile(
    rf"(?:<command-name>/|<skill\b[^>]*\bname=[\"']|(?<![\w/.-])[/$]){RETRO_SKILL}(?![\w:-])|"
    rf"\b(?:use|using|run|running)\s+(?:the\s+)?[`\"']?{RETRO_SKILL}(?![\w:-])|"
    rf"\b(?:read\s+and\s+follow|follow\s+the\s+instructions\s+(?:at|in)|use|using|run|running)"
    rf"[\s:`\"']+(?:[\w.~:/\\-]+[/\\])?{RETRO_SKILL}[/\\]SKILL\.md\b",
    re.I,
)
T3_ID = r"[\w:.%~-]+"
T3_HISTORY = re.compile(rf"\[Historical user; user_message; thread=({T3_ID});")
T3_FROM_THREAD = re.compile(
    rf'\[T3 Code: the agent in T3 thread "({T3_ID})"(?: on linked environment "[^"\n]+")?'
    r' sent this message, not the user\.\]'
)
T3_SCHEDULE = re.compile(r'\[T3 Code: scheduled task "[^"\n]+" sent this prompt, not the user typing in this chat\.\]')
T3_TOOLS = "[T3 Code: this message came through T3 Code's tools, not from the user typing in this chat.]"
T3_SELF_TOOLS = ("orchestrator_capabilities", "t3_thread_search")
BROWSER = re.compile(r"preview_|browser|playwright|chrome|puppeteer", re.I)
SKIP_USER = (
    "<task-notification", "Context handoff", "<command-", "<local-command", "Caveat:", "This session is being continued",
    "Delegated task", "<environment_context", "<user_instructions", "# AGENTS.md", "<turn_aborted", "<system-reminder",
    "<artifact-content",
)
# Everyday exploration and shell syntax; repeating these is not a procedure worth a script.
IGNORED_PROGRAMS = {
    "awk", "base64", "basename", "break", "case", "continue", "cat", "cd", "chmod", "command", "cp", "cut", "date", "diff", "dirname", "do",
    "done", "du", "echo", "elif", "else", "env", "esac", "exit", "export", "false", "fi", "file", "find", "for", "grep",
    "head", "if", "jq", "ln", "local", "ls", "mkdir", "mv", "nl", "printf", "pwd", "readlink", "realpath", "return",
    "rg", "rm", "sed", "set", "shasum", "sleep", "sort", "source", "stat", "tail", "tee", "test", "then", "timeout",
    "touch", "tr", "true", "uniq", "until", "wc", "which", "while", "xargs",
}
IGNORED_GIT = {
    "add", "branch", "checkout", "clone", "commit", "diff", "fetch", "grep", "log", "ls-files", "merge-base", "pull",
    "push", "remote", "rev-list", "rev-parse", "show", "stash", "status", "switch", "worktree",
}
SUBCOMMAND_PROGRAMS = {"aws", "brew", "cargo", "chezmoi", "docker", "gh", "git", "go", "kubectl", "make", "mise", "npm", "pnpm", "xcrun"}
INTERPRETERS = {"bash", "node", "perl", "python", "python3", "ruby", "sh", "zsh"}
TARGET = re.compile(r"(?:https?://([\w.-]+))|((?:~|/Users/[^/\s'\"]+|/home/[^/\s'\"]+)(?:/[\w.-]+){1,2})|([\w.-]+\.sqlite3?)")

errors = []
gh_gaps = []  # failed GitHub reads; they leave the PR comments section incomplete without failing the run
gh_resume = []  # when the run's one rate-limit wait ends


def parse_ts(value):
    if isinstance(value, (int, float)):
        return dt.datetime.fromtimestamp(value, dt.timezone.utc)
    if not value:
        return None
    value = value.replace("Z", "+00:00")
    # Python 3.9's fromisoformat accepts only 3 or 6 fractional digits.
    value = re.sub(r"\.(\d{1,6})\d*(?=[+-])", lambda m: "." + m.group(1).ljust(6, "0"), value)
    return dt.datetime.fromisoformat(value)


SECRET_NAME = r"""[\w-]*(?:token|password|passwd|pwd(?=["':=])|secret|api[-_]?key|access[-_]?key|private[-_]?key|authorization|cookie|credentials?)\b"""
SECRET_VALUE = r"""(?:\\".*?(?:\\"|$)|(?:"(?:[^"\\]|\\.)*(?:"|$)|'[^']*(?:'|$)|\\.|[^\s"'\\])+)"""
QUOTED_TAIL = r"""(?:(?![;|&]|[\]},]+["'])""" + SECRET_VALUE + ")?"
CURL_FLAG = r"-(?:[a-zA-Z]*?[ubU]|-(?:user|proxy-user|cookie|oauth2-bearer))"
CURL_CREDENTIAL = re.compile(r"""(?<![\w-])(""" + CURL_FLAG + r"""(?:["']\s*,\s*|[ =]*))""" + SECRET_VALUE)
QUOTED_ASSIGNMENT = re.compile(
    r"""(["'])((?i:""" + SECRET_NAME + r"""=)|""" + CURL_FLAG + r""")(?:\\.|(?!\1)[^\\])+\1""" + QUOTED_TAIL
)

CREDENTIAL = re.compile(
    r"""(?ix)
    (
      (?<![\w-])""" + SECRET_NAME + r"""
      (?:\\?["']?\s*[=:]\s*|\\?["']\s*,\s*|[ ]+(?!(?:counts?|usage|expired|has[ ]expired)(?:\s|$)))
      (?:(?:bearer|basic|token|apikey)[ ]+)?
      | \bbearer[ ]+
      | (?<!\S)(?:-u[ ]*|--user(?:[ ]+|=))
    )
    """ + SECRET_VALUE
)


def redact_string(match):
    try:
        decoded = json.loads(match[0])
    except ValueError:
        return match[0]
    clean = redact_plain(decoded)
    return match[0] if clean == decoded else json.dumps(clean)


def redact(text):
    # Decode quoted arguments even inside a pasted command or tool call.
    text = QUOTED_ASSIGNMENT.sub(r"\1\2[redacted]\1", text)
    if "\\" in text:
        text = re.sub(r'"(?:[^"\\]|\\.)*"', redact_string, text)
    return redact_plain(text)


def redact_plain(text):
    text = re.sub(r"\\\r?\n", "", text).replace("\t", " ")
    text = re.sub(r"(?i)(?<![\w+.-])([a-z][a-z0-9+.-]*://)[^/\s@]+@", r"\1[redacted]@", text)
    text = re.sub(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)",
                  "[redacted]", text, flags=re.S)
    text = re.sub(r"\b(?:gh[pousr]_|github_pat_|sk-)[\w-]{12,}", "[redacted]", text)
    text = re.sub(r"""(?i)(["'])(""" + SECRET_NAME + r"""):(?:\\.|(?!\1)[^\\\n])*\1""" + QUOTED_TAIL,
                  r"\1[\2-redacted]\1", text)
    text = re.sub(r"(?i)\b(cookie|authorization):[^\r\n]*", r"[\1-redacted]", text)
    if re.search(r"\bcurl\b", text):
        text = CURL_CREDENTIAL.sub(r"\1[redacted]", text)
    return CREDENTIAL.sub(r"\1[redacted]", text)


def emit(text, *, file=sys.stdout):
    print("\t".join(redact(field) for field in text.split("\t")), file=file)


def clip(text, n=200):
    text = re.sub(r"[\s\x00-\x1f\x7f]+", " ", redact(text or "")).strip()
    return text if len(text) <= n else text[: n - 1] + "…"


def clip_match(text, pattern, n=600):
    flat = re.sub(r"[\s\x00-\x1f\x7f]+", " ", redact(text or "")).strip()
    if len(flat) <= n:
        return flat
    match = pattern.search(flat)
    if not match or match.end() <= n - 1:
        return flat[: n - 1] + "…"
    start = max(0, match.start() - n // 3)
    end = min(len(flat), start + n - 2)
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(flat) else ""
    return prefix + flat[start:end] + suffix


def read_jsonl(path):
    with open(path, encoding="utf-8", errors="replace") as handle:
        for number, line in enumerate(handle, 1):
            if line.strip():
                yield number, line


def log_timestamp(value):
    ts = parse_ts(value)
    if ts:
        if ts.tzinfo is None:
            raise ValueError("missing time zone")
        ts.astimezone()
    return ts


def decode_record(line):
    record = json.loads(line)
    if re.search(r"\\u[dD][89A-Fa-f]", line):
        json.dumps(record, ensure_ascii=False).encode("utf-8")
    if not isinstance(record, dict):
        raise ValueError("expected an object")
    if not isinstance(record.get("cwd", ""), str):
        raise ValueError("invalid working directory")
    if record.get("type") == "session_meta":
        payload = record.get("payload") or {}
        if not isinstance(payload.get("id"), str) or not isinstance(payload.get("cwd", ""), str):
            raise ValueError("invalid session metadata")
        source = payload.get("source")
        sub = source.get("subagent") if isinstance(source, dict) else None
        spawn = sub.get("thread_spawn", {}) if isinstance(sub, dict) else {}
        parent = payload.get("parent_thread_id") or spawn.get("parent_thread_id")
        if parent is not None and not isinstance(parent, str):
            raise ValueError("invalid parent")
        payload["parent_thread_id"] = parent
    if "timestamp" in record:
        record["timestamp"] = log_timestamp(record["timestamp"])
    return record


@contextlib.contextmanager
def record_errors(path, number, line="\n"):
    try:
        yield
    except json.JSONDecodeError as exc:
        # A live session can end in a half-written, unterminated line.
        if line.endswith("\n"):
            errors.append(f"{path}:{number}: {exc}")
    except (ValueError, TypeError, AttributeError, OverflowError, OSError, RecursionError):
        errors.append(f"{path}:{number}: invalid record or timestamp")


def retro_prompt(text, meta=False):
    text = text.lstrip()
    if meta or text.startswith(SKIP_USER) or T3_HISTORY.match(text):
        command = re.match(r"(?:<command-message>.*?</command-message>\s*)?(<command-name>[^<]+)", text, re.S)
        return command and RETRO_PROMPT.match(command.group(1))
    return RETRO_PROMPT.search(text)


def text_of(content, separator=" "):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return separator.join(text_of(block, separator) if isinstance(block, dict) else str(block) for block in content)
    if isinstance(content, dict):
        return text_of(content.get("text", content.get("content", "")), separator)
    return "" if content is None else str(content)


class Session:
    def __init__(self, harness, sid, path):
        self.harness, self.id, self.path = harness, sid, path
        self.assignment = None
        self.parent = None
        self.cwd = ""
        self.start = None
        self.events = []  # (ts, kind, text)
        self.commands = []  # (ts, shell command)
        self.tokens = []  # (ts, token count)
        self.hooks = []  # (ts, kind, hook, detail); apart from events, since a hook problem isn't session activity
        self.retro_since = None
        self.subagents = 0
        self.is_subagent = False
        self.root_path = None
        self.copied_until = None  # a fork's log starts with its original's records, up to this time

    def add(self, ts, kind, text):
        if not isinstance(text, str):
            raise ValueError("invalid event text")
        text.encode("utf-8")
        if kind == "user":
            stripped = text.lstrip()
            if T3_HISTORY.match(stripped):
                kind = "history"
            elif T3_FROM_THREAD.match(stripped) or T3_SCHEDULE.match(stripped) or stripped.startswith(T3_TOOLS):
                kind = "automation"
        self.events.append((ts, kind, text))
        if ts and (self.start is None or ts < self.start):
            self.start = ts

    def mark_retro(self, ts):
        ts = ts or dt.datetime.min.replace(tzinfo=dt.timezone.utc)
        if not self.retro_since or ts < self.retro_since:
            self.retro_since = ts

    def copied(self, ts):
        return bool(ts and self.copied_until and ts <= self.copied_until)


def load_claude(path):
    parts = path.split(os.sep)
    sid = os.path.basename(path)[:-6]
    session = Session("claude-code", sid, path)
    if "subagents" in parts:
        index = parts.index("subagents")
        session.parent = parts[index - 1]
        session.root_path = os.sep.join(parts[:index]) + ".jsonl"
        session.is_subagent = True
    tool_names = {}
    usage_by_msg = {}
    recognized = 0
    unrecognized_messages = 0
    for index_line, line in read_jsonl(path):
        with record_errors(path, index_line, line):
            record = decode_record(line)
            kind = record.get("type")
            ts = record.get("timestamp")
            if ts and record.get("forkedFrom"):
                session.copied_until = max(ts, session.copied_until or ts)
            attachment = record.get("attachment")
            attached = attachment.get("type") if isinstance(attachment, dict) else None
            if attached == "hook_additional_context":
                # Claude Code replaces oversized hook context with a short preview and a path to the full text.
                for text in attachment.get("content") or []:
                    if text.startswith("<persisted-output>"):
                        session.hooks.append((ts, "truncated-context", str(attachment.get("hookEvent")), text))
            elif attached == "hook_non_blocking_error":
                # The hook crashed and Claude Code carried on without it, so a guard checked nothing.
                output = text_of(attachment.get("stderr")).strip() or text_of(attachment.get("stdout")).strip()
                session.hooks.append((ts, "hook-error", f"{attachment.get('hookEvent')} {attachment.get('command')}",
                                      output or f"exit {attachment.get('exitCode')}"))
            if kind not in ("user", "assistant"):
                unrecognized_messages += "message" in record
                continue
            recognized += 1
            session.cwd = session.cwd or record.get("cwd", "")
            message = record.get("message") or {}
            content = message.get("content")
            blocks = [{"type": "text", "text": content}] if isinstance(content, str) else content or []
            if kind == "user":
                for block in blocks:
                    btype = block.get("type")
                    if record.get("isMeta") and btype != "text":
                        continue
                    if btype == "text":
                        text = block.get("text", "")
                        if not record.get("forkedFrom") and retro_prompt(text, record.get("isMeta")):
                            session.mark_retro(ts)
                        if not record.get("isMeta"):
                            session.add(ts, "user", text)
                    elif btype == "image":
                        session.add(ts, "image", "")
                    elif btype == "tool_result":
                        result = text_of(block.get("content"), "\n")
                        name = tool_names.get(block.get("tool_use_id"), "")
                        session.add(ts, "result-error" if block.get("is_error") else "result", f"{name}: {result}")
            else:
                usage = message.get("usage")
                if isinstance(usage, dict):
                    total = sum(
                        usage.get(k) or 0
                        for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")
                    )
                    mid = message.get("id") or index_line
                    prev_ts, prev_total = usage_by_msg.get(mid, (ts, 0))
                    if total >= prev_total:
                        usage_by_msg[mid] = (ts or prev_ts, total)
                for block in blocks:
                    btype = block.get("type")
                    if btype == "text":
                        session.add(ts, "assistant", block.get("text", ""))
                    elif btype == "tool_use":
                        name, data = block.get("name", ""), block.get("input") or {}
                        tool_names[block.get("id")] = name
                        if not record.get("forkedFrom") and name == "Skill" and re.fullmatch(RETRO_SKILL, str(data.get("skill"))):
                            session.mark_retro(ts)
                        if name == "Bash" and isinstance(data.get("command"), str):
                            session.commands.append((ts, data["command"]))
                        session.add(ts, "call", f"{name} {json.dumps(data, ensure_ascii=False)}")
    session.tokens.extend((u_ts, u_tot) for u_ts, u_tot in usage_by_msg.values() if u_tot)
    # A session closed before any message holds only metadata records. A format change that also
    # renames the `message` field would slip past this check.
    if not recognized and unrecognized_messages and not session.parent:
        errors.append(f"{path}: no user or assistant records; the log format may have changed")
    return session


def exit_code(value):
    code = value.get("exit_code")
    if code is None and isinstance(value.get("metadata"), dict):
        code = value["metadata"].get("exit_code")
    return code


def failures(value):
    if isinstance(value, dict):
        code = exit_code(value)
        if isinstance(code, int) and code != 0:
            yield f"exit {code}", text_of(value.get("output", ""))
        if value.get("isError") is True:
            yield "error", text_of(value.get("content", ""))
        for child in value.values():
            yield from failures(child)
    elif isinstance(value, list):
        for child in value:
            yield from failures(child)


def codex_result(output):
    chunks = [b.get("text", "") for b in output if isinstance(b, dict)] if isinstance(output, list) else [text_of(output)]
    failed = []
    for chunk in chunks:
        for piece in [chunk] + chunk.splitlines():
            piece = piece.strip()
            if not piece.startswith(("{", "[")):
                continue
            try:
                failed.extend(failures(json.loads(piece)))
            except json.JSONDecodeError:
                continue
            if piece == chunk.strip():
                break
    text = "\n".join(chunks)
    if failed:
        return "result-error", " | ".join(f"{label}: {body}" for label, body in failed)
    if re.search(r"Process exited with code [1-9]|^Script failed", text):
        return "result-error", text
    return "result", text


def load_codex(path):
    session = Session("codex", os.path.basename(path)[:-6], path)
    recognized = 0
    prev_tokens = 0
    for index_line, line in read_jsonl(path):
        with record_errors(path, index_line, line):
            record = decode_record(line)
            payload = record.get("payload") or {}
            ts = record.get("timestamp")
            rtype, ptype = record.get("type"), payload.get("type")
            if rtype == "session_meta":
                recognized += 1
                session.id = payload.get("id", session.id)
                session.cwd = payload.get("cwd", "")
                source = payload.get("source")
                session.parent = payload.get("parent_thread_id")
                session.is_subagent = bool(session.parent or (isinstance(source, dict) and source.get("subagent")))
                session.add(ts, "meta", "")
            elif rtype == "response_item" and ptype == "message" and payload.get("role") == "user":
                recognized += 1
                text = text_of(payload.get("content"))
                if retro_prompt(text):
                    session.mark_retro(ts)
                session.add(ts, "user", text)
            elif rtype == "response_item" and ptype == "message" and payload.get("role") == "assistant":
                recognized += 1
                session.add(ts, "assistant", text_of(payload.get("content")))
            elif rtype == "response_item" and ptype in ("function_call", "custom_tool_call"):
                recognized += 1
                raw = payload.get("arguments") if ptype == "function_call" else payload.get("input")
                raw = raw if isinstance(raw, str) else json.dumps(raw)
                session.add(ts, "call", f"{payload.get('name', '')} {raw}")
            elif rtype == "response_item" and ptype in ("function_call_output", "custom_tool_call_output"):
                recognized += 1
                session.add(ts, *codex_result(payload.get("output")))
            elif rtype == "event_msg" and ptype == "item_completed":
                item = payload.get("item") or {}
                if item.get("type") != "CommandExecution" or item.get("status") == "declined":
                    continue
                recognized += 1
                argv = item.get("command")
                if not isinstance(argv, list) or not argv or not all(isinstance(arg, str) for arg in argv):
                    continue
                if len(argv) == 3 and os.path.basename(argv[0]) in ("bash", "sh", "zsh") and argv[1] in ("-lc", "-c"):
                    session.commands.append((ts, argv[2]))
                else:
                    session.commands.append((ts, shlex.join(argv)))
            elif rtype == "event_msg" and ptype == "token_count":
                info = payload.get("info") or {}
                tot = (info.get("total_token_usage") or {}).get("total_tokens")
                last = (info.get("last_token_usage") or {}).get("total_tokens")
                if isinstance(tot, int):
                    if tot > prev_tokens:
                        session.tokens.append((ts, tot - prev_tokens))
                    elif tot < prev_tokens and isinstance(last, int) and last > 0:
                        session.tokens.append((ts, last))
                    prev_tokens = tot
                elif isinstance(last, int) and last > 0:
                    session.tokens.append((ts, last))
            elif rtype == "event_msg" and ptype == "turn_aborted" and payload.get("reason") == "interrupted":
                session.add(ts, "interrupt", "")
    if not recognized and os.path.getsize(path) > 0:
        errors.append(f"{path}: no recognized records; the log format may have changed")
    return session


CURSOR_MONTHS = {
    "Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6,
    "Jul": 7, "Aug": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12,
}
CURSOR_TS = re.compile(
    r"<timestamp>\s*(?:[A-Za-z]+,\s*)?([A-Za-z]{3})\s+(\d{1,2}),\s*(\d{4}),\s*"
    r"(\d{1,2}):(\d{2})\s*([AP]M)\s*\(UTC(?:([+-])(\d{1,2})(?::(\d{2}))?)?\)\s*</timestamp>"
)
CURSOR_WRAPPER_TAGS = re.compile(
    r"<(timestamp|image_files|t3_code_orchestration_instructions|runtime_info|"
    r"pull_request_linking|attached_files|system_reminder)\b[^>]*>.*?</\1>",
    re.S,
)
CURSOR_SKILL_BLOCK = re.compile(
    r"(?:The user invoked these skills\. Follow their instructions:\s*)?<skill\b[^>]*>.*?</skill>",
    re.S,
)
CURSOR_COMPACTION = ("<available_subagent_types", "<dynamic_tool_catalog", "<user_info")


def cursor_id(raw):
    if not isinstance(raw, str) or not raw:
        raise ValueError("invalid agent id")
    return raw[6:] if raw.startswith("agent-") else raw


def parse_cursor_ts(text):
    match = CURSOR_TS.search(text or "")
    if not match:
        return None
    mon, day, year, hour, minute, ampm, sign, oh, om = match.groups()
    month = CURSOR_MONTHS.get(mon)
    if not month:
        return None
    h24 = int(hour) % 12 + (12 if ampm == "PM" else 0)
    if sign:
        delta = dt.timedelta(hours=int(oh), minutes=int(om or 0))
        tz = dt.timezone(-delta if sign == "-" else delta)
    else:
        tz = dt.timezone.utc
    return dt.datetime(int(year), month, int(day), h24, int(minute), tzinfo=tz)


def cursor_user_text(raw):
    has_image = "[Image]" in raw or "<image_files>" in raw
    ts = parse_cursor_ts(raw)
    match = re.search(r"<user_request>\s*(.*?)\s*</user_request>", raw, re.S) or re.search(
        r"<user_query>\s*(.*?)\s*</user_query>", raw, re.S
    )
    body = CURSOR_WRAPPER_TAGS.sub("", match.group(1) if match else raw)
    retro = bool(retro_prompt(body))
    body = CURSOR_SKILL_BLOCK.sub("", body)
    body = re.sub(r"(?:^|\n)\[Image\](?=\n|$)", "", body).strip()
    return ts, body, has_image, retro


def resolve_cursor_slug(slug, cache={}):
    if slug not in cache:
        def walk(cur, rem):
            if not rem:
                return cur
            try:
                entries = sorted(os.listdir(cur), key=len, reverse=True)
            except OSError:
                return None
            for entry in entries:
                norm = re.sub(r"[^A-Za-z0-9]+", "-", entry.lstrip(".")).strip("-")
                if not norm or (rem != norm and not rem.startswith(norm + "-")):
                    continue
                cand = os.path.join(cur, entry)
                if not os.path.isdir(cand):
                    continue
                if rem == norm:
                    return cand
                hit = walk(cand, rem[len(norm) + 1:])
                if hit:
                    return hit
            return None
        cache[slug] = walk("/", slug) or "" if slug else ""
    return cache[slug]


def cursor_tool_result(msg):
    args = msg.get("args") if isinstance(msg.get("args"), dict) else {}
    name = msg.get("name", "")
    if name == "mcp":
        provider, tool = args.get("providerIdentifier", ""), args.get("toolName", "")
        label = f"{provider}:{tool}" if provider and tool else (tool or name)
    else:
        label = name
    res = msg.get("result") if isinstance(msg.get("result"), dict) else {}
    val = res.get("value")
    if name == "shell":
        body = "\n".join(
            x for x in ((val.get("stdout") or "", val.get("stderr") or "") if isinstance(val, dict) else (text_of(val),)) if x
        )
        code = val.get("exitCode") if isinstance(val, dict) else None
        if res.get("status") != "success" or (isinstance(code, int) and code != 0):
            detail = f"exit {code}: {body}" if isinstance(code, int) and code != 0 else (text_of(res.get("error")) or body or str(res.get("status", "")))
            return "result-error", f"{label}: {detail}"
        return "result", f"{label}: {body}"
    if res.get("status") != "success":
        err = res.get("error") or res
        return "result-error", f"{label}: {text_of(err) or json.dumps(err, ensure_ascii=False)}"
    if isinstance(val, dict) and val.get("isError") is True:
        return "result-error", f"{label}: {text_of(val.get('content', val))}"
    return "result", f"{label}: {text_of(val) if val is not None else ''}"


def cursor_index(cache={}):
    # Cursor's JSONL transcripts omit tool results and cwd; sdk-agent-store supplies both for SDK runs.
    if CURSOR in cache:
        return cache[CURSOR]
    data = {}
    for db in glob.glob(os.path.join(CURSOR, "*", "sdk-agent-store", "*", "index.db")):
        conn = None
        try:
            conn = sqlite3.connect(f"file:{urllib.parse.quote(db, safe='/:')}?mode=ro", uri=True, timeout=1.0)
            by_run = {}
            agents = conn.execute("SELECT agent_id, workspace_ref FROM agents")
            for number, (agent_id, workspace_ref) in enumerate(agents, 1):
                with record_errors(db, f"agent {number}"):
                    sid = cursor_id(agent_id)
                    if workspace_ref is not None and not isinstance(workspace_ref, str):
                        raise ValueError("invalid workspace")
                    data[sid] = {"cwd": workspace_ref or "", "start": None, "events": [], "tokens": []}
            for run_id, agent_id, status, error_code, usage_json, started_at, finished_at, cancelled_at in conn.execute(
                "SELECT run_id, agent_id, status, error_code, usage_json, started_at, finished_at, cancelled_at FROM runs ORDER BY turn_number"
            ):
                with record_errors(db, f"run {run_id}"):
                    sid = cursor_id(agent_id)
                    entry = data.setdefault(sid, {"cwd": "", "start": None, "events": [], "tokens": []})
                    by_run[run_id] = entry
                    start = log_timestamp(started_at)
                    end = log_timestamp(finished_at) or start
                    cancelled = log_timestamp(cancelled_at)
                    if entry["start"] is None:
                        entry["start"] = start
                    if usage_json:
                        try:
                            usage = json.loads(usage_json)
                        except json.JSONDecodeError:
                            usage = None
                        if isinstance(usage, dict):
                            total = usage.get("totalTokens") or ((usage.get("inputTokens") or 0) + (usage.get("outputTokens") or 0))
                            if isinstance(total, int) and total:
                                entry["tokens"].append((end, total))
                    if cancelled_at or status in ("CANCELLED", "ABORTED"):
                        entry["events"].append((cancelled or end, "interrupt", f"run {status}"))
                    elif error_code or status == "ERROR":
                        entry["events"].append((end, "result-error", f"run: {error_code or status}"))
            for run_id, seq, created_at, payload_json in conn.execute(
                "SELECT run_id, seq, created_at, payload_json FROM run_events WHERE payload_json IS NOT NULL ORDER BY run_id, seq"
            ):
                entry = by_run.get(run_id)
                if entry is None:
                    continue
                with record_errors(db, f"run {run_id} event {seq}"):
                    record = json.loads(payload_json)
                    msg = record.get("message") or {}
                    if msg.get("type") == "tool_call" and msg.get("status") == "completed":
                        kind, text = cursor_tool_result(msg)
                        text.encode("utf-8")
                        entry["events"].append((log_timestamp(created_at), kind, text))
        except sqlite3.Error as exc:
            errors.append(f"{db}: {exc}")
        finally:
            if conn is not None:
                conn.close()
    cache[CURSOR] = data
    return data


def load_cursor(path):
    parts = path.split(os.sep)
    sid = cursor_id(os.path.basename(path)[:-6])
    session = Session("cursor", sid, path)
    if "subagents" in parts:
        index = parts.index("subagents")
        parent_dir = parts[index - 1]
        session.parent = cursor_id(parent_dir)
        session.root_path = os.path.join(os.sep.join(parts[:index]), parent_dir + ".jsonl")
        session.is_subagent = True
    slug = parts[parts.index("agent-transcripts") - 1] if "agent-transcripts" in parts else ""
    db = cursor_index()
    cwd_info = db.get(session.parent if session.is_subagent else session.id) or {}
    info = None if session.is_subagent else cwd_info
    session.cwd = cwd_info.get("cwd") or resolve_cursor_slug(slug)
    ts = (info or {}).get("start") or dt.datetime.fromtimestamp(os.path.getmtime(path), dt.timezone.utc)
    recognized = 0
    last_user = None
    replayed = False
    for index_line, line in read_jsonl(path):
        with record_errors(path, index_line, line):
            record = decode_record(line)
            role = record.get("role")
            if role not in ("user", "assistant"):
                if record.get("type") == "turn_ended":
                    recognized += 1
                    status = record.get("status")
                    if status and status != "success":
                        kind = "interrupt" if re.search(r"cancel|abort|interrupt", str(status), re.I) else "result-error"
                        session.add(ts, kind, f"turn_ended: {status}")
                continue
            recognized += 1
            content = (record.get("message") or {}).get("content")
            blocks = [{"type": "text", "text": content}] if isinstance(content, str) else content or []
            if role == "user":
                raw_parts = []
                has_img_block = False
                for block in blocks:
                    if not isinstance(block, dict):
                        continue
                    btype = block.get("type")
                    if btype == "text":
                        raw_parts.append(block.get("text", ""))
                    elif btype == "image":
                        has_img_block = True
                raw = "\n".join(raw_parts)
                msg_ts, body, has_image, retro = cursor_user_text(raw)
                if msg_ts:
                    msg_ts.astimezone()
                    ts = msg_ts
                if retro:
                    session.mark_retro(ts)
                if body.lstrip().startswith(CURSOR_COMPACTION):
                    replayed = True
                    continue
                if replayed and (ts, body) == last_user:
                    replayed = False
                    continue
                replayed = False
                if body:
                    last_user = (ts, body)
                if has_img_block or has_image:
                    session.add(ts, "image", "")
                if body:
                    session.add(ts, "user", body)
            else:
                for block in blocks:
                    if not isinstance(block, dict):
                        continue
                    btype = block.get("type")
                    if btype == "text":
                        session.add(ts, "assistant", block.get("text", ""))
                    elif btype == "tool_use":
                        name, data = block.get("name", ""), block.get("input") or {}
                        if name == "Shell" and isinstance(data.get("command"), str):
                            session.commands.append((ts, data["command"]))
                        if name == "CallDynamicTool":
                            ns, tn = data.get("namespace", ""), data.get("toolName", "")
                            call_name = f"{ns}:{tn}" if ns and tn else (tn or name)
                            call_data = data.get("arguments") if isinstance(data.get("arguments"), dict) else data
                        else:
                            call_name, call_data = name, data
                        session.add(ts, "call", f"{call_name} {json.dumps(call_data, ensure_ascii=False)}")
    if info and info["events"]:
        for ev_ts, kind, text in info["events"]:
            session.add(ev_ts or ts, kind, text)
        session.events.sort(key=lambda e: e[0] or dt.datetime.max.replace(tzinfo=dt.timezone.utc))
    if info and info["tokens"]:
        session.tokens.extend((t_ts or ts, count) for t_ts, count in info["tokens"])
    if not recognized and os.path.getsize(path) > 0 and not session.parent:
        errors.append(f"{path}: no recognized records; the log format may have changed")
    return session


def find_files(root, pattern, since):
    if not os.path.isdir(root):
        return []
    paths = glob.glob(os.path.join(root, pattern), recursive=True)
    if since is None:
        return paths
    cutoff = since.timestamp()
    return [p for p in paths if os.path.getmtime(p) >= cutoff]


LOADERS = {"claude-code": load_claude, "codex": load_codex, "cursor": load_cursor}


def codex_index():
    index = {}
    for path in glob.glob(os.path.join(CODEX, "**", "*.jsonl"), recursive=True):
        for index_line, line in read_jsonl(path):
            with record_errors(path, index_line, line):
                record = decode_record(line)
                if record.get("type") == "session_meta":
                    payload = record.get("payload") or {}
                    index[("codex", payload["id"])] = (payload.get("parent_thread_id"), path)
                    break
    return index


def root_of(session, index):
    root_id, seen = session.parent, set()
    while root_id not in seen and index.get((session.harness, root_id), (None,))[0]:
        seen.add(root_id)
        root_id = index[(session.harness, root_id)][0]
    path = session.root_path or index.get((session.harness, root_id), (None, None))[1]
    return root_id, path


def load_all(since):
    sessions = {}
    found = []
    for harness, root, pattern, loader in (
        ("claude-code", CLAUDE, "**/*.jsonl", load_claude),
        ("codex", CODEX, "**/*.jsonl", load_codex),
        ("cursor", CURSOR, "*/agent-transcripts/**/*.jsonl", load_cursor),
    ):
        if not os.path.isdir(root):
            continue
        found.append(harness)
        for path in find_files(root, pattern, since):
            session = loader(path)
            sessions[(harness, session.id, path)] = session
    return found, list(sessions.values())


def mark_briefs(sessions):
    for s in sessions:
        if s.is_subagent:
            s.events = [(ts, "brief" if kind in ("user", "automation", "history") else kind, text)
                        for ts, kind, text in s.events]


def fold(sessions, index):
    roots = {(s.harness, s.id): s for s in sessions if not s.parent}
    for s in sessions:
        if not s.parent:
            continue
        root_id, path = root_of(s, index)
        root = roots.get((s.harness, root_id))
        if root is None:
            # The root started before the timeframe; load it for its retro mark and folder.
            root = LOADERS[s.harness](path) if path and os.path.exists(path) else Session(s.harness, root_id, None)
            mark_briefs([root])
            root.id, root.parent = root_id, None
            root.cwd = root.cwd or s.cwd
            roots[(s.harness, root_id)] = root
        root.subagents += 1
        root.events.extend(s.events)
        root.commands.extend(s.commands)
        root.tokens.extend(s.tokens)
        root.hooks.extend(s.hooks)
        if s.retro_since:
            root.mark_retro(s.retro_since)
        if s.start and (root.start is None or s.start < root.start):
            root.start = s.start
    return list(roots.values())


def result_lines(text):
    # Redact whole outputs before splitting so multiline credentials stay masked.
    yield from redact(text).splitlines()
    # Only decode complete command results. Source listings and arbitrary JSON can quote errors.
    decoder = json.JSONDecoder()
    line_end = re.compile(r"[ \t]*(?:\r?\n|$)")
    end = 0
    for start in re.finditer(r"^(?:(?:Bash|shell)?: )?[ \t]*(?=[{\[])", text, re.M):
        if start.start() < end:
            continue
        try:
            data, end = decoder.raw_decode(text, start.end())
        except (ValueError, RecursionError):
            continue
        if not line_end.match(text, end):
            continue
        for item in data if isinstance(data, list) else [data]:
            if not isinstance(item, dict) or exit_code(item) != 0:
                continue
            output = item.get("output")
            if isinstance(output, str):
                yield from redact(output.encode("utf-8", "replace").decode()).splitlines()


def signals(session):
    seen_calls = collections.Counter()
    for ts, kind, text in session.events:
        if kind == "user":
            if text.startswith("[Request interrupted"):
                yield ts, "interrupt", text
            elif text.lstrip().startswith(SKIP_USER):
                continue
            elif "<pasted_content" in text or "[Pasted text" in text:
                yield ts, "paste", text
            elif CORRECTION.search(text):
                yield ts, "correction?", text
        elif kind in ("image", "interrupt"):
            yield ts, kind, text
        elif kind == "result-error":
            if DENIED.search(text):
                yield ts, "denied", text
            elif AUTH.search(text[:300]):
                yield ts, "auth", text
            else:
                yield ts, "tool-error", text
        elif kind == "result" and any(tag in text for tag in ("command not found", "%PATH%", "aws: [ERROR]", "(HTTP 40")):
            for line in result_lines(text):
                line = line.strip()
                if not MASKED.search(line):
                    continue
                # Ignore collector output printed by a test or another retro.
                if re.search(r"\b(?:claude-code|codex|cursor)[: ]\S+ \d{4}-\d\d-\d\d \d\d:\d\d [\w?-]+ ", line):
                    continue
                yield ts, "masked-error", clip_match(line, MASKED, 200)
                break
        elif kind == "call":
            name = text.split(" ", 1)[0]
            if BROWSER.search(name):
                yield ts, "browser", text
            if REVERT.search(text):
                yield ts, "revert", text
            seen_calls[text] += 1
            if seen_calls[text] == 3:
                yield ts, "repeated-call", text
    last = None
    for idx, event in enumerate(session.events):
        if event[1] != "meta" and event[0] is not None:
            key = (event[0], idx)
            if last is None or key > last[0]:
                last = (key, event)
    if last is not None:
        ts, kind, text = last[1]
        if kind in ("interrupt", "result-error") or (kind == "user" and text.startswith("[Request interrupted")):
            yield ts, "abandoned", text


def hook_signals(session):
    # A broken hook fails on every call, so report each once with its count.
    groups = {}
    for ts, kind, hook, detail in sorted(session.hooks, key=lambda h: h[0]):
        groups.setdefault((kind, hook), []).append((ts, detail))
    for (kind, hook), found in groups.items():
        yield found[0][0], kind, f"{len(found)}x {hook}: {found[0][1]}"


def split_commands(command):
    parts, current, quote, i = [], [], None, 0
    while i < len(command):
        char = command[i]
        if quote:
            if char == "\\" and quote == '"':
                current.append(command[i : i + 2])
                i += 2
                continue
            if char == quote:
                quote = None
        elif char in "'\"":
            quote = char
        elif char == "#" and (i == 0 or command[i - 1] in " \t\n;|&"):
            while i < len(command) and command[i] != "\n":
                i += 1
            continue
        elif char == "\\":
            current.append(command[i : i + 2])
            i += 2
            continue
        elif char in "\n;|&":
            parts.append("".join(current))
            current = []
            i += 1
            continue
        current.append(char)
        i += 1
    parts.append("".join(current))
    return parts


def command_keys(command):
    stripped = command.strip()
    heredoc = re.search(r"\b(python3?|node|ruby|perl|bash|sh)\b[^\n]*<<\s*-?['\"]?(\w+)", stripped)
    flag = re.search(r"\b(python3?|node)\s+(-I\s+)?-[ce]\b", stripped)
    if heredoc or flag:
        if stripped.count("\n") >= 4 or len(stripped) >= 300:
            targets = set()
            for host, path, db in TARGET.findall(redact(stripped)):
                targets.add(host or db or re.sub(r"^/(Users|home)/[^/]+", "~", path))
            interpreter = (heredoc or flag).group(1).rstrip("3")
            if targets:
                yield f"inline {interpreter} touching " + ", ".join(sorted(targets)[:4])
            return
    if re.search(r"\b(while|until)\b", stripped) and re.search(r"\bsleep\b", stripped):
        programs = sorted({k for k in command_keys(re.sub(r"\b(while|until)\b", ";", stripped)) if not k.startswith("polling")})
        yield "polling loop: " + ", ".join(programs[:3])
        return
    # Drop heredoc bodies; they are data or inline scripts, not commands.
    stripped = re.sub(r"<<-?\s*['\"]?(\w+)['\"]?[^\n]*\n.*?\n\s*\1\b", "", stripped, flags=re.S)
    stripped = re.sub(r"\d?>&\d|&>", " ", stripped)
    for raw in split_commands(stripped):
        segment = redact(raw)
        try:
            words = shlex.split(segment, comments=True)
        except ValueError:
            words = segment.split()
        while words and re.match(r"^\w+=", words[0]):
            words.pop(0)
        if not words:
            continue
        program = os.path.basename(words[0])
        if program in IGNORED_PROGRAMS or program in INTERPRETERS or not re.match(r"^[A-Za-z_][\w.+-]*$", program):
            continue
        args = words[1:]
        rest, skip = [], False
        for word in args:
            if skip:
                skip = False
            elif word in ("-C", "-c", "--git-dir", "--work-tree", "--repo", "-R"):
                skip = True
            elif not word.startswith("-"):
                rest.append(word)
        key = program
        if program in SUBCOMMAND_PROGRAMS and rest:
            if program == "git" and rest[0] in IGNORED_GIT:
                continue
            key += " " + rest[0]
            if program == "gh" and len(rest) > 1:
                key += " " + (re.sub(r"\d+", "N", rest[1]) if rest[0] == "api" else rest[1])
        elif program == "curl":
            hosts = re.findall(r"https?://(?:[^/\s]*@)?([\w.-]+)", raw)
            key += " " + (hosts[0] if hosts else "")
        yield key.strip()


def description(path):
    with open(path, encoding="utf-8", errors="replace") as handle:
        head = handle.read(4096)
    front = re.match(r"---\n(.*?)\n---\n", head, re.S)
    match = re.search(r"^description:[ \t]*([^|>\s].*)$", front.group(1), re.M) if front else None
    return clip(match.group(1).strip("'\"") if match else head, 160)


def tilde(path):
    for home in {HOME, os.path.realpath(HOME)}:
        if path.startswith(home + os.sep):
            return "~" + path[len(home):]
    return path


def claude_memory_directory():
    path = os.path.join(HOME, ".claude", "settings.json")
    try:
        with open(path, encoding="utf-8") as f:
            settings = json.load(f)
        folder = settings.get("autoMemoryDirectory") if isinstance(settings, dict) else None
        if isinstance(folder, str) and (folder.startswith("~/") or os.path.isabs(folder)):
            if "\0" in folder:
                raise ValueError("invalid autoMemoryDirectory")
            return os.path.realpath(os.path.expanduser(folder))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        errors.append(f"{path}: {exc}")
        return None
    return None


def memories():
    """Rows of (harness, modified, sessions, path, description)."""
    rows = []
    codex_roots = {os.path.realpath(os.path.join(HOME, ".codex", name)) for name in ("memories", "memories_v2")}
    codex_roots = {root for root in codex_roots if os.path.isdir(root)}

    def add(harness, path, sessions=""):
        try:
            if not os.path.isfile(path):
                return
            # Keep raw Codex inputs out even through aliases on case-insensitive filesystems.
            target = os.path.realpath(path)
            if harness == "claude-code":
                if any(parent.samefile(root) for root in codex_roots for parent in Path(target).parents):
                    return
            elif target != path:
                return
            modified = local(dt.datetime.fromtimestamp(os.path.getmtime(path), dt.timezone.utc))
            rows.append((harness, modified, sessions, tilde(path), description(path)))
        except OSError as exc:
            errors.append(f"{path}: {exc}")

    # Several project folders can link their memory folder to one shared folder; list its files once.
    shared = {}
    custom = claude_memory_directory()
    projects = os.path.join(glob.escape(CLAUDE), "*")
    folders = glob.glob(os.path.join(projects, "memory"))
    if custom:
        folders.append(custom)
    for folder in folders:
        try:
            info = os.stat(folder)
        except FileNotFoundError:
            continue
        except OSError as exc:
            errors.append(f"{folder}: {exc}")
            continue
        key = info.st_dev, info.st_ino
        if custom:
            sessions = len(glob.glob(os.path.join(projects, "*.jsonl"))) if folder == custom else 0
        else:
            logs = os.path.join(glob.escape(os.path.dirname(folder)), "*.jsonl")
            sessions = shared.get(key, (None, 0))[1] + len(glob.glob(logs))
        shared[key] = os.path.realpath(folder), sessions
    for folder, sessions in shared.values():
        for path in Path(folder).glob("*.md"):
            if path.name != "MEMORY.md" and not path.name.startswith("."):
                add("claude-code", str(path), str(sessions))
    for root in codex_roots:
        skills = glob.glob(os.path.join(glob.escape(root), "skills", "*", "SKILL.md"))
        for path in [os.path.join(root, "memory_summary.md"), *skills]:
            add("codex", path)
    return sorted(rows, key=lambda row: (row[0], row[3]))


def remove_when(repos):
    # Scans whole messages, since git reads trailers only from the last paragraph.
    rows = []
    for repo in sorted(repos):
        # Every worktree's HEAD, so a fix committed on a worktree branch counts before the main checkout has it.
        listing = subprocess.run(["git", "-C", repo, "worktree", "list", "--porcelain"], capture_output=True, text=True)
        if listing.returncode:
            errors.append(f"{repo}: git worktree list failed: {clip(listing.stderr)}")
        heads = sorted({line[5:] for line in listing.stdout.splitlines()
                        if line.startswith("HEAD ") and line[5:].strip("0")})
        if not heads and not listing.returncode:
            continue
        result = subprocess.run(
            ["git", "-C", repo, "log", "--date=short", "--format=%x1e%h%x09%ad%x09%s%x09%B", *(heads or ["HEAD"]), "--"],
            capture_output=True, text=True,
        )
        if result.returncode:
            errors.append(f"{repo}: git log failed: {clip(result.stderr)}")
            continue
        for record in result.stdout.split("\x1e")[1:]:
            fields = record.split("\t", 3)
            if len(fields) < 4:
                continue
            values, continued = [], False
            for line in fields[3].splitlines():
                match = re.match(r"Remove-When:(.*)", line, re.I)
                if match:
                    values.append(match.group(1).strip())
                elif continued and line.strip() and not re.match(r"[\w-]+:", line):
                    values[-1] += " " + line.strip()
                else:
                    continued = False
                    continue
                continued = True
            rows.extend((repo, *fields[:3], value) for value in values if value)
    return rows


# A deny hook's message starts with a fixed tag, such as [t3-worktree-hook], that its Remove-When trailer names.
HOOK_TAG = re.compile(r"\[[\w-]+-hook\]")
# Claude Code logs a denial as "<tool>: PreToolUse:<tool> hook error: <message>", with "[<hook command>]: " before the
# message when the hook exits 2. Matching only there skips errors that merely repeat a command quoting the tag.
HOOK_ERROR = re.compile(r"[^\n]*?PreToolUse:\S+ hook error: (?:\[[^\n]*?\]: )?(\[[\w-]+-hook\])")
HOOK_DAYS = 30


def hook_denials(tags):
    # A working deny hook still leaves its denied calls in the logs, so its trailer counts them over HOOK_DAYS whatever
    # the timeframe. Ceilings: this loads the logs a second time, and only Claude Code's denial format counts.
    counts = {tag: collections.Counter() for tag in tags}
    if not tags:
        return counts
    since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=HOOK_DAYS)
    found, sessions = load_all(since)
    mark_briefs(sessions)
    for s in fold(sessions, codex_index() if "codex" in found else {}):
        for ts, kind, text in s.events:
            match = HOOK_ERROR.match(text) if kind == "result-error" and ts and ts >= since else None
            if match and match.group(1) in counts and not s.copied(ts):
                counts[match.group(1)][f"{s.harness}:{s.id}"] += 1
    return counts


GH_TRANSIENT = re.compile(
    r"operation timed out|i/o timeout|TLS handshake timeout|connection reset by peer|"
    r"error connecting to|connection refused|unexpected EOF|temporary failure in name resolution|no such host|HTTP 50[0234]\b",
    re.I,
)


def gh_pages(endpoint, *fields):
    args = ["gh", "api", "-X", "GET", "--paginate", "--slurp", endpoint] + [f for field in fields for f in ("-f", field)]
    for attempt in range(3):
        result = subprocess.run(args, capture_output=True, text=True)
        pages = [] if result.returncode else json.loads(result.stdout)
        if result.returncode:
            problem = clip(result.stderr)
        elif any(isinstance(page, dict) and page.get("incomplete_results") for page in pages):
            problem = "search timed out with incomplete results"
        else:
            break
        if "secondary rate limit" in result.stderr:
            # GitHub asks for a minute's wait. All calls share one wait, or every remaining PR would add its own.
            if not gh_resume:
                gh_resume.append(time.monotonic() + 60)
            wait = gh_resume[0] - time.monotonic()
            if attempt == 2 or wait <= 0:
                gh_gaps.append(f"gh api {endpoint}: {problem}")
                break
            time.sleep(wait)
        elif attempt < 2 and (not result.returncode or GH_TRANSIENT.search(result.stderr)):
            time.sleep(2 * (attempt + 1))
        else:
            gh_gaps.append(f"gh api {endpoint}: {problem}")
            break
    return pages


def search_prs(query, first, last):
    pages = gh_pages("search/issues", f"q=is:pr {query} updated:{first}..{last}", "per_page=100")
    urls = {item["pull_request"]["url"] for page in pages for item in page.get("items", [])}
    total = max((page.get("total_count", 0) for page in pages), default=0)
    if total > len(urls):
        dates = {item["updated_at"][:10] for page in pages for item in page.get("items", []) if item.get("updated_at")}
        if total > 1000 and first < last and dates and all(str(first) <= day <= str(last) for day in dates):
            middle = first + (last - first) // 2
            urls.update(search_prs(query, first, middle))
            urls.update(search_prs(query, middle + dt.timedelta(days=1), last))
        if total > len(urls):
            gh_gaps.append(f"search/issues {query} {first}..{last}: received {len(urls)} of {total} PRs")
    return urls


def review_comments(since, until, repos):
    """Return PR evidence under the repositories' GitHub owners or a skip reason."""
    if not shutil.which("gh"):
        return "gh not found"
    me = subprocess.run(["gh", "api", "user", "--jq", ".login"], capture_output=True, text=True)
    if me.returncode:
        if re.search(r"HTTP 401|gh auth login", me.stderr):
            return "gh not signed in: " + clip(me.stderr, 120)
        errors.append(f"gh api user: {clip(me.stderr)}")
        return "gh api user failed"
    me = me.stdout.strip()
    # `updated` is the PR's latest update, so a PR updated after the window can still hold comments inside it:
    # search through today in UTC and apply both bounds to each comment.
    first = since.astimezone(dt.timezone.utc).date()
    today = dt.datetime.now(dt.timezone.utc).date()
    # Match owners, not repos: a session in a since-deleted worktree resolves to no repo, but its owner's other repos still do.
    # Ceiling: an ssh host alias for github.com isn't matched; resolve it with `ssh -G` if one turns up.
    owners = set()
    for repo in repos:
        remotes = subprocess.run(["git", "-C", repo, "remote", "-v"], capture_output=True, text=True).stdout
        owners.update(m.lower() for m in re.findall(r"github\.com(?::\d+)?[:/]([\w.-]+)/", remotes))
    prs = set()
    # `involves` covers author, assignee, mentions, and commenter, but not a review without comments.
    if not owners or first > today:
        return []
    for role in ("involves", "reviewed-by"):
        for url in search_prs(f"{role}:{me}", first, today):
            pr = url.split("/repos/", 1)[1]
            if pr.split("/", 1)[0].lower() in owners:
                prs.add(pr)

    def fetch(pr):
        comments = []
        for where, endpoint in (("", f"{pr}/comments"), ("review", f"{pr}/reviews"),
                                ("conversation", pr.replace("/pulls/", "/issues/") + "/comments")):
            for page in gh_pages(f"repos/{endpoint}", "per_page=100"):
                comments.extend((where or c.get("path", ""), c) for c in page)
        return pr, comments

    rows = []
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        for pr, comments in pool.map(fetch, sorted(prs)):
            for where, c in comments:
                ts = parse_ts(c.get("created_at") or c.get("submitted_at"))
                author = (c.get("user") or {}).get("login", "")
                body = re.sub(r"<!--.*?-->|</?(details|summary)>", " ", c.get("body") or "", flags=re.S).strip()
                # Replies are discussion of a finding, not new findings; a pending review has no time yet.
                if not body or c.get("in_reply_to_id") or author == me or not ts or ts < since or (until and ts >= until):
                    continue
                bot = (c.get("user") or {}).get("type") == "Bot" or author.endswith("[bot]")
                rows.append((pr.replace("/pulls/", "#"), local(ts), author, where, str(c.get("id", "")), body, bot))
    return rows


def git_root(path, cache={}):
    if path not in cache:
        cache[path] = None
        if path and os.path.isdir(path):
            # A linked worktree maps to its main checkout, so each repo is listed once.
            dirs = subprocess.run(["git", "-C", path, "rev-parse", "--path-format=absolute", "--git-dir", "--git-common-dir"],
                                  capture_output=True, text=True)
            if dirs.returncode == 0:
                git_dir, common = (os.path.realpath(d) for d in dirs.stdout.split("\n")[:2])
                if git_dir != common:
                    cache[path] = os.path.dirname(common)
                else:
                    top = subprocess.run(["git", "-C", path, "rev-parse", "--show-toplevel"], capture_output=True, text=True)
                    cache[path] = os.path.realpath(top.stdout.strip()) if top.returncode == 0 else common
    return cache[path]


def local_midnight(date, days=0):
    # mktime picks the date's own UTC offset, which differs from today's across a DST change.
    day = dt.datetime.strptime(date, "%Y-%m-%d") + dt.timedelta(days=days)
    return dt.datetime.fromtimestamp(time.mktime((day.year, day.month, day.day, 0, 0, 0, 0, 0, -1))).astimezone()


def local(ts):
    return ts.astimezone().strftime("%Y-%m-%d %H:%M") if ts else ""


def one_shot(session):
    """One prompt, at most one tool call, and no signal but a guessed correction, such as a title generator."""
    kinds = collections.Counter(k for _, k, _ in session.events)
    prompts = kinds["user"] + kinds["automation"]
    return prompts <= 1 and kinds["call"] <= 1 and all(k == "correction?" for _, k, _ in signals(session))


def parse_toml_fields(text):
    fields = {}
    for match in re.finditer(r'^([A-Za-z0-9_-]+)\s*=\s*(""".*?"""|"(?:[^"\\]|\\.)*"|\'[^\']*\'|\S+)', text, re.M | re.S):
        key, raw = match.groups()
        if raw.startswith('"""'):
            fields[key] = raw[3:-3]
        elif raw.startswith('"'):
            try:
                fields[key] = json.loads(raw)
            except json.JSONDecodeError:
                fields[key] = raw[1:-1]
        elif raw.startswith("'"):
            fields[key] = raw[1:-1]
        else:
            fields[key] = raw
    return fields


def plist_schedule(plist):
    parts = []
    interval = plist.get("StartInterval")
    if isinstance(interval, int):
        if interval % 3600 == 0:
            parts.append(f"every {interval // 3600}h")
        elif interval % 60 == 0:
            parts.append(f"every {interval // 60}m")
        else:
            parts.append(f"every {interval}s")
    cal = plist.get("StartCalendarInterval")
    if isinstance(cal, dict):
        cal = [cal]
    if isinstance(cal, list) and cal:
        parts.append("; ".join(",".join(f"{k}={v}" for k, v in sorted(d.items())) for d in cal if isinstance(d, dict)))
    if plist.get("WatchPaths"):
        parts.append("watch:" + ",".join(str(p) for p in plist["WatchPaths"]))
    if plist.get("RunAtLoad"):
        parts.append("at-load")
    return " + ".join(parts) or "on-demand"


def routines():
    """Rows of (source, name, status, schedule, target, detail) for Codex automations and macOS LaunchAgents."""
    rows = []
    if os.path.isdir(CODEX_AUTOMATIONS):
        for path in sorted(glob.glob(os.path.join(CODEX_AUTOMATIONS, "*", "automation.toml"))):
            try:
                with open(path, encoding="utf-8", errors="replace") as handle:
                    fields = parse_toml_fields(handle.read())
            except OSError as exc:
                errors.append(f"{path}: {exc}")
                continue
            name = fields.get("name") or fields.get("id") or os.path.basename(os.path.dirname(path))
            thread = fields.get("target_thread_id", "")
            rows.append((
                "codex",
                name,
                fields.get("status", ""),
                fields.get("rrule", ""),
                f"thread:{thread[:8]}" if thread else "fresh",
                clip(fields.get("prompt", ""), 180),
            ))
    if os.path.isdir(LAUNCH_AGENTS):
        for path in sorted(glob.glob(os.path.join(LAUNCH_AGENTS, "*.plist"))):
            try:
                with open(path, "rb") as handle:
                    plist = plistlib.load(handle)
            except (OSError, plistlib.InvalidFileException, ValueError) as exc:
                errors.append(f"{path}: {exc}")
                continue
            args = plist.get("ProgramArguments") or ([plist["Program"]] if plist.get("Program") else [])
            rows.append((
                "launchd",
                plist.get("Label") or os.path.basename(path),
                "disabled" if plist.get("Disabled") else "enabled",
                plist_schedule(plist),
                tilde(os.path.realpath(path)),
                clip(str(args[0]), 180) if args else "",
            ))
    return rows


def t3_self_thread_ids(text):
    body = text
    if ": " in text:
        head, rest = text.split(": ", 1)
        if not head.lstrip().startswith("{"):
            if not any(head.endswith(name) for name in T3_SELF_TOOLS):
                return ()
            body = rest
    body = body.strip()
    if not body.startswith("{"):
        return ()
    try:
        data = json.loads(body)
    except ValueError:
        return ()
    if not isinstance(data, dict):
        return ()
    return tuple(v for k in ("parentThreadId", "currentThreadId") for v in (data.get(k),)
                 if isinstance(v, str) and re.fullmatch(T3_ID, v))


def group_t3_sessions(sessions):
    runs = collections.defaultdict(list)
    launches = collections.defaultdict(list)
    links = []
    for s in sessions:
        ids = set()
        prompt = None
        for ts, kind, text in s.events:
            if s.copied(ts):
                continue
            if kind == "history":
                ids.add(T3_HISTORY.match(text.lstrip()).group(1))
            elif prompt is None and kind in ("user", "automation") and not text.lstrip().startswith(SKIP_USER):
                prompt = ts, text.lstrip()
            elif kind == "result":
                ids.update(t3_self_thread_ids(text))
        # Conflicting IDs aren't enough evidence to link a thread to its children.
        own = ids.pop() if len(ids) == 1 else None
        started, first = prompt or (s.start, "")
        match = T3_FROM_THREAD.match(first)
        sender = match.group(1) if match else None
        if own and first.startswith(T3_TOOLS) and not s.retro_since:
            # A tools continuation stays under the thread's original handoff.
            sender = own
        elif own and started:
            runs[own].append((started, sender, s.retro_since))
            if T3_SCHEDULE.match(first):
                launches[own].append((started, s.id))
        links.append((s, own, sender, started))

    # A T3 thread can span several provider sessions. Follow the run active at each handoff.
    for s, own, thread, sent_at in links:
        seen = set()
        while thread and sent_at and thread not in seen:
            seen.add(thread)
            parent = max((run for run in runs[thread] if run[0] <= sent_at), key=lambda run: run[0], default=None)
            if not parent:
                break
            started, sender, retro_since = parent
            if retro_since and retro_since <= sent_at:
                s.mark_retro(sent_at)
            if not sender:
                break
            thread, sent_at = sender, started
        else:
            thread = None
        root = thread or own
        s.assignment = f"t3:{root}" if root else ""
        # Each scheduled launch starts a new assignment, even in a reused thread.
        if root in launches and sent_at:
            launch = max((run for run in launches[root] if run[0] <= sent_at), default=None)
            if launch:
                s.assignment += f"@{launch[1]}"


def collect_sessions(since, until):
    def inside(ts):
        if since is None and until is None:
            return True
        return ts is not None and (since is None or ts >= since) and (until is None or ts < until)

    found, sessions = load_all(since)
    mark_briefs(sessions)
    sessions = fold(sessions, codex_index() if "codex" in found else {})
    group_t3_sessions(sessions)
    sessions = [s for s in sessions if not one_shot(s)]
    for s in sessions:
        s.events = [e for e in s.events if inside(e[0]) and not s.copied(e[0])]
        s.commands = [c for c in s.commands if inside(c[0]) and not s.copied(c[0])]
        s.tokens = [t for t in s.tokens if inside(t[0]) and not s.copied(t[0])]
        s.hooks = [h for h in s.hooks if inside(h[0]) and not s.copied(h[0])]
        s.start = min((e[0] for e in s.events if e[0]), default=None)
    sessions = [s for s in sessions if s.events]
    fallback = since or dt.datetime.max.replace(tzinfo=dt.timezone.utc)
    sessions.sort(key=lambda s: s.start or fallback)
    return found, sessions


def run_report(args):
    since = local_midnight(args.since)
    until = local_midnight(args.until, days=1) if args.until else None
    found, sessions = collect_sessions(since, until)

    counts = collections.Counter(s.harness for s in sessions)
    emit("# harnesses read: " + (", ".join(f"{h} ({counts[h]} sessions)" for h in found) or "none"))
    emit("\n## sessions\nharness\tsession\tstart\tcwd\tsubagents\tturns\ttokens\tretro\tfirst prompt\tassignment")
    for s in sessions:
        user_turns = [t for _, k, t in s.events if k == "user" and not t.lstrip().startswith(SKIP_USER)]
        first = user_turns[0] if user_turns else ""
        total_tokens = sum(n for _, n in s.tokens)
        emit(
            f"{s.harness}\t{s.id}\t{local(s.start)}\t{s.cwd}\t{s.subagents}\t{len(user_turns)}\t"
            f"{total_tokens or ''}\t{'yes' if s.retro_since else ''}\t{clip(first, 120)}\t{s.assignment}"
        )

    emit("\n## signals (retro sessions skipped)\nsession\ttime\tkind\texcerpt")
    for s in sessions:
        # Ceiling: this also drops other work done in a retro session. Skipping only the retro's own turns would fix it.
        if s.retro_since:
            continue
        for ts, kind, text in (*signals(s), *hook_signals(s)):
            emit(f"{s.harness}:{s.id}\t{local(ts)}\t{kind}\t{clip(text)}")

    emit("\n## repeated across assignments (heuristic)\nassignments\tkey\texamples")
    seen = collections.defaultdict(dict)
    for s in sessions:
        if s.retro_since:
            continue
        session_id = f"{s.harness}:{s.id}"
        for _, command in s.commands:
            for key in command_keys(command):
                seen[key].setdefault(s.assignment or session_id, session_id)
    for key, ids in sorted(seen.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        if len(ids) >= 2:
            emit(f"{len(ids)}\t{key}\t{', '.join(sorted(ids.values())[:5])}")

    repos = {r for r in (git_root(s.cwd) for s in sessions) if r}
    repos.update(git_root(os.path.expanduser(r)) or os.path.realpath(os.path.expanduser(r)) for r in args.repo)
    rows = review_comments(since, until, repos)
    if isinstance(rows, str):
        emit(f"\n## PR comments skipped: {rows}")
    else:
        gap = " INCOMPLETE, some GitHub reads failed" if gh_gaps else ""
        emit(f"\n## PR comments and reviews (repeated bot messages folded){gap}\nprs\ttime\tauthor\twhere\tids\texcerpt")
        groups = collections.defaultdict(list)
        for pr, stamp, author, where, cid, body, bot in rows:
            identity = None if bot else (pr, cid)
            groups[author, where, body, identity].append((pr, stamp, cid))
        for (author, where, body, _), group in groups.items():
            references = ", ".join(dict.fromkeys(pr for pr, _, _ in group))
            ids = ", ".join(cid for _, _, cid in group)
            emit("\t".join([references, group[0][1], author, where, ids, clip(body, 300)]))

    emit("\n## routines\nsource\tname\tstatus\tschedule\ttarget\tdetail")
    for row in routines():
        emit("\t".join(row))

    emit("\n## memories\nharness\tmodified\tsessions\tpath\tdescription")
    for row in memories():
        emit("\t".join(row))

    trailers = remove_when(repos)
    emit("\n## Remove-When trailers\nrepo\tcommit\tdate\tsubject\tcondition")
    for row in trailers:
        emit("\t".join(row))

    tags = sorted({tag for row in trailers for tag in HOOK_TAG.findall(row[-1])})
    emit(f"\n## hook tags in trailers: denied calls in the last {HOOK_DAYS} days\ntag\tdenials\tsessions")
    for tag, sessions_by_id in hook_denials(tags).items():
        emit(f"{tag}\t{sum(sessions_by_id.values())}\t{', '.join(sorted(sessions_by_id))}")


def print_context(events, hits, around, pattern):
    hit_set = set(hits)
    shown = set()
    for i in hits:
        emitted = False
        for j in range(max(0, i - around), min(len(events), i + around + 1)):
            if j in shown:
                continue
            shown.add(j)
            emitted = True
            ts, kind, text = events[j]
            excerpt = clip_match(text, pattern, 600) if j in hit_set else clip(text, 600)
            emit(f"{'>' if j in hit_set else ' '} {local(ts)}\t{kind}\t{excerpt}")
        if emitted:
            emit("--")


def run_context(args):
    try:
        pattern = re.compile(args.context[1], re.I)
    except re.error as exc:
        sys.exit(redact(f"invalid regex: {exc}"))
    prefix = args.context[0]
    around = max(0, 3 if args.around is None else args.around)
    index = codex_index() if os.path.isdir(CODEX) else {}
    groups = collections.defaultdict(set)
    if os.path.isdir(CLAUDE):
        for path in glob.glob(os.path.join(CLAUDE, "**", "*.jsonl"), recursive=True):
            parts = path.split(os.sep)
            root_id = parts[parts.index("subagents") - 1] if "subagents" in parts else os.path.basename(path)[:-6]
            if root_id.startswith(prefix) or prefix in os.path.basename(path):
                groups[("claude-code", root_id)].add(path)
    if os.path.isdir(CURSOR):
        for path in glob.glob(os.path.join(CURSOR, "*", "agent-transcripts", "**", "*.jsonl"), recursive=True):
            parts = path.split(os.sep)
            raw_root = parts[parts.index("subagents") - 1] if "subagents" in parts else os.path.basename(path)[:-6]
            root_id = cursor_id(raw_root)
            if root_id.startswith(prefix) or raw_root.startswith(prefix) or prefix in os.path.basename(path):
                groups[("cursor", root_id)].add(path)
    for (harness, sid), (parent, path) in index.items():
        child = Session(harness, sid, path)
        child.parent = parent
        root_id = root_of(child, index)[0] if parent else sid
        if root_id and (root_id.startswith(prefix) or prefix in os.path.basename(path)):
            groups[(harness, root_id)].add(path)
    if not groups:
        sys.exit(redact(f"no session matches {prefix}"))
    for harness, root_id in sorted(groups):
        events = []
        for path in sorted(groups[(harness, root_id)]):
            session = LOADERS[harness](path)
            mark_briefs([session])
            events.extend(session.events)
        events.sort(key=lambda e: e[0] or dt.datetime.max.replace(tzinfo=dt.timezone.utc))
        hits = [i for i, e in enumerate(events) if pattern.search(e[2])]
        if hits:
            emit(f"== {harness} {root_id} ==")
            print_context(events, hits, around, pattern)


def run_grep(args):
    try:
        pattern = re.compile(args.grep, re.I)
    except re.error as exc:
        sys.exit(redact(f"invalid regex: {exc}"))
    since = local_midnight(args.since) if args.since else None
    until = local_midnight(args.until, days=1) if args.until else None
    around = max(0, 0 if args.around is None else args.around)
    _, sessions = collect_sessions(since, until)
    if around == 0:
        emit("harness\tsession\ttime\tkind\texcerpt")
    for s in sessions:
        if s.retro_since and not args.include_retro:
            continue
        events = sorted(s.events, key=lambda e: e[0] or dt.datetime.max.replace(tzinfo=dt.timezone.utc))
        hits = [i for i, e in enumerate(events) if pattern.search(e[2])]
        if not hits:
            continue
        if around == 0:
            for i in hits:
                ts, kind, text = events[i]
                emit(f"{s.harness}\t{s.id}\t{local(ts)}\t{kind}\t{clip_match(text, pattern, 600)}")
        else:
            emit(f"== {s.harness} {s.id} ==")
            print_context(events, hits, around, pattern)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--since", help="first local date to include, YYYY-MM-DD")
    parser.add_argument("--until", help="last local date to include, YYYY-MM-DD")
    parser.add_argument("--repo", action="append", default=[], help="extra repo to list Remove-When trailers from")
    parser.add_argument("--context", nargs=2, metavar=("SESSION", "REGEX"), help="print events around REGEX in a session")
    parser.add_argument("--grep", metavar="REGEX", help="print events matching REGEX across sessions")
    parser.add_argument("--around", type=int, default=None, help="events to show around each match (default: 3 for --context, 0 for --grep)")
    parser.add_argument("--include-retro", action="store_true", help="include retro sessions in --grep results")
    args = parser.parse_args()
    if args.context and args.grep:
        parser.error("pass only one of --context or --grep")
    if args.context:
        run_context(args)
    elif args.grep:
        run_grep(args)
    elif args.since:
        run_report(args)
    else:
        parser.error("pass --since, --context, or --grep")
    for gap in gh_gaps:
        emit(f"warning: {gap}", file=sys.stderr)
    for error in dict.fromkeys(errors):
        emit(f"error: {error}", file=sys.stderr)
    sys.exit(2 if errors else 0)


if __name__ == "__main__":
    main()
