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
