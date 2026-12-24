import json
import os
from pathlib import Path
import plistlib
import shlex
import sqlite3
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parent / "skills/agent-retro/scripts/collect.py"
SINCE = ("--since", "2020-01-01")


def user(text, minute=0, **fields):
    return dict(timestamp=f"2021-01-01T01:{minute:02d}:00Z", type="user", message=dict(content=text), **fields)


@unittest.skipUnless(os.name == "posix", "uses shell stubs")
class Collector(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.env = dict(HOME=str(self.home), TMPDIR=str(self.home), TZ="UTC", PYTHON=sys.executable,
                        PATH=str(self.home) + os.pathsep + os.environ["PATH"], GIT_CONFIG_NOSYSTEM="1")
        self.gh = self.home / "gh"
        self.gh.write_text("#!/bin/sh\necho 'HTTP 401' >&2; exit 1\n")
        self.gh.chmod(0o700)

    def log(self, name, records, folder=".claude/projects/test"):
        path = self.home / folder / (name + ".jsonl")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(r) + "\n" for r in records))

    def collect(self, *args, status=0):
        result = subprocess.run([sys.executable, "-I", "-S", SCRIPT, *args], env=self.env, cwd=self.home,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, status, result.stderr)
        return result.stdout + result.stderr

    def test_sensitive_output(self):
        quoted = shlex.quote("X-Api-Key: abc'CANARY")
        self.log("private", [user("wrong TOKEN=CANARY"), user("actually https://user:CANARY@example.invalid/path"),
                             user('wrong Authorization: Bearer CANARY'), user('wrong {"api_key": "CANARY"}'),
                             user("wrong curl -H 'X-Api-Key: CANARY' https://two.invalid; gh pr list"),
                             user('wrong curl -H "X-Api-Key: "CANARY https://three.invalid; gh pr list'),
                             user('wrong curl -H "X-Api-Key: abc",CANARY https://two.invalid; gh pr list'),
                             user('wrong curl -H "X-Api-Key: abc"]CANARY https://two.invalid; gh pr list'),
                             user(f"wrong curl -H {quoted} https://four.invalid; gh pr list")])
        self.log("adjacent", [user('wrong {"header":"X-Api-Key: abc","token": "CANARY"}'),
                              user("wrong {'header':'X-Api-Key: abc','token': 'CANARY'}"),
                              user("wrong ['curl','-H','X-Api-Key: abc','-u', 'alice:CANARY']"),
                              user('wrong ["curl","-H","X-Api-Key: abc","-u", "alice:CANARY"]'),
                              user('wrong curl https://one.invalid -H "X-Api-Key: CANARY";gh pr list')])
        self.log("shell", [user("wrong curl -ualice:CANARY"), user("wrong curl --user=alice:CANARY"),
                           user(r"wrong TOKEN=abc\ CANARY"), user(r"wrong TOKEN='a'\''CANARY'"),
                           user('wrong env "API_KEY=prefix CANARY" example'),
                           user("wrong env 'API_KEY=prefix CANARY' example"),
                           user(r'wrong await tools.exec_command({"cmd":"export TOKEN=abc\\ CANARY; gh pr list"})'),
                           user('wrong Cookie: theme=blue; session=CANARY'),
                           user('wrong API_KEY="prefix \\" CANARY"')])
        commands = (r'export TOKEN=abc\ CANARY; gh pr list', r'export TOKEN="prefix \" CANARY"; gh pr list',
                    "curl -b session=CANARY", "curl -sSu alice:CANARY", "curl --proxy-user alice:CANARY",
                    "curl --proxy-user " + chr(92) + "\n  alice:CANARY https://example.invalid")
        self.log("tools", [user("task"), user("two")] + [
            dict(user([dict(type="tool_use", name="Bash", input=dict(command=cmd))]), type="assistant")
            for cmd in commands])
        argv = ["curl", "-sSu", "alice:CANARY", "-b", "session=CANARY", "-ualice:CANARY",
                "--user=alice:CANARY", "--oauth2-bearer", "CANARY", "-bsession=CANARY", "https://example.invalid"]
        call = dict(type="function_call", name="shell", arguments=json.dumps(dict(command=argv)))
        self.log("argv", [dict(type="session_meta", payload=dict(id="argv")),
                          *[dict(type="response_item", timestamp="2021-01-01T00:00:00Z", payload=call)] * 3],
                 ".codex/sessions")
        folder = self.home / "Library/LaunchAgents"
        folder.mkdir(parents=True)
        (folder / "run.plist").write_bytes(plistlib.dumps(dict(ProgramArguments=["example", "--token", "CANARY"])))
        self.gh.write_text("#!/bin/sh\necho 'HTTP 401 password=CANARY' >&2; exit 1\n")
        for args in (SINCE, ("--grep", "CANARY"), ("--context", "private", "CANARY")):
            with self.subTest(args=args):
                result = self.collect(*args)
                self.assertNotIn("CANARY", result)
                self.assertIn("wrong", result)
                if args != ("--context", "private", "CANARY"):
                    self.assertIn(";gh pr list", result)
                self.assertIn("example.invalid/path", result)
                for host in ("two", "three", "four"):
                    self.assertIn(f"{host}.invalid; gh pr list", result)

    def test_masked_failure_excerpt(self):
        fixture = 'user([dict(type="tool_result", content=prefix + " bash: gh: command not found")])'
        pager = 'chezmoi: diff: exec: "cat": executable file not found in %PATH%'
        self.log("masked", [user("task")] + [
            user([dict(type="tool_result", content=[dict(text=prefix + " bash: gh: command not found"), dict(text="done")])])
            for prefix in ("a" * 400, "Authorization: Bearer CANARY\n")])
        outputs = (
            fixture + '\nself.assertIn("bash: gh: command not found", report)',
            r'self.assertEqual(actual, "bash: gh: command not found\n")',
            'self.assertIn("zsh: command not found: gh", report)',
            'self.assertIn("(127, \'\', \'bash: gh: command not found\')", report)',
            'self.assertEqual(actual, {"text": "bash: gh: command not found"})',
            "expected = " + json.dumps(dict(exit_code=0, output=pager)),
            json.dumps(dict(expected=dict(text=pager))),
            "claude-code:x\t2021-01-01 01:00\tmasked-error\tbash: gh: command not found",
            "Bash: " + json.dumps(dict(output="codex:x\t2021-01-01 01:00\tmasked-error\tbash: gh: command not found")),
            fixture + "\n" + "a" * 400 + "\nactual failure: bash: gh: command not found",
            [dict(text=fixture + "\n" + "a" * 400 + "\n" + pager), dict(text="done")],
            [dict(text=json.dumps(dict(exit_code=0, output=pager), indent=2)), dict(text="done")],
            str((127, "", "bash: missing: command not found")),
        )
        self.log("tools", [dict(type="response_item", timestamp="2021-01-01T00:00:00Z",
                                payload=dict(type="custom_tool_call_output", output=text))
                           for text in outputs], ".codex/sessions")
        report = self.collect(*SINCE)
        self.assertEqual(report.count("\tmasked-error\t"), 6)
        self.assertIn("actual failure: bash: gh: command not found", report)
        self.assertIn("bash: missing: command not found", report)
        self.assertEqual(report.count("executable file not found in %PATH%"), 2)
        self.assertEqual(report.count("bash: gh: command not found"), 3)
        self.assertNotIn("CANARY", report)

    def test_t3_assignments(self):
        def history(thread):
            return user(f"[Historical user; user_message; thread={thread}; run=r; item=i]\nwrong, run agent-retro")

        def handoff(thread, linked="", minute=0):
            return user(f'[T3 Code: the agent in T3 thread "{thread}"{linked} sent this message, not the user.]\nwrong task', minute)

        def command(cmd):
            return dict(user([dict(type="tool_use", name="Bash", input=dict(command=cmd))]), type="assistant")

        schedule = '[T3 Code: scheduled task "scheduled-task:a" sent this prompt, not the user typing in this chat.]'
        self.log("parent", [history("root"), user(schedule + "\nwrong time"), user("actually keep this"), command("gh pr list")])
        self.log("child", [history("middle"), handoff("root"), command("gh pr list"), command("gh issue list")])
        self.log("leaf", [handoff("middle", ' on linked environment "remote"'), command("gh issue list"), command("gh pr list")])
        self.log("other", [user("new request"), handoff("root"), command("gh pr list")])
        self.log("earlier", [history("weekly"), user("new task"), user("wrong file")])
        self.log("before", [handoff("weekly", minute=1), user("wrong before", 2)])
        self.log("retro", [history("weekly"), user(schedule + "\nrun agent-retro", 3), user("wrong self", 4)])
        self.log("helper", [handoff("weekly", minute=5), user("wrong helper", 6)])
        self.log("later", [history("weekly"), user("next task", 7)])
        self.log("after", [handoff("weekly", minute=8), user("wrong after", 9)])
        for minute in (10, 20):
            self.log(f"job{minute}", [history("daily"), user(schedule, minute), command("gh run list"), command("gh run list")])
            self.log(f"part{minute}", [history(f"worker{minute}"), handoff("daily", minute=minute + 1),
                                       user("continue"), command("gh run list")])
        tools = "[T3 Code: this message came through T3 Code's tools, not from the user typing in this chat.]"
        self.log("resumed", [history("worker10"), user(tools + "\ncontinue", 22), user("ok"), command("gh run list")])
        self.log("followup", [handoff("worker10", minute=23), user("ok"), command("gh run list")])
        report = self.collect(*SINCE)
        self.assertEqual(report.count("\tt3:daily@job10\n"), 4)
        self.assertEqual(report.count("\tcorrection?\t"), 4)
        self.assertIn("\tcorrection?\twrong after", report)
        self.assertIn("\tcorrection?\twrong before", report)
        self.assertIn("\tcorrection?\twrong file", report)
        self.assertIn("\t1\t\t\tactually keep this\t", report)
        self.assertEqual(report.count("\tt3:root@parent\n"), 3)
        self.assertIn("2\tgh pr list\t", report)
        self.assertIn("2\tgh run list\t", report)
        self.assertNotIn("\tgh issue list\t", report)
        self.assertIn("\thistory\t", self.collect("--grep", "Historical user"))
        self.assertIn("\tautomation\t", self.collect("--context", "leaf", "wrong task"))

    def test_command_after_credential(self):
        for suffix in "ab":
            cmd = ("export TOKEN=CANARY; pwd && gh pr list; "
                   "curl -H 'Authorization: Bearer CANARY' https://example.invalid/path; "
                   "curl -H 'X-Api-Key: CANARY' https://two.invalid; curl https://user:CANARY@three.invalid")
            self.log("cmd" + suffix, [user("task"), user("next", 1),
                     dict(user([dict(type="tool_use", name="Bash", input=dict(command=cmd))]), type="assistant")])
        report = self.collect(*SINCE)
        self.assertIn("2\tgh pr list\t", report)
        for host in ("example", "two", "three"):
            self.assertIn(f"2\tcurl {host}.invalid\t", report)
        self.assertNotIn("CANARY", report)

    def test_retro_invocation_and_fork(self):
        self.log("slash", [user("<command-name>/agent-retro</command-name>"), user("wrong self")])
        self.log("wrapped", [user("<command-message>agent-retro</command-message>\n"
                                  "<command-name>/agent-retro</command-name>"), user("wrong wrapped")])
        self.log("fork", [user("run agent-retro", forkedFrom={"sessionId": "old"}),
                          user("new task", 1), user("wrong fork", 2)])
        result = self.collect("--grep", "wrong")
        self.assertNotIn("wrong self", result)
        self.assertNotIn("wrong wrapped", result)
        self.assertIn("wrong fork", result)

    def test_hook_problems_stay_out_of_session_activity(self):
        def hook(minute, tool="Bash", command="guard", **fields):
            return dict(timestamp=f"2021-01-01T01:{minute:02d}:00Z", type="attachment",
                        attachment=dict(type="hook_non_blocking_error", hookEvent="PreToolUse",
                                        hookName=f"PreToolUse:{tool}", command=command, stderr="", stdout="",
                                        exitCode=7), **fields)
        preview = dict(type="hook_additional_context", hookEvent="SessionStart", content=["<persisted-output> cut"])
        self.log("root", [dict(timestamp="2021-01-01T01:01:00Z", type="attachment", attachment=preview),
                          user("task", 10), user("two", 11), hook(30), hook(31, "Edit"),
                          hook(32, command="jq '{a: 1}'"), hook(33, command="jq '{a: 2}'")])
        self.log("agent-1", [user("brief", 20), hook(21)], ".claude/projects/test/root/subagents")
        self.log("idle", [hook(40)])
        self.log("fork", [user("old", 1, forkedFrom={"sessionId": "root"}), hook(2, forkedFrom={"sessionId": "root"}),
                          user("new", 50), user("two", 51)])
        report = self.collect(*SINCE)
        self.assertRegex(report, r"claude-code:root\t[^\t]*:21\thook-error\t3x PreToolUse guard: exit 7\n")
        self.assertEqual(report.count("\t1x PreToolUse jq"), 2)
        self.assertIn("\ttruncated-context\t1x SessionStart: <persisted-output> cut", report)
        self.assertRegex(report, r"claude-code\troot\t[^\t]*:10\t")
        self.assertNotIn("claude-code\tidle\t", report)
        self.assertNotIn("claude-code:fork", report)

    def test_malformed_nested_messages(self):
        self.log("broken", [user([None]), user("task"),
                            dict(user([dict(type="tool_use", name="Skill", input="foo")]), type="assistant"),
                            user("wrong \ud800"), user("wrong but retained")])
        result = self.collect(*SINCE, status=2)
        self.assertIn("broken.jsonl:1", result)
        self.assertIn("broken.jsonl:3", result)
        self.assertIn("broken.jsonl:4", result)
        self.assertIn("wrong but retained", result)

    def test_record_recovery_and_attribution(self):
        for suffix in "ab":
            sid = "01234567-" + suffix
            self.log(sid, [None, {"type": "session_meta", "payload": {"id": sid}},
                           {"type": "response_item", "timestamp": "bad", "payload": {}},
                           dict(type="response_item", timestamp="2021-01-01T01:00:00Z",
                                payload=dict(type="function_call_output",
                                             output=json.dumps(dict(exit_code=1, output="wrong \ud800")))),
                           *[dict(type="response_item", timestamp="2021-01-01T01:00:00Z",
                                  payload=dict(type="message", role="user", content=msg))
                             for msg in ("task", "wrong " + suffix)]], ".codex/sessions")
        for args in (SINCE, ("--grep", "wrong"), ("--context", "01234567", "wrong")):
            result = self.collect(*args, status=2)
            for suffix in "ab":
                for line in (1, 3, 4):
                    self.assertIn(f"01234567-{suffix}.jsonl:{line}", result)
                self.assertIn("wrong " + suffix, result)
                self.assertIn("01234567-" + suffix, result.split("error:")[0].split("## signals")[-1])

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.home, env=self.env, check=True)

    def test_cursor_database_recovery(self):
        self.log("agent-one", [dict(role="user", message=dict(content="first")),
                               dict(role="user", message=dict(content="wrong retained"))],
                 ".cursor/projects/test/agent-transcripts")
        folder = self.home / ".cursor/projects/test/sdk-agent-store/test"
        folder.mkdir(parents=True)
        with sqlite3.connect(folder / "index.db") as db:
            db.executescript("""
                CREATE TABLE agents(agent_id, workspace_ref);
                INSERT INTO agents VALUES (X'0102', NULL);
                INSERT INTO agents VALUES ('agent-one', '/missing-synthetic-workspace');
                CREATE TABLE runs(run_id, agent_id, status, error_code, usage_json, started_at,
                                  finished_at, cancelled_at, turn_number);
                INSERT INTO runs VALUES (1,'agent-one','ERROR','bad',NULL,999999999999999,NULL,NULL,1);
                INSERT INTO runs VALUES (2,'agent-one','ERROR','later',NULL,'2021-01-01T00:00:00Z',NULL,NULL,2);
                CREATE TABLE run_events(run_id,created_at,payload_json,seq);
            """)
        report = self.collect(*SINCE, status=2)
        self.assertIn("index.db:agent 1", report)
        self.assertIn("index.db:run 1", report)
        self.assertIn("wrong retained", report)
        self.assertIn("run: later", report)

    def test_valid_history_with_unborn_worktree(self):
        self.git("init", "-q")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit",
                 "--allow-empty", "-qm", "fixture\n\nRemove-When: recovered condition")
        self.git("worktree", "add", "-q", "--orphan", "-b", "pages", "empty")
        (self.home / "HEAD").touch()
        self.assertIn("recovered condition", self.collect(*SINCE, "--repo", self.home))

    def test_search_gap_and_review_identity(self):
        self.git("init", "-q")
        self.git("remote", "add", "origin", "https://github.com/fixture/project.git")
        self.gh.write_text("""#!/bin/sh
exec "$PYTHON" -I -S "$HOME/responses.py" "$@"
""")
        (self.home / "responses.py").write_text("""import json, sys
if sys.argv[2] == 'user':
    print('me')
    sys.exit()
endpoint = sys.argv[6]
if endpoint == 'search/issues':
    page = dict(total_count=3, incomplete_results=False, items=[
        dict(pull_request=dict(url=f'https://api.github.com/repos/fixture/project/pulls/{n}')) for n in (1, 2)])
elif endpoint.endswith('/reviews'):
    page = [dict(id=10, submitted_at='2021-01-01T10:00:00Z', body='common status', user=dict(login='ci[bot]', type='Bot'))]
    if endpoint.endswith('/1/reviews'):
        page.extend(dict(id=n, submitted_at='2021-01-01T10:00:00Z', body='same '*70+str(n),
                         user=dict(login='peer')) for n in (21, 22))
else:
    page = []
print(json.dumps([page]))
""")
        result = self.collect(*SINCE, "--repo", self.home)
        self.assertIn("INCOMPLETE", result)
        self.assertEqual(result.count("common status"), 1)
        self.assertIn("fixture/project#2", result)
        self.assertEqual(result.count("peer"), 2)
        self.assertIn("\t21\t", result.split("peer")[1])
        self.assertIn("\t22\t", result.split("peer")[2])
