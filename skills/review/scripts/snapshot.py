#!/usr/bin/env python3
"""Create, compare or remove snapshots for the review skill.

Usage:
  snapshot.py create CHECKOUT [--rev REV | --pr URL]
  snapshot.py compare FIRST SECOND
  snapshot.py remove PATH

create clones CHECKOUT with `git clone --shared` into a new temporary directory and
checks out the change: HEAD plus the checkout's uncommitted and nonignored untracked files except nested repositories, REV,
or the head of the PR at URL. In CHECKOUT it runs only `git rev-parse`, `git diff-index`,
`git ls-files`, `git config --list` and `mise trust --show`, which leave its index alone. It prints
`repo:`, `head:` and, for a PR, `base:` lines.

Ignored files stay behind, except those named by `review.link` in CHECKOUT's local git config, which
a change under review can't set. create links each one unless the change has something in its place,
and prints a `linked:` line for it. Add one with `git config --local --add review.link PATH`, relative to
the top of the checkout.

mise doesn't carry a checkout's trust over to a clone. create trusts each folder in the
snapshot that holds mise config when the checkout trusts the same folder and every file mise
reads anywhere in the snapshot matches the checkout's working tree byte for byte, with no
miserc file or link among them. It marks every other such folder ignored, so even `mise exec`
and `mise run`, which trust config on their own, skip it, and prints an `untrusted:` line for
it: the snapshot's mise config differs from the checkout's working tree, or the checkout
doesn't trust that folder. Trusted config can still run files the change edits, such as an
`env._.source` script or a `mise.lock` download.

compare takes two printed repo paths. It checks HEAD and the PR base. For uncommitted
work it also compares tracked and nonignored untracked paths, including permissions,
file bytes and link targets. It exits nonzero on differences or errors.

remove deletes a snapshot given its repo path or that path's parent, and refuses any
directory that create didn't make. It first clears the trust and ignore marks create set.
"""
import argparse
import collections
import filecmp
import fnmatch
import json
import os
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

PREFIX = "review-snapshot-"
MARKER = ".review-snapshot"
# Lowercased names of the files mise reads at a config root: config, local and per-env files, and miserc files.
MISE_NAMES = (".miserc*.toml", ".mise.*toml", ".tool-versions", "mise.*toml")
# Folders mise reads every config and conf.d file from; .config/ also holds mise.toml and miserc.toml variants.
MISE_DIRS = ((".config", "mise"), (".mise",), ("mise",))
MISE_CONFIG_NAMES = ("mise.*toml", "miserc*.toml")
MISE_PREFIXES = (".config", ".mise", ".tool-versions", "mise")

class Failure(Exception):
    pass


def run(*args, name=None):
    result = subprocess.run(args, capture_output=True)
    if result.returncode:
        detail = (result.stderr.strip() or result.stdout.strip()).decode("utf-8", "surrogateescape")
        raise Failure(f"{name or ' '.join(args[:2])}: {detail}")
    return result.stdout.decode("utf-8", "surrogateescape")


def git(repo, *args):
    return run("git", "-C", repo, *args, name=f"git {args[0]} in {repo}")


def commit(repo, rev):
    return git(repo, "rev-parse", "--verify", "--end-of-options", f"{rev}^{{commit}}").strip()


def mise_roots(directory):
    # `mise trust --show` prints "<root>: trusted" or "<root>: untrusted" for directory and its parents.
    roots = {}
    for line in run("mise", "-C", directory, "trust", "--show").splitlines():
        root, sep, status = line.rpartition(": ")
        if sep and status in ("trusted", "untrusted"):
            roots[os.path.normcase(os.path.realpath(os.path.expanduser(root)))] = status == "trusted"
    return roots


def fold(name):
    # macOS and Windows open a file whatever the case of its name, and so does mise. APFS folds case (so "ſ" is "s"),
    # and NTFS compares uppercased names (so "ı" is "I"); folding both ways matches either.
    return name.upper().casefold()


def mise_file(parts):
    """Whether a path's folded parts, relative to a config root, name a file or folder mise reads there."""
    if len(parts) == 1:
        return parts[0] in (".config", ".mise", "mise") or any(fnmatch.fnmatchcase(parts[0], name) for name in MISE_NAMES)
    if len(parts) == 2 and parts[0] == ".config":
        return any(fnmatch.fnmatchcase(parts[1], name) for name in MISE_CONFIG_NAMES)
    return any(tuple(parts[:len(folder)]) == folder and len(parts) > len(folder) for folder in MISE_DIRS)


def mise_entries(repo):
    """Map each config root in the snapshot, relative to it, to the mise files and links under that root."""
    roots = collections.defaultdict(list)
    for folder, dirs, files in os.walk(repo):
        dirs[:] = [name for name in dirs if name != ".git"]
        # os.walk doesn't descend into a linked folder, so check it as an entry.
        for name in files + [name for name in dirs if is_link(os.path.join(folder, name))]:
            parts = os.path.relpath(os.path.join(folder, name), repo).split(os.sep)
            folded = [fold(part) for part in parts]
            for depth in range(len(parts)):
                if folded[depth].startswith(MISE_PREFIXES) and mise_file(folded[depth:]):
                    roots[os.path.join(*parts[:depth]) if depth else ""].append(os.path.join(*parts))
    return roots


def same_regular_file(a, b):
    if is_link(a) or is_link(b) or not os.path.isfile(a) or not os.path.isfile(b):
        return False
    with open(a, "rb") as left, open(b, "rb") as right:
        return left.read() == right.read()


def trust_mise(checkout, repo, marker):
    # A miserc file can point mise at any file name and applies below its folder, and a link can point at any file,
    # so trust nothing when either appears or any mise file differs from the checkout's working tree.
    if not shutil.which("mise"):
        return []
    roots = mise_entries(repo)
    paths = [path for entries in roots.values() for path in entries]
    unchanged = all("miserc" not in fold(path) and same_regular_file(os.path.join(repo, path), os.path.join(checkout, path))
                    for path in paths)
    untrusted = []
    for root in sorted(roots):
        target = os.path.realpath(os.path.join(repo, root))
        source = os.path.realpath(os.path.join(checkout, root))
        # Record the root before marking it, so remove clears the mark even if create is killed in between.
        with open(marker, "a", encoding="utf-8", errors="surrogateescape") as file:
            file.write(target + "\0")
        if unchanged and os.path.isdir(source) and mise_roots(source).get(os.path.normcase(source), False):
            run("mise", "trust", "--", target)
        else:
            run("mise", "trust", "--ignore", "--", target)
            untrusted.append(target)
    return untrusted


def release_mise(snapshot):
    # Clear create's trust and ignore marks; --untrust clears both. A check can replace a root with a file, or with a
    # link mise would follow out of the snapshot, so delete the repo first and untrust fresh empty folders at each root.
    repo = os.path.join(snapshot, "repo")
    with open(os.path.join(snapshot, MARKER), newline="", encoding="utf-8", errors="surrogateescape") as file:
        roots = sorted(set(filter(None, file.read().split("\0"))))
    if not roots:
        return
    if not shutil.which("mise"):
        raise Failure(f"mise isn't on PATH, so the trust marks on {', '.join(roots)} can't be cleared")
    # clear unlinks a repo a check replaced with a link or file, rather than following it.
    clear(repo)
    real = os.path.realpath(repo)
    failures = []
    for root in roots:
        if os.path.commonpath([real, root]) == real:
            try:
                os.makedirs(root, exist_ok=True)
                run("mise", "trust", "--untrust", "--", root)
            except (Failure, OSError) as exc:
                failures.append(f"{root}: {exc}")
    if failures:
        raise Failure("\n".join(failures))
    clear(repo)


def is_link(path):
    # os.path.islink misses Windows junctions.
    return os.path.islink(path) or bool(
        os.path.lexists(path) and getattr(os.lstat(path), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def writable(path):
    info = os.lstat(path)
    if stat.S_ISDIR(info.st_mode):
        os.chmod(path, info.st_mode | stat.S_IRWXU)
    elif os.name == "nt" and info.st_nlink == 1:
        os.chmod(path, info.st_mode | stat.S_IWRITE)


def delete(path):
    # rmtree stops at read-only files, such as fetched packs on Windows, and at read-only directories a check left.
    # Make the tree writable first without following links, so nothing outside it changes.
    writable(path)
    for root, dirs, files in os.walk(path):
        dirs[:] = [name for name in dirs if not is_link(os.path.join(root, name))]
        for name in dirs + (files if os.name == "nt" else []):
            if not is_link(os.path.join(root, name)):
                writable(os.path.join(root, name))
    shutil.rmtree(path)


def clear(path):
    if os.path.islink(path) or os.path.isfile(path):
        os.remove(path)
    elif os.path.isdir(path):
        delete(path)


def link_configured(checkout, repo):
    linked = []
    for entry in git(checkout, "config", "--local", "-z", "--list").split("\0"):
        key, _, path = entry.partition("\n")
        if key != "review.link":
            continue
        if Path(path).anchor or ".." in Path(path).parts:
            raise Failure(f"review.link {path}: must be relative to the checkout, without ..")
        source = os.path.join(checkout, path)
        if not os.path.isfile(source):
            continue
        target = os.path.join(repo, path)
        # A link in the change could redirect this one, even into .git, and a file leaves no folder for it.
        parents = [os.path.join(repo, parent) for parent in Path(path).parents]
        if os.path.lexists(target) or any(is_link(parent) or os.path.isfile(parent) for parent in parents):
            continue
        os.makedirs(os.path.dirname(target), exist_ok=True)
        os.symlink(os.path.realpath(source), target)
        linked.append(path)
    return linked


def entry_mode(repo, name):
    # The index can still list descendants of a directory replaced by a link.
    try:
        path = repo
        for part in name.split("/"):
            path = path / part
            info = path.lstat()
            mode = info.st_mode
            if getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                mode = stat.S_IFLNK | stat.S_IMODE(mode)
            if stat.S_ISLNK(mode):
                return mode if path == repo / name else None
        return mode
    except (FileNotFoundError, NotADirectoryError):
        return None


def same_entry(left, right, name):
    mode = entry_mode(left, name)
    if mode != entry_mode(right, name):
        return False
    if mode is None:
        return True
    a, b = left / name, right / name
    if stat.S_ISLNK(mode):
        return os.readlink(a) == os.readlink(b)
    if stat.S_ISREG(mode):
        return filecmp.cmp(a, b, shallow=False)
    if stat.S_ISDIR(mode):
        return True
    raise Failure(f"unsupported file type: {name!r}")


def copy_uncommitted(checkout, repo):
    changed = set(git(checkout, "diff-index", "-z", "--no-renames", "--name-only", "HEAD", "--").split("\0"))
    changed.discard("")
    entries = git(checkout, "ls-files", "-z", "-t", "-co", "--exclude-standard").split("\0")[:-1]
    # Git can report clean files despite permission changes, filters or assume-unchanged.
    source_root, target_root = Path(checkout), Path(repo)
    paths = []
    for entry in entries:
        if entry[0] == "?":
            continue
        path = entry[2:]
        paths.append(path)
        if entry[0] == "S" and entry_mode(source_root, path) is None:
            continue
        if path not in changed and not same_entry(source_root, target_root, path):
            changed.add(path)
    root = os.path.normcase(os.path.realpath(repo))

    def destination(path):
        target = os.path.join(repo, path)
        parent = os.path.normcase(os.path.realpath(os.path.dirname(target)))
        if os.path.commonpath([root, parent]) != root:
            raise Failure(f"{path}: its directory in the snapshot resolves outside it")
        return target

    # Remove old spellings and parent links before handling children on case-insensitive volumes.
    for path in sorted(changed, key=lambda name: name.count("/")):
        target = destination(path)
        if os.path.islink(target) or os.path.isfile(target):
            os.remove(target)
            parent = os.path.dirname(target)
            while parent != repo:
                try:
                    os.rmdir(parent)
                except OSError:
                    break
                parent = os.path.dirname(parent)

    skipped = set()
    for entry in entries:
        path = entry[2:]
        if entry[0] != "?" and path not in changed:
            continue
        relative = Path(path)
        if entry[0] == "?":
            # An outer index tracking siblings can make Git enumerate a nested repo file by file.
            nested = next((parent for parent in relative.parents if parent.parts and
                           os.path.lexists(Path(checkout) / parent / ".git")), None)
            if path.endswith("/") or nested:
                skipped.add(str(nested or relative))
                continue
        if any(is_link(Path(checkout) / parent) for parent in relative.parents):
            continue
        source = os.path.join(checkout, path)
        if not os.path.lexists(source) or (os.path.isdir(source) and not os.path.islink(source)):
            continue
        if entry[0] == "?":
            paths.append(path)
        target = destination(path)
        clear(target)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        if os.path.islink(source):
            os.symlink(os.readlink(source), target, target_is_directory=os.path.isdir(source))
            shutil.copymode(source, target, follow_symlinks=False)
        else:
            shutil.copy2(source, target, follow_symlinks=False)
    for nested in sorted(skipped):
        print(f"unverified: skipped untracked files in nested repository {nested!r}", file=sys.stderr)
    return paths


def create(args):
    checkout = git(os.path.abspath(args.checkout), "rev-parse", "--show-toplevel").removesuffix("\n")
    if args.pr:
        pr = run("gh", "pr", "view", args.pr, "--json", "number,headRefOid,baseRefOid,url", "--jq",
                 '[.number, .headRefOid, .baseRefOid, .url] | @tsv').strip().split("\t")
        number, head, base, url = pr
    else:
        head, base = commit(checkout, args.rev or "HEAD"), None
    tmp = tempfile.mkdtemp(prefix=PREFIX)
    repo, marker = os.path.join(tmp, "repo"), os.path.join(tmp, MARKER)
    try:
        open(marker, "w").close()
        run("git", "clone", "-q", "--shared", "--no-checkout", "--", checkout, repo)
        if args.pr:
            git(repo, "fetch", "-q", "--no-tags", "--", url.rsplit("/pull/", 1)[0],
                f"+refs/pull/{number}/head:refs/review/head", f"+{base}:refs/review/base")
            fetched = commit(repo, "refs/review/head")
            if fetched != head:
                raise Failure(f"fetched head {fetched} is not the PR's headRefOid {head}")
        git(repo, "checkout", "-q", "--detach", head)
        # The clone has HEAD's index and can have different ignore rules from the checkout.
        paths = None if args.rev or args.pr else copy_uncommitted(checkout, repo)
        Path(tmp, "paths.json").write_text(json.dumps(paths), encoding="ascii")
        # Link before trust_mise, which trusts nothing when a mise file is a link.
        linked = link_configured(checkout, repo)
        untrusted = trust_mise(checkout, repo, marker)
    except BaseException:
        try:
            if os.path.isfile(marker):
                release_mise(tmp)
            delete(tmp)
        except (Failure, OSError) as exc:
            print(f"cleanup failed: {exc}\nretry remove: {repo}", file=sys.stderr)
        raise
    print(f"repo: {repo}")
    print(f"head: {head}")
    if base:
        print(f"base: {base}")
    for path in linked:
        print(f"linked: {path}")
    for root in untrusted:
        print(f"untrusted: {root}")


def snapshot_root(path):
    given = os.path.abspath(path)
    if is_link(given):
        sys.exit(f"refusing {given}: it is a symlink")
    snapshot = os.path.dirname(given) if os.path.basename(given) == "repo" else given
    marker = os.path.join(snapshot, MARKER)
    real, temp = os.path.realpath(snapshot), os.path.realpath(tempfile.gettempdir())
    if is_link(snapshot):
        sys.exit(f"refusing {snapshot}: it is a symlink")
    if not os.path.isfile(marker) or is_link(marker):
        sys.exit(f"refusing {snapshot}: it has no {MARKER} marker")
    if os.path.normcase(os.path.dirname(real)) != os.path.normcase(temp):
        sys.exit(f"refusing {snapshot}: it is not directly inside {temp}")
    if not os.path.basename(real).startswith(PREFIX):
        sys.exit(f"refusing {snapshot}: its name doesn't start with {PREFIX}")
    return real


def inventory(path):
    repo = Path(snapshot_root(path)) / "repo"
    if is_link(repo) or is_link(repo / ".git") or not (repo / ".git").is_dir():
        raise Failure(f"expected a snapshot repository at {repo}")
    head = commit(repo, "HEAD")
    base = git(repo, "for-each-ref", "--format=%(objectname)", "refs/review/base").strip()
    manifest = repo.parent / "paths.json"
    if is_link(manifest) or not manifest.is_file():
        raise Failure(f"expected a snapshot inventory at {manifest}")
    paths = json.loads(manifest.read_text(encoding="ascii"))
    if paths is None:
        return repo, head, base, None
    for name in paths:
        path = Path(name)
        if path.anchor or ".." in path.parts:
            raise Failure(f"invalid snapshot path: {name!r}")
    names = git(repo, "ls-files", "-z", "-co", "--exclude-standard").split("\0")[:-1]
    return repo, head, base, set(paths).union(names)


def compare(args):
    left, head, base, before = inventory(args.first)
    right, new_head, new_base, after = inventory(args.second)
    different = False
    for label, a, b in (("head", head, new_head), ("base", base, new_base)):
        if a != b:
            print(f"{label}: {a or 'absent'} -> {b or 'absent'}")
            different = True
    if (before is None) != (after is None):
        raise Failure("cannot compare committed and uncommitted snapshots")
    if before is not None:
        for name in sorted(before | after):
            if name not in before or name not in after or not same_entry(left, right, name):
                print(f"changed: {name!r}")
                different = True
    if different:
        sys.exit(1)


def remove(args):
    real = snapshot_root(args.path)
    release_mise(real)
    # Delete the marker last, so a failed remove can be rerun.
    clear(os.path.join(real, "repo"))
    delete(real)
    print(f"removed: {real}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("create", help="snapshot a change")
    make.add_argument("checkout", help="the user's checkout of the repository")
    source = make.add_mutually_exclusive_group()
    source.add_argument("--rev", help="snapshot this commit instead of the uncommitted change")
    source.add_argument("--pr", metavar="URL", help="snapshot this PR's head and fetch its base")
    make.set_defaults(func=create)
    diff = commands.add_parser("compare", help="report differences between two snapshots")
    diff.add_argument("first")
    diff.add_argument("second")
    diff.set_defaults(func=compare)
    drop = commands.add_parser("remove", help="delete a snapshot")
    drop.add_argument("path", help="the repo path create printed, or its parent")
    drop.set_defaults(func=remove)
    args = parser.parse_args()
    # Git hooks can export absolute paths to the original index and worktree.
    for key in ("GIT_INDEX_FILE", "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY"):
        os.environ.pop(key, None)
    # Turn a harness timeout's SIGTERM into SystemExit, so create deletes its temporary directory.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    try:
        args.func(args)
    except (Failure, OSError) as exc:
        sys.exit(f"error: {exc}")


if __name__ == "__main__":
    main()
