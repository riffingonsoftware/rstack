import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parent / "skills/review/scripts/snapshot.py"


@unittest.skipUnless(os.name == "posix", "uses POSIX permissions and shell stubs")
class Snapshot(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.source = self.root / "checkout"
        self.source.mkdir()
        self.env = dict(HOME=str(self.root), TMPDIR=str(self.root), GIT_CONFIG_NOSYSTEM="1",
                        PATH=str(self.root) + os.pathsep + os.environ["PATH"])
        self.mise = self.root / "mise"
        self.mise.write_text("#!/bin/sh\nexit 1\n")
        self.mise.chmod(0o700)
        self.git("init", "-q")
        for name in ("local.cfg", "file"):
            (self.source / name).write_text("tracked")
        self.git("add", ".")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "fixture")

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.source, env=self.env, check=True)

    def snapshot(self, *args, success=True):
        result = subprocess.run([sys.executable, "-I", "-S", SCRIPT, *args], cwd=self.root,
                                env=self.env, capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, success, result)
        return result

    def create(self, *args):
        result = self.snapshot("create", self.source, *args)
        repo = Path(result.stdout.splitlines()[0][6:])
        self.addCleanup(self.snapshot, "remove", repo)
        return repo

    def test_compare_worktrees(self):
        (self.source / "link").symlink_to("missing")
        if os.chmod in os.supports_follow_symlinks:
            os.chmod(self.source / "link", 0o755, follow_symlinks=False)
        (self.source / "local.cfg").chmod(0o644)
        (self.source / "old").touch()
        (self.source / ".gitignore").write_text("output\n")
        first = self.create()
        (first / "output").write_text("ignored")
        self.snapshot("compare", first, self.create())

        if os.chmod in os.supports_follow_symlinks:
            os.chmod(self.source / "link", 0o700, follow_symlinks=False)
            result = self.snapshot("compare", first, self.create(), success=False)
            self.assertEqual(result.stdout, "changed: 'link'\n")

        self.git("update-index", "--assume-unchanged", "file")
        (self.source / "file").write_bytes(b"change\0")
        (self.source / "local.cfg").chmod(0o600)
        self.git("add", "--refresh", "local.cfg")
        (self.source / "old").rename(self.source / "new\nname")
        (self.source / "link").unlink()
        (self.source / "link").symlink_to("also-missing")
        second = self.create()
        result = self.snapshot("compare", first, second, success=False)
        self.assertEqual(result.stdout.splitlines(), [
            "changed: 'file'", "changed: 'link'", "changed: 'local.cfg'", r"changed: 'new\nname'", "changed: 'old'",
        ])

        (self.source / "file").unlink()
        result = self.snapshot("compare", second, self.create(), success=False)
        self.assertEqual(result.stdout, "changed: 'file'\n")

    def test_compare_source_inventory(self):
        (self.source / ".gitignore").write_text("ignored\n")
        excludes = self.root / ".config/git/ignore"
        excludes.parent.mkdir(parents=True)
        excludes.write_text("scratch\n")
        self.git("config", "--local", "core.excludesFile", os.devnull)
        (self.source / "scratch").write_text("one")
        (self.source / "ignored").write_text("one")
        self.git("add", "-f", "ignored")
        self.git("update-index", "--skip-worktree", "file", "local.cfg")
        (self.source / "local.cfg").unlink()
        first = self.create()
        self.assertEqual((first / "local.cfg").read_text(), "tracked")
        (self.source / "scratch").write_text("two")
        (self.source / "ignored").write_text("two")
        self.git("add", "-f", "ignored")
        (self.source / "file").write_text("modified")
        result = self.snapshot("compare", first, self.create(), success=False)
        self.assertEqual(result.stdout.splitlines(), ["changed: 'file'", "changed: 'ignored'", "changed: 'scratch'"])

    def test_compare_replaced_parent(self):
        (self.source / "dir").mkdir()
        self.git("mv", "file", "dir/file")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "nested")
        first, second = self.create(), self.create()
        (second / "dir/file").unlink()
        (second / "dir").rmdir()
        (second / "dir").symlink_to(self.source / "dir")
        result = self.snapshot("compare", first, second, success=False)
        self.assertIn("changed: 'dir/file'", result.stdout)

    def test_compare_revisions(self):
        first = self.create("--rev", "HEAD")
        (first / "report.json").touch()
        self.snapshot("compare", first, self.create("--rev", "HEAD"))
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "commit", "--allow-empty", "-qm", "same files")
        second = self.create("--rev", "HEAD")
        self.assertIn("head:", self.snapshot("compare", first, second, success=False).stdout)
        self.git("-C", second, "update-ref", "refs/review/base", "HEAD^")
        self.assertIn("base:", self.snapshot("compare", second, self.create("--rev", "HEAD"), success=False).stdout)

    def test_inherited_index(self):
        (self.source / "file").write_text("second")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qam", "update")
        index = self.source / ".git/index"
        before = index.read_bytes()
        self.env["GIT_INDEX_FILE"] = str(index)
        result = self.snapshot("create", self.source, "--rev", "HEAD^")
        self.addCleanup(self.snapshot, "remove", result.stdout.splitlines()[0][6:])
        self.assertEqual(index.read_bytes(), before)

    def test_ignored_replacement(self):
        self.git("rm", "--cached", "-q", "local.cfg")
        (self.source / ".gitignore").write_text("local.cfg\n")
        (self.source / "local.cfg").write_text("private")
        self.assertFalse((self.create() / "local.cfg").exists())

    def test_configured_link(self):
        (self.source / ".git/info/exclude").write_text("/state\n/other\n")
        (self.source / "state").mkdir()
        cache = self.source / "state/cache"
        cache.write_text("private")
        (self.source / "other").write_text("private")
        for path in ("state/cache", "state/missing", "file"):
            self.git("config", "--local", "--add", "review.link", path)
        result = self.snapshot("create", self.source)
        repo = Path(result.stdout.splitlines()[0][6:])
        self.assertEqual(result.stdout.splitlines()[2:], ["linked: state/cache"])
        self.assertEqual((repo / "state/cache").read_text(), "private")
        self.assertFalse((repo / "file").is_symlink())
        self.assertFalse((repo / "other").exists())
        self.snapshot("remove", repo)
        self.assertEqual(cache.read_text(), "private")

    def test_configured_link_blocked_by_change(self):
        outside = self.root / "outside"
        outside.mkdir()
        (self.source / "one").symlink_to(outside)
        (self.source / "two").symlink_to(".git")
        (self.source / "three").write_text("tracked")
        self.git("add", ".")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "block")
        for name in ("one", "two", "three"):
            (self.source / name).unlink()
            (self.source / name / "sub").mkdir(parents=True)
            (self.source / name / "sub/cache").touch()
            self.git("config", "--local", "--add", "review.link", name + "/sub/cache")
        result = self.snapshot("create", self.source, "--rev", "HEAD")
        repo = Path(result.stdout.splitlines()[0][6:])
        self.addCleanup(self.snapshot, "remove", repo)
        self.assertNotIn("linked:", result.stdout)
        self.assertEqual(os.listdir(outside), [])
        self.assertFalse((repo / ".git/sub").exists())

    def test_configured_link_outside_checkout(self):
        (self.root / "shared").touch()
        for path in ("../shared", str(self.root / "shared")):
            self.git("config", "--local", "review.link", path)
            result = self.snapshot("create", self.source, success=False)
            self.assertIn("must be relative", result.stderr)

    def test_nested_worktree(self):
        self.git("worktree", "add", "-q", "--detach", "nested", "HEAD")
        nested = self.source / "nested"
        (nested / ".gitignore").write_text("ignored\n")
        (nested / "ignored").touch()
        result = self.snapshot("create", self.source)
        repo = Path(result.stdout.splitlines()[0][6:])
        self.addCleanup(self.snapshot, "remove", repo)
        self.assertFalse((repo / "nested").exists())
        self.assertIn("nested", result.stderr)

    def test_overlapping_nested_worktree(self):
        self.git("worktree", "add", "-q", "--detach", "nested", "HEAD")
        nested = self.source / "nested"
        self.git("update-index", "--add", "--cacheinfo", "100644",
                 subprocess.check_output(["git", "rev-parse", "HEAD:file"], cwd=self.source, env=self.env,
                                         text=True).strip(), "nested/file")
        (self.source / ".git/info/exclude").write_text("/private\n")
        (nested / "private").touch()
        self.git("-C", "nested", "check-ignore", "-q", "private")
        repo = self.create()
        self.assertFalse((repo / "nested/private").exists())
        self.assertEqual((repo / "nested/file").read_text(), "tracked")

    def test_external_hardlink(self):
        outside = self.root / "cache"
        outside.touch(mode=0o444)
        repo = Path(self.snapshot("create", self.source).stdout.splitlines()[0][6:])
        os.link(outside, repo / "cache")
        self.snapshot("remove", repo)
        self.assertEqual(outside.stat().st_mode & 0o777, 0o444)

    def test_case_rename(self):
        self.git("mv", "file", "FILE")
        names = os.listdir(self.create())
        self.assertIn("FILE", names)
        self.assertNotIn("file", names)

    def test_case_rename_replacing_link(self):
        (self.source / "dest").mkdir()
        self.git("mv", "file", "dest/file")
        (self.source / "z").symlink_to("dest")
        self.git("add", "z")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "link")
        self.git("rm", "-q", "z")
        (self.source / "Z").mkdir()
        (self.source / "Z/file").write_text("new")
        self.git("add", "Z/file")
        repo = self.create()
        self.assertEqual((repo / "dest/file").read_text(), "tracked")
        self.assertEqual((repo / "Z/file").read_text(), "new")

    def test_git_pathnames(self):
        for name in ("HEAD", "a\rb"):
            (self.source / name).write_text("new")
        repo = self.create()
        for name in ("HEAD", "a\rb"):
            self.assertEqual((repo / name).read_text(), "new")

    def test_rollback_retry(self):
        (self.source / "mise.toml").touch()
        (self.source / "sub").mkdir()
        (self.source / "sub/mise.toml").touch()
        self.mise.write_text("""#!/bin/sh
case "$*" in
  -C*) echo "$2: trusted" ;;
  *--untrust*) echo "$4" >> "$HOME/released"; test -e "$HOME/retry" || { echo revoke-failed >&2; exit 1; } ;;
  */sub) echo trust-failed >&2; exit 1 ;;
esac
""")
        result = self.snapshot("create", self.source, success=False)
        self.assertIn("trust-failed", result.stderr)
        self.assertIn("revoke-failed", result.stderr)
        roots = (self.root / "released").read_text().splitlines()
        self.assertEqual(len(roots), 2)
        self.assertIn(roots[0], result.stderr)
        (self.root / "retry").touch()
        self.snapshot("remove", roots[0])
        self.assertFalse(Path(roots[0]).parent.exists())
