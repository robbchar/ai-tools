#!/usr/bin/env python3
"""Send a filtered copy of a change to an outside AI CLI in a sandbox, and report whether it really ran.

Nothing is copied, started or sent unless the project has an entry in the user's config file.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path

DEFAULT_CONFIG = "~/.config/ai-tools/outside-review.json"
DEFAULT_EXCLUDES = (".env*", "*.tfvars", "*.pem", "*.key", "*.parquet", "*.csv", "*.jsonl")
SECRETS = {
    "a private key": rb"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY",
    "an AWS access key": rb"\b(?:AKIA|ASIA)(?!IOSFODNN7EXAMPLE)[A-Z0-9]{16}\b",
    "a GitHub token": rb"\b(?:gh[pousr]_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{40})",
    "a GitLab token": rb"\bglpat-[\w-]{20}",
    "a Slack token": rb"\bxox[abeoprs]-[\w-]{10}",
    "an npm token": rb"\bnpm_[A-Za-z0-9]{36}",
    "a Stripe live key": rb"\b[rs]k_live_[A-Za-z0-9]{20}",
    "a Google API key": rb"\bAIza[\w-]{35}",
    "an Anthropic key": rb"\bsk-ant-[\w-]{20}",
    "an OpenAI key": rb"\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]*[A-Za-z0-9]{20}",
}


class DidNotRun(Exception):
    """The review can't go ahead. The message is the reason shown to the user."""


def git_env() -> dict[str, str]:
    """The environment without the user's git config, or the GIT_* variables a hook sets."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    who = {f"GIT_{role}_{key}": value for role in ("AUTHOR", "COMMITTER")
           for key, value in (("NAME", "review"), ("EMAIL", "review@example.invalid"), ("DATE", "946684800 +0000"))}
    return env | who | {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


def git(repo: Path, *args: str) -> bytes:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, env=git_env())
    if r.returncode:
        raise DidNotRun(f"git {args[0]} failed in {repo}: {r.stderr.decode(errors='replace').strip()}")
    return r.stdout


# --- config -----------------------------------------------------------------

@dataclass(frozen=True)
class Reviewer:
    name: str
    command: tuple[str, ...]
    timeout_minutes: float
    home_files: dict[str, str]
    dbus_talk: tuple[str, ...]
    pass_env: tuple[str, ...]
    ro_binds: tuple[str, ...]
    path: tuple[str, ...]


@dataclass(frozen=True)
class Project:
    reviewer: Reviewer
    exclude: tuple[str, ...]
    setup: tuple[str, ...]
    test_notes: str
    ro_binds: tuple[str, ...]
    path: tuple[str, ...]


class Section:
    """One JSON object from the config. Every read is type-checked, and leftover keys are errors."""

    def __init__(self, value: object, where: str):
        if not isinstance(value, dict):
            raise DidNotRun(f"config: {where} must be an object")
        self.values, self.where = dict(value), where

    def take(self, key: str, default: object = None) -> object:
        if key not in self.values and default is None:
            raise DidNotRun(f"config: {self.where} needs {key}")
        return self.values.pop(key, default)

    def text(self, key: str, default: str | None = None) -> str:
        value = self.take(key, default)
        if not isinstance(value, str):
            raise DidNotRun(f"config: {key} in {self.where} must be a string")
        return value

    def texts(self, key: str, default: tuple[str, ...] | None = ()) -> tuple[str, ...]:
        value = self.take(key, default)
        if not isinstance(value, list | tuple) or not all(isinstance(v, str) for v in value):
            raise DidNotRun(f"config: {key} in {self.where} must be a list of strings")
        return tuple(value)

    def binds(self) -> tuple[str, ...]:
        home = Path.home().resolve()
        paths = self.texts("ro_binds")
        for p in paths:
            if not os.path.isabs(p) or not os.path.exists(p):
                raise DidNotRun(f"config: ro_binds in {self.where} needs absolute paths that exist, not {p}")
            if home.is_relative_to(Path(p).resolve()):
                raise DidNotRun(f"config: ro_binds in {self.where} would expose the home folder: {p}")
        return paths

    def path_entries(self) -> tuple[str, ...]:
        paths = self.texts("path")
        if not all(os.path.isabs(p) for p in paths):
            raise DidNotRun(f"config: path in {self.where} needs absolute paths")
        return paths

    def done(self) -> None:
        if self.values:
            raise DidNotRun(f"config: unknown key in {self.where}: {', '.join(sorted(self.values))}")


def parse_reviewer(name: str, value: object) -> Reviewer:
    s = Section(value, f"reviewer {name}")
    command = s.texts("command", None)
    if not any("{prompt}" in arg for arg in command):
        raise DidNotRun(f"config: command in {s.where} needs {{prompt}}")
    if any(arg.startswith("<") and arg.endswith(">") for arg in command):
        raise DidNotRun(f"config: command in {s.where} still has a <placeholder>")
    timeout = s.take("timeout_minutes")
    if isinstance(timeout, bool) or not isinstance(timeout, int | float) or timeout <= 0:
        raise DidNotRun(f"config: timeout_minutes in {s.where} must be a positive number")
    files = Section(s.take("home_files", {}), f"home_files in {s.where}")
    home_files = {key: files.text(key) for key in list(files.values)}
    if any(os.path.isabs(p) or ".." in Path(p).parts for p in home_files):
        raise DidNotRun(f"config: home_files in {s.where} needs paths inside the home folder")
    reviewer = Reviewer(name, command, timeout, home_files, s.texts("dbus_talk"), s.texts("pass_env"),
                        s.binds(), s.path_entries())
    s.done()
    return reviewer


def main_checkout(repo: Path) -> Path:
    """The main checkout's folder, the same for every worktree of a repo."""
    common = git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir")
    return Path(os.fsdecode(common.rstrip(b"\n"))).resolve().parent


def load_project(config: Path, repo: Path) -> Project | None:
    """The repo's entry, or None when the user hasn't enabled it."""
    checkout = main_checkout(repo)
    try:
        raw: object = json.loads(config.read_text())
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        raise DidNotRun(f"config: can't read {config}: {e}") from e
    top = Section(raw, "the file")
    reviewers = Section(top.take("reviewers"), "reviewers").values
    projects = Section(top.take("projects"), "projects").values
    top.done()
    entry = next((v for k, v in projects.items() if Path(k).expanduser().resolve() == checkout), None)
    if entry is None:
        return None
    s = Section(entry, "the project's entry")
    name = s.text("reviewer")
    if name not in reviewers:
        raise DidNotRun(f"config: no reviewer named {name}")
    project = Project(parse_reviewer(name, reviewers[name]), s.texts("exclude"), s.texts("setup"),
                      s.text("test_notes", ""), s.binds(), s.path_entries())
    s.done()
    return project


# --- filtered copy ----------------------------------------------------------

@dataclass(frozen=True)
class Copy:
    omitted_changed_files: list[str]
    unmatched_excludes: list[str]


Tree = dict[str, tuple[str, str]]  # path -> (mode, object id)


def pathspecs(pattern: str) -> list[str]:
    """Git glob pathspecs for one exclusion. Brackets match both as a glob and literally."""
    p = pattern.removeprefix("./").rstrip("/")
    if not p or p.startswith(("/", ":")) or ".." in p.split("/"):
        raise DidNotRun(f"exclude pattern must be a name or a path inside the repo: {pattern!r}")
    if "/" not in p:
        p = f"**/{p}"
    literal = re.sub(r"[\[\]]", r"\\\g<0>", p)
    return [f"{form}{rest}" for form in dict.fromkeys((p, literal)) for rest in ("", "/**")]


def tree(repo: Path, commit: str, *specs: str) -> Tree:
    empty = git(repo, "hash-object", "-t", "tree", os.devnull).decode().strip()
    raw = git(repo, "diff-tree", "-r", "--raw", "-z", "--no-renames", "--no-abbrev", empty, commit, "--", *specs)
    fields = os.fsdecode(raw).split("\0")[:-1]
    return {path: (meta.split()[1], meta.split()[3]) for meta, path in zip(fields[::2], fields[1::2])}


def resolve_commit(repo: Path, name: str) -> str:
    try:
        return git(repo, "rev-parse", "--verify", "--end-of-options", f"{name}^{{commit}}").decode().strip()
    except DidNotRun as e:
        raise DidNotRun(f"no such commit: {name}") from e


def find_secret(data: bytes) -> str | None:
    """The kind of secret in the data. Never the match itself."""
    return next((kind for kind, pattern in SECRETS.items() if re.search(pattern, data)), None)


def build_copy(repo: Path, base: str, head: str, patterns: Sequence[str], dest: Path) -> Copy:
    """A fresh repo at dest with two commits, base and change, holding only what may be sent."""
    specs = {p: pathspecs(p) for p in (*DEFAULT_EXCLUDES, *patterns)}
    commits = [resolve_commit(repo, c) for c in (base, head)]
    everything = [tree(repo, c) for c in commits]
    excluded = [f":(exclude,glob,icase){s}" for group in specs.values() for s in group]
    kept = [{path: entry for path, entry in tree(repo, c, ".", *excluded).items() if entry[0] != "160000"}
            for c in commits]
    before, after = everything
    changed = {path for path in before.keys() | after.keys() if before.get(path) != after.get(path)}
    omitted = sorted(changed - kept[0].keys() - kept[1].keys())
    if kept[0] == kept[1]:
        raise DidNotRun("every changed file was left out" if omitted else "the commits have the same files")
    unmatched = [p for p in patterns
                 if not any(tree(repo, c, *(f":(glob,icase){s}" for s in specs[p])) for c in commits)]
    dest.mkdir(parents=True)
    git(dest, "init", "-q", "--template=", "-b", "main")
    git(dest, "config", "user.name", "review")
    git(dest, "config", "user.email", "review@example.invalid")
    import_commits(repo, dest, kept)
    git(dest, "checkout", "-q", "-f", "main")
    return Copy(omitted, unmatched)


def import_commits(repo: Path, dest: Path, trees: Sequence[Tree]) -> None:
    """Copy blobs byte for byte with fast-import, so attributes and ignore rules can't change or drop any."""
    paths = {oid: path for files in trees for path, (_, oid) in files.items()}
    marks = {oid: f":{n}".encode() for n, oid in enumerate(paths, 1)}
    with (tempfile.TemporaryFile() as errors,
          subprocess.Popen(["git", "-C", str(repo), "cat-file", "--batch"], env=git_env(),
                           stdin=subprocess.PIPE, stdout=subprocess.PIPE) as source,
          subprocess.Popen(["git", "-C", str(dest), "fast-import", "--quiet"], env=git_env(),
                           stdin=subprocess.PIPE, stderr=errors) as target):
        for oid, path in paths.items():
            source.stdin.write(f"{oid}\n".encode())
            source.stdin.flush()
            header = source.stdout.readline().split()
            if header[1:2] != [b"blob"]:
                raise DidNotRun(f"git can't read {path}")
            data = source.stdout.read(int(header[2]))
            source.stdout.read(1)
            if kind := find_secret(data):
                raise DidNotRun(f"{path} looks like it holds {kind}; exclude it or don't send this change")
            target.stdin.write(b"blob\nmark %s\ndata %d\n%s\n" % (marks[oid], len(data), data))
        for message, files in zip((b"base", b"change"), trees):
            target.stdin.write(b"commit refs/heads/main\ncommitter review <review@example.invalid> 946684800 +0000\n"
                               b"data %d\n%s\ndeleteall\n" % (len(message), message))
            for path, (mode, oid) in files.items():
                quoted = os.fsencode(path).replace(b"\\", b"\\\\").replace(b'"', b'\\"').replace(b"\n", b"\\n")
                target.stdin.write(b'M %s %s "%s"\n' % (mode.encode(), marks[oid], quoted))
        target.stdin.close()
        if target.wait():
            raise DidNotRun("git fast-import failed")


# --- result -----------------------------------------------------------------

@dataclass
class Result:
    base: str
    head: str
    scratch: str
    status: str = "did_not_run"  # ran | incomplete | did_not_run | off
    reason: str = ""
    reviewer: str | None = None
    commands_ran: bool | None = None
    reply_complete: bool | None = None
    setup: str = "none"  # ok | failed | none
    omitted_changed_files: list[str] = field(default_factory=list)
    unmatched_excludes: list[str] = field(default_factory=list)

    def write(self, out: Path) -> None:
        (out / "result.json").write_text(json.dumps(asdict(self), indent=2) + "\n")


def main(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--base", required=True, help="commit the change starts from (the merge base)")
    parser.add_argument("--head", required=True)
    parser.add_argument("--out", type=Path, required=True, help="a new or empty folder for the results")
    parser.add_argument("--exclude", action="append", default=[], metavar="PATTERN", help="never send these files")
    parser.add_argument("--config", type=Path, default=Path(DEFAULT_CONFIG).expanduser())
    args = parser.parse_args(argv)
    out: Path = args.out.absolute()
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        parser.error(f"--out must be a new or empty folder: {out}")
    out.mkdir(parents=True, exist_ok=True)
    result = Result(args.base, args.head, str(out / "scratch"))
    try:
        project = load_project(args.config, args.repo)
        if project is None:
            result.status, result.reason = "off", "off for this project"
        else:
            result.reviewer = project.reviewer.name
    except DidNotRun as e:
        result.reason = str(e)
    result.write(out)
    print(f"{result.status}: {result.reason}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
