#!/usr/bin/env python3
"""Send a filtered copy of a change to an outside AI CLI in a sandbox, and report whether it really ran.

Nothing is copied, started or sent unless the project has an entry in the user's config file.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path

DEFAULT_CONFIG = "~/.config/ai-tools/outside-review.json"


class DidNotRun(Exception):
    """The review can't go ahead. The message is the reason shown to the user."""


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
    r = subprocess.run(["git", "-C", str(repo), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                       capture_output=True, text=True)
    if r.returncode:
        raise DidNotRun(f"not a git repository: {repo}")
    return Path(r.stdout.rstrip("\n")).resolve().parent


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
