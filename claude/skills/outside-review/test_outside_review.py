import json
import os
import subprocess
from pathlib import Path

import pytest

import outside_review as ov


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


def write(root: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch) -> Path:
    """A private HOME and TMPDIR, so no test reads the real config or leaves files behind."""
    for name in ("home", "tmp"):
        (tmp_path / name).mkdir()
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("TMPDIR", str(tmp_path / "tmp"))
    monkeypatch.setattr(ov.tempfile, "tempdir", None)
    return tmp_path / "home"


class Source:
    def __init__(self, root: Path):
        self.path = root / "source"
        self.path.mkdir()
        git(self.path, "init", "-q", "-b", "main")
        git(self.path, "config", "user.name", "Real Author")
        git(self.path, "config", "user.email", "real@example.invalid")
        git(self.path, "remote", "add", "origin", "https://example.invalid/private-remote.git")

    def commit(self, files: dict[str, str], delete: tuple[str, ...] = ()) -> str:
        write(self.path, files)
        for name in delete:
            (self.path / name).unlink()
        git(self.path, "add", "-A")
        git(self.path, "commit", "-q", "--allow-empty", "-m", "private message")
        return git(self.path, "rev-parse", "HEAD")


@pytest.fixture
def source(tmp_path) -> Source:
    s = Source(tmp_path)
    s.base = s.commit({"app.py": "x = 1\n"})
    s.head = s.commit({"app.py": "x = 2\n"})
    return s


def reviewer(**changes) -> dict:
    return {"command": ["fakecli", "ok", "{prompt}"], "timeout_minutes": 1} | changes


def write_config(home: Path, repo: Path, project: dict | None = None, **reviewer_changes) -> Path:
    path = home / ".config/ai-tools/outside-review.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = {"reviewer": "fake"} | (project or {})
    path.write_text(json.dumps({"reviewers": {"fake": reviewer(**reviewer_changes)}, "projects": {str(repo): entry}}))
    return path


def run_main(source: Source, out: Path, *extra: str, repo: Path | None = None) -> dict:
    args = ["--repo", str(repo or source.path), "--base", source.base, "--head", source.head, "--out", str(out)]
    assert ov.main([*args, *extra]) == 0
    return json.loads((out / "result.json").read_text())


# --- config -----------------------------------------------------------------

def test_missing_config_is_off(source, tmp_path):
    result = run_main(source, tmp_path / "out")
    assert result["status"] == "off"
    assert result["commands_ran"] is None and result["reply_complete"] is None
    assert os.listdir(tmp_path / "out") == ["result.json"]
    assert os.listdir(tmp_path / "tmp") == []


def test_project_without_entry_is_off(source, tmp_path, home):
    write_config(home, tmp_path / "another-project")
    assert run_main(source, tmp_path / "out")["status"] == "off"
    assert os.listdir(tmp_path / "tmp") == []


def test_worktree_matches_its_main_checkout(source, tmp_path, home):
    config = write_config(home, source.path)
    git(source.path, "worktree", "add", "-q", "--detach", str(tmp_path / "wt"))
    project = ov.load_project(config, tmp_path / "wt")
    assert project and project.reviewer.name == "fake"


def test_symlinked_config_path_matches(source, tmp_path, home):
    (tmp_path / "link").symlink_to(source.path)
    assert ov.load_project(write_config(home, tmp_path / "link"), source.path)


@pytest.mark.parametrize("project, changes, key", [
    ({}, {"extra": 1}, "extra"),
    ({"extra": 1}, {}, "extra"),
    ({"exclude": "data/**"}, {}, "exclude"),
    ({"setup": [1]}, {}, "setup"),
    ({"test_notes": 3}, {}, "test_notes"),
    ({"reviewer": "nobody"}, {}, "nobody"),
    ({}, {"command": ["x", "{prompt}", "<gemini model>"]}, "command"),
    ({}, {"command": ["x"]}, "command"),
    ({}, {"command": []}, "command"),
    ({}, {"timeout_minutes": 0}, "timeout_minutes"),
    ({}, {"timeout_minutes": True}, "timeout_minutes"),
    ({}, {"home_files": {"/etc/x": ""}}, "home_files"),
    ({}, {"home_files": {"a/../../x": ""}}, "home_files"),
    ({"ro_binds": ["/"]}, {}, "ro_binds"),
    ({"ro_binds": ["{home}"]}, {}, "ro_binds"),
    ({"ro_binds": ["{home}/.."]}, {}, "ro_binds"),
    ({"ro_binds": ["/does/not/exist"]}, {}, "ro_binds"),
    ({"path": ["bin"]}, {}, "path"),
])
def test_bad_config_did_not_run(source, tmp_path, home, project, changes, key):
    project = json.loads(json.dumps(project).replace("{home}", str(home)))
    write_config(home, source.path, project, **changes)
    result = run_main(source, tmp_path / "out")
    assert result["status"] == "did_not_run"
    assert key in result["reason"]


@pytest.mark.parametrize("text", ["{", "[]", '{"reviewers": {}}', '{"reviewers": [], "projects": {}}'])
def test_malformed_config_did_not_run(source, tmp_path, home, text):
    write_config(home, source.path).write_text(text)
    result = run_main(source, tmp_path / "out")
    assert result["status"] == "did_not_run" and "config" in result["reason"]


def test_nonempty_out_exits_2(source, tmp_path):
    write(tmp_path / "out", {"keep.txt": "mine"})
    with pytest.raises(SystemExit) as stop:
        ov.main(["--repo", str(source.path), "--base", "a", "--head", "b", "--out", str(tmp_path / "out")])
    assert stop.value.code == 2
    assert os.listdir(tmp_path / "out") == ["keep.txt"]


# --- filtered copy ----------------------------------------------------------

def copy_of(source: Source, tmp_path: Path, *patterns: str) -> tuple[Path, ov.Copy]:
    dest = tmp_path / "copy"
    return dest, ov.build_copy(source.path, source.base, source.head, patterns, dest)


def tracked(repo: Path, commit: str) -> set[str]:
    return set(filter(None, git(repo, "ls-tree", "-r", "-z", "--name-only", commit).split("\0")))


def stored(repo: Path) -> bytes:
    """Every object in the repo, reachable or not, plus its plain files."""
    objects = subprocess.run(["git", "-C", str(repo), "cat-file", "--batch-all-objects", "--batch"],
                             check=True, capture_output=True).stdout
    return objects + b"".join(p.read_bytes() for p in repo.rglob("*") if p.is_file() and not p.is_symlink())


def test_copy_has_two_neutral_commits(source, tmp_path):
    dest, _ = copy_of(source, tmp_path)
    assert git(dest, "log", "--format=%s|%an|%ae|%cn").splitlines() == [
        "change|review|review@example.invalid|review", "base|review|review@example.invalid|review"]
    assert git(dest, "diff", "--stat", "HEAD~1..HEAD") and not git(dest, "status", "--porcelain")
    everything = stored(dest)
    for private in (b"Real Author", b"real@example", b"private message", b"private-remote", os.uname().nodename.encode()):
        assert private not in everything


def test_contents_match_the_source(source, tmp_path):
    odd = 'a "b"/é ü.txt'
    write(source.path, {odd: "odd\n", "run.sh": "#!/bin/sh\n", "crlf.txt": "a\r\nb\r\n", "keep.log": "log\n",
                        "hidden.txt": "h\n", ".gitignore": "*.log\n",
                        ".gitattributes": "hidden.txt export-ignore\n*.txt text eol=lf\n"})
    (source.path / "run.sh").chmod(0o755)
    (source.path / "link").symlink_to("app.py")
    git(source.path, "add", "-f", "keep.log")
    source.head = source.commit({})
    dest, _ = copy_of(source, tmp_path)
    assert git(dest, "rev-parse", "HEAD^{tree}") == git(source.path, "rev-parse", "HEAD^{tree}")
    assert os.access(dest / "run.sh", os.X_OK) and os.readlink(dest / "link") == "app.py"
    assert (dest / odd).read_text() == "odd\n"


def test_untracked_and_uncommitted_work_is_not_copied(source, tmp_path):
    write(source.path, {"notes.txt": "UNTRACKED", "app.py": "UNCOMMITTED"})
    dest, _ = copy_of(source, tmp_path)
    assert b"UNTRACKED" not in stored(dest) and b"UNCOMMITTED" not in stored(dest)


def test_exclusions_apply_to_both_commits(source, tmp_path):
    source.base = source.commit({"data/gone.txt": "GONE", "data/moved.txt": "MOVED", "data/old.txt": "OLD"})
    source.head = source.commit({"moved.txt": "now public", "data/new.txt": "NEW", "app.py": "x = 3\n"},
                                delete=("data/gone.txt", "data/moved.txt"))
    dest, copy = copy_of(source, tmp_path, "data/**")
    everything = stored(dest)
    for content in (b"GONE", b"MOVED", b"OLD", b"NEW"):
        assert content not in everything
    assert copy.omitted_changed_files == ["data/gone.txt", "data/moved.txt", "data/new.txt"]


@pytest.mark.parametrize("pattern, dropped", [
    ("*.MD", {"a/notes.md", "docs.md/x"}),
    ("data/", {"data/x/f"}),
    ("./data/**", {"data/x/f"}),
    ("data/x", {"data/x/f"}),
    ("DATA/X/F", {"data/x/f"}),
    ("app/[id]/page.tsx", {"app/[id]/page.tsx", "app/i/page.tsx"}),
    ("[id]", {"app/[id]/page.tsx", "app/i/page.tsx"}),
])
def test_exclude_patterns(source, tmp_path, pattern, dropped):
    files = {"a/notes.md", "docs.md/x", "data/x/f", "app/[id]/page.tsx", "app/i/page.tsx"}
    source.head = source.commit(dict.fromkeys(files, "text\n"))
    dest, copy = copy_of(source, tmp_path, pattern)
    assert tracked(dest, "HEAD") == {"app.py"} | files - dropped
    assert copy.unmatched_excludes == []


def test_default_excludes_always_apply(source, tmp_path):
    source.head = source.commit(dict.fromkeys(
        (".env", "a/.env.local", "a/.env.d/x", "a/DATA.CSV", "t.tfvars", "k.pem", "k.key", "d.parquet", "d.jsonl"), "x"))
    source.head = source.commit({"app.py": "x = 4\n"})
    dest, copy = copy_of(source, tmp_path)
    assert tracked(dest, "HEAD") == {"app.py"} and len(copy.omitted_changed_files) == 9


@pytest.mark.parametrize("pattern", ["/abs", "../x", "a/../b", ":x", ":(top)x", "", "/", "./"])
def test_unsafe_pattern_did_not_run(source, tmp_path, pattern):
    with pytest.raises(ov.DidNotRun, match="exclude"):
        copy_of(source, tmp_path, pattern)


def test_unmatched_patterns_are_reported(source, tmp_path):
    _, copy = copy_of(source, tmp_path, "app.p", "nothing/**", "*.md")
    assert copy.unmatched_excludes == ["app.p", "nothing/**", "*.md"]


def test_all_changes_omitted_did_not_run(source, tmp_path):
    with pytest.raises(ov.DidNotRun, match="left out"):
        copy_of(source, tmp_path, "app.py")


def test_unknown_commit_did_not_run(source, tmp_path):
    source.base = "--output=x"
    with pytest.raises(ov.DidNotRun, match="commit"):
        copy_of(source, tmp_path)


def test_changed_submodule_is_reported(source, tmp_path):
    git(source.path, "update-index", "--add", "--cacheinfo", f"160000,{source.base},vendored")
    git(source.path, "commit", "-q", "-m", "submodule")
    source.head = git(source.path, "rev-parse", "HEAD")
    dest, copy = copy_of(source, tmp_path)
    assert copy.omitted_changed_files == ["vendored"] and tracked(dest, "HEAD") == {"app.py"}


TOKENS = {  # joined here so this file holds no token itself
    "private key": "-----BEGIN RSA " + "PRIVATE KEY-----",
    "AWS": "AKIA" + "Q7RSTUVWXYZ23456",
    "GitHub": "ghp_" + "a1B2" * 9,
    "GitHub fine-grained": "github_pat_" + "a1B2" * 12,
    "GitLab": "glpat-" + "a1B2" * 5,
    "Slack": "xoxb-" + "1234567890-abcdef",
    "npm": "npm_" + "a1B2" * 9,
    "Stripe": "sk_live_" + "a1B2" * 6,
    "Google": "AIza" + "a1B2c" * 7,
    "Anthropic": "sk-ant-" + "a1B2" * 6,
    "OpenAI": "sk-proj-" + "a1B2" * 6,
}


@pytest.mark.parametrize("kind", TOKENS)
def test_find_secret(kind):
    assert ov.find_secret(f"key = '{TOKENS[kind]}'\n".encode())


@pytest.mark.parametrize("text", ["AKIA" + "IOSFODNN7EXAMPLE", "sk-learn", "task-anthropic", "-----BEGIN CERTIFICATE-----"])
def test_find_secret_allows_lookalikes(text):
    assert ov.find_secret(text.encode()) is None


@pytest.mark.parametrize("where", ["base", "head"])
def test_secret_in_either_commit_stops(source, tmp_path, where):
    token = TOKENS["GitHub"]
    source.base = source.commit({"conf.py": token if where == "base" else "clean"})
    source.head = source.commit({"conf.py": token if where == "head" else "clean"})
    with pytest.raises(ov.DidNotRun) as stop:
        copy_of(source, tmp_path)
    assert "conf.py" in str(stop.value) and token not in str(stop.value)


def test_user_git_config_is_ignored(source, tmp_path, home):
    hooks, template = tmp_path / "hooks", tmp_path / "template"
    write(hooks, {"post-checkout": f"#!/bin/sh\ntouch {tmp_path}/hook-ran\n"})
    (hooks / "post-checkout").chmod(0o755)
    write(template, {"from-template": "x"})
    (home / ".gitconfig").write_text(f"[core]\n hooksPath = {hooks}\n[init]\n templateDir = {template}\n")
    dest, _ = copy_of(source, tmp_path)
    assert not (tmp_path / "hook-ran").exists() and not (dest / ".git/from-template").exists()
