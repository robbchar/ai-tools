import json
import os
import pwd
import re
import shutil
import signal
import subprocess
import sys
import time
import zlib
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


def test_project_listed_under_two_paths_did_not_run(source, tmp_path, home):
    (tmp_path / "link").symlink_to(source.path)
    config = write_config(home, source.path)
    raw = json.loads(config.read_text())
    raw["projects"][str(tmp_path / "link")] = {"reviewer": "fake", "exclude": ["private/**"]}
    config.write_text(json.dumps(raw))
    result = run_main(source, tmp_path / "out")
    assert result["status"] == "did_not_run"
    assert str(source.path) in result["reason"] and str(tmp_path / "link") in result["reason"]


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
    ({}, {"home_files": {".": ""}}, "directory"),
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


def test_duplicate_config_key_did_not_run(source, tmp_path, home):
    config = write_config(home, source.path, {"exclude": ["private/**"]})
    config.write_text(config.read_text().replace('"exclude"', '"exclude": [], "exclude"'))
    result = run_main(source, tmp_path / "out")
    assert result["status"] == "did_not_run" and "exclude" in result["reason"] and "twice" in result["reason"]


def test_relative_project_path_did_not_run(source, tmp_path, home, monkeypatch):
    monkeypatch.chdir(source.path)
    write_config(home, Path("."))
    result = run_main(source, tmp_path / "out")
    assert result["status"] == "did_not_run" and "absolute" in result["reason"]


def test_bare_repo_is_its_own_project(source, tmp_path):
    git(tmp_path, "clone", "-q", "--bare", str(source.path), str(tmp_path / "bare.git"))
    assert ov.main_checkout(tmp_path / "bare.git") == tmp_path / "bare.git"


def test_example_config_is_valid_once_filled_in(source, tmp_path):
    example = Path(ov.__file__).with_name("config.example.json").read_text()
    (tmp_path / "node/bin").mkdir(parents=True)
    filled = example.replace("<gemini model>", "some-model").replace("/abs/path/to/node/install", str(tmp_path / "node"))
    config = tmp_path / "config.json"
    config.write_text(filled.replace("/abs/path/to/main/checkout", str(source.path)))
    project = ov.load_project(config, source.path)
    assert project and project.reviewer.command[0] == "agy"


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
    source.base = source.commit({"data/gone.txt": "GONE", "data/moved.txt": "MOVED", "data/old.txt": "OLD",
                                 "public.py": "deleted, but not left out"})
    source.head = source.commit({"moved.txt": "now public", "data/new.txt": "NEW", "app.py": "x = 3\n"},
                                delete=("data/gone.txt", "data/moved.txt", "public.py"))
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
        (".env", "a/.env.local", "a/.env.d/x", "a/prod.env", "a/DATA.CSV", "t.tfvars", "t.tfstate", "t.tfstate.backup",
         "k.pem", "k.key", "k.p12", "k.pfx", "k.jks", "d.parquet", "d.jsonl"), "x"))
    source.head = source.commit({"app.py": "x = 4\n"})
    dest, copy = copy_of(source, tmp_path)
    assert tracked(dest, "HEAD") == {"app.py"} and len(copy.omitted_changed_files) == 15


@pytest.mark.parametrize("pattern", ["/abs", "../x", "a/../b", ":x", ":(top)x", "", "/", "./"])
def test_unsafe_pattern_did_not_run(source, tmp_path, pattern):
    with pytest.raises(ov.DidNotRun, match="exclude"):
        copy_of(source, tmp_path, pattern)


def test_unmatched_patterns_are_reported(source, tmp_path):
    _, copy = copy_of(source, tmp_path, "app.p", "nothing/**", "*.md")
    assert copy.unmatched_excludes == ["app.p", "nothing/**", "*.md"]


def test_submodule_settings_cannot_hide_a_change(source, tmp_path):
    write(source.path, {".gitmodules": '[submodule "v"]\n path = v\n url = ./v\n ignore = all\n'})
    for commit in (source.base, source.head):
        git(source.path, "update-index", "--add", "--cacheinfo", f"160000,{commit},v")
        source.commits = [*getattr(source, "commits", []), git(source.path, "commit-tree", "-m", "x", git(source.path, "write-tree"))]
    source.base, source.head = source.commits
    with pytest.raises(ov.DidNotRun, match="left out"):
        copy_of(source, tmp_path)


def test_file_replaced_by_a_submodule_is_reported(source, tmp_path):
    source.base = source.commit({"lib": "a file"})
    git(source.path, "rm", "-q", "lib")
    git(source.path, "update-index", "--add", "--cacheinfo", f"160000,{source.base},lib")
    git(source.path, "commit", "-q", "-m", "submodule")
    source.head = git(source.path, "rev-parse", "HEAD")
    assert copy_of(source, tmp_path)[1].omitted_changed_files == ["lib"]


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
    "RSA key": ("a private key", "-----BEGIN RSA " + "PRIVATE KEY-----"),
    "PKCS#8 key": ("a private key", "-----BEGIN " + "PRIVATE KEY-----"),
    **{prefix: ("an AWS access key", prefix + "Q7RSTUVWXYZ23456") for prefix in ("AKIA", "ASIA")},
    **{prefix: ("a GitHub token", prefix + "a1B2" * 9) for prefix in ("ghp_", "gho_", "ghu_", "ghs_", "ghr_")},
    "github_pat_": ("a GitHub token", "github_pat_" + "a1B2" * 12),
    "glpat-": ("a GitLab token", "glpat-" + "a1_-" * 5),
    **{f"xox{c}-": ("a Slack token", f"xox{c}-" + "1234567890-abcdef") for c in "abeoprs"},
    "npm_": ("an npm token", "npm_" + "a1B2" * 9),
    **{prefix: ("a Stripe live key", prefix + "a1B2" * 6) for prefix in ("sk_live_", "rk_live_")},
    "AIza": ("a Google API key", "AIza" + "a1B2c" * 7),
    "sk-ant-": ("an Anthropic key", "sk-ant-" + "a1B2" * 6),
    **{prefix: ("an OpenAI key", prefix + "a1B2" * 6) for prefix in ("sk-", "sk-proj-", "sk-svcacct-")},
}


@pytest.mark.parametrize("name", TOKENS)
def test_find_secret(name):
    kind, token = TOKENS[name]
    assert ov.find_secret(f"key = '{token}'\n".encode()) == kind


@pytest.mark.parametrize("before", [r"\n", r"\t", "%3D", r"\u003d", r"\x3d", "A\0"])
def test_find_secret_right_after_an_escape(before):
    missed = [name for name, (kind, token) in TOKENS.items() if ov.find_secret(f"{before}{token}".encode()) != kind]
    assert missed == []


@pytest.mark.parametrize("key", ["_authToken", "_auth", "_password"])
def test_find_secret_in_npmrc(key):
    assert ov.find_secret(f"registry=https://r.example/\n//r.example/npm/:{key}=a1B2c3D4e5F6==\n".encode()) == "an npm login"


@pytest.mark.parametrize("text", [
    "AKIA" + "IOSFODNN7EXAMPLE", "sk-learn", "task-anthropic", "-----BEGIN CERTIFICATE-----",
    "//r.example/:_authToken=${NPM_TOKEN_FOR_CI}", "//r.example/:_authToken=<token>", "self._password = a1B2c3D4e5F6",
    "//r.example/:_authToken=\nregistry=https://r.example/", "//r.example/:_authToken=\r\nregistry=https://r.example/",
])
def test_find_secret_allows_lookalikes(text):
    assert ov.find_secret(text.encode()) is None


def test_find_secret_reads_utf_16_and_stays_fast():
    assert ov.find_secret(TOKENS["ghp_"][1].encode("utf-16"))
    start = time.monotonic()
    assert ov.find_secret(b"sk-" * 40_000) is None and ov.find_secret(b"//a:" * 100_000) is None
    assert time.monotonic() - start < 5


@pytest.mark.parametrize("where", ["base", "head"])
def test_secret_in_either_commit_stops(source, tmp_path, where):
    token = TOKENS["ghp_"][1]
    source.base = source.commit({"conf.py": token if where == "base" else "clean"})
    source.head = source.commit({"conf.py": token if where == "head" else "clean"})
    with pytest.raises(ov.DidNotRun) as stop:
        copy_of(source, tmp_path)
    assert "conf.py" in str(stop.value) and token not in str(stop.value)


def test_user_git_config_is_ignored(source, tmp_path, home, monkeypatch):
    hooks, template = tmp_path / "hooks", tmp_path / "template"
    write(hooks, {"post-checkout": f"#!/bin/sh\ntouch {tmp_path}/hook-ran\n"})
    (hooks / "post-checkout").chmod(0o755)
    write(template, {"from-template": "x"})
    (home / ".gitconfig").write_text(f"[core]\n hooksPath = {hooks}\n[init]\n templateDir = {template}\n")
    write(home, {".config/git/attributes": "*.py text eol=crlf\n"})
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))
    monkeypatch.setenv("GIT_DIR", "/nonexistent")
    dest, _ = copy_of(source, tmp_path)
    assert (dest / "app.py").read_bytes() == b"x = 2\n"
    monkeypatch.delenv("GIT_DIR")
    assert not (tmp_path / "hook-ran").exists() and not (dest / ".git/from-template").exists()


# --- sandbox, run and status ------------------------------------------------

def sandbox_works() -> bool:
    try:
        return subprocess.run(["bwrap", "--unshare-all", "--ro-bind", "/", "/", "true"], capture_output=True).returncode == 0
    except FileNotFoundError:
        return False


needs_sandbox = pytest.mark.skipif(not sandbox_works(), reason="bwrap can't run here")

# Runs inside the sandbox in place of a vendor's CLI: fakecli <behavior> <prompt>
FAKE_CLI = r"""#!/bin/sh
printf %s "$2" > /review/scratch/prompt.txt
prove() { sh -c "$(printf %s "$2" | grep -o 'sha256sum [^`]*')"; }
finding='P1 app.py:1 is wrong'
case $1 in
  ok) prove "$@"; printf '%s\n\n**END OF REVIEW**\n' "$finding" ;;
  denied) printf 'No findings.\nEND OF REVIEW\n' ;;
  wrong-hash) echo 0000 > /review/scratch/.probe.sha256; printf '%s\nEND OF REVIEW\n' "$finding" ;;
  linked-hash) prove "$@"; mv /review/scratch/.probe.sha256 /review/scratch/real
               ln -s real /review/scratch/.probe.sha256; printf '%s\nEND OF REVIEW\n' "$finding" ;;
  fifo-hash) mkfifo /review/scratch/.probe.sha256; printf '%s\nEND OF REVIEW\n' "$finding" ;;
  cut-off) prove "$@"; echo "$finding, END OF REVIEW is not the last line"; echo 'P2 app' ;;
  empty) prove "$@"; echo 'some detail' >&2; exit 3 ;;
  error) echo 'Error: quota exceeded' ;;
  failed) echo 'Error: not logged in'; exit 41 ;;
  cut-off-failed) prove "$@"; echo "$finding"; exit 41 ;;
  ok-failed) prove "$@"; printf '%s\nEND OF REVIEW\n' "$finding"; exit 41 ;;
  denied-failed) printf '%s\nEND OF REVIEW\n' "$finding"; exit 41 ;;
  partial-hang) prove "$@"; echo "$finding"; sleep NAP ;;
  done-hang) prove "$@"; printf '%s\nEND OF REVIEW\n' "$finding"; sleep NAP ;;
  use-git) prove "$@"; git -C /review/repo status >/dev/null; git -C /review/repo log --format=%s
           for d in /review/repo/*/ /review/scratch; do git -C "$d" status >/dev/null 2>&1; done; echo 'END OF REVIEW' ;;
  task) prove "$@"; sh -c "$TASK" 2>&1; echo 'END OF REVIEW' ;;
  hang) touch /review/scratch/started; mkdir -p ~/cache/ro; touch ~/cache/ro/f; chmod 555 ~/cache/ro
        (sleep NAP &); sleep NAP ;;
  leak) prove "$@"; env > /review/scratch/F1.txt; echo "key $API_KEY, $API_KEY_2"; echo "key $API_KEY" >&2; echo 'END OF REVIEW' ;;
  look) prove "$@"
        { env; cat /etc/passwd /etc/group /etc/hosts /proc/sys/kernel/hostname; } > /review/scratch/identity
        cat /proc/1/cmdline /proc/self/mountinfo > /review/scratch/proc
        { readlink /proc/self/fd/0; cut -d' ' -f6 /proc/self/stat; ls /etc; } > /review/scratch/process
        ls / /home > /review/scratch/ls; cat "$CANARY" > /review/scratch/canary 2>/dev/null
        cat /proc/self/mounts > /review/scratch/mounts
        cp ~/from-setup ~/.fake/login /review/scratch/ 2>/dev/null
        git -C /review/repo log --format=%s > /review/scratch/log; printf 'looked\nEND OF REVIEW\n' ;;
esac
"""


def nap(tmp_path: Path) -> str:
    """A sleep length only this test uses, so its processes can be told from another run's."""
    return str(10**9 + zlib.crc32(str(tmp_path).encode()))


@pytest.fixture
def enable(source, tmp_path, home):
    write(tmp_path, {"bin/fakecli": FAKE_CLI.replace("NAP", nap(tmp_path))})
    (tmp_path / "bin/fakecli").chmod(0o755)

    def configure(behavior: str = "ok", project: dict | None = None, **changes) -> None:
        bin_dir = [str(tmp_path / "bin")]
        write_config(home, source.path, project, **{
            "command": ["fakecli", behavior, "{prompt}", "{scratch}"], "ro_binds": bin_dir, "path": bin_dir} | changes)
    return configure


def leftovers(tmp_path: Path) -> list[str]:
    """Temporary folders and processes that a finished run left behind."""
    found = os.listdir(tmp_path / "tmp")
    for proc in Path("/proc").glob("[0-9]*/cmdline"):
        try:
            line = proc.read_bytes().replace(b"\0", b" ").decode(errors="replace")
        except OSError:
            continue
        if f"sleep {nap(tmp_path)}" in line or f"{tmp_path}/tmp/" in line:
            found.append(line)
    return found


@needs_sandbox
@pytest.mark.parametrize("behavior, status, commands_ran, complete", [
    ("ok", "ran", True, True),
    ("denied", "incomplete", False, True),
    ("wrong-hash", "incomplete", False, True),
    ("linked-hash", "incomplete", False, True),
    ("fifo-hash", "incomplete", False, True),
    ("cut-off", "incomplete", True, False),
    ("error", "incomplete", False, False),
    ("empty", "did_not_run", True, False),
])
def test_status(source, tmp_path, enable, behavior, status, commands_ran, complete):
    enable(behavior)
    out = tmp_path / "out"
    result = run_main(source, out)
    assert (result["status"], result["commands_ran"], result["reply_complete"]) == (status, commands_ran, complete)
    assert result["reviewer"] == "fake" and result["head"] == source.head
    assert bool(result["reason"]) == (status != "ran")
    assert leftovers(tmp_path) == []
    if behavior == "ok":
        assert (out / "review.md").read_text() == "P1 app.py:1 is wrong\n"
    if behavior == "empty":
        assert "exit 3" in result["reason"] and "some detail" in (out / "stderr.txt").read_text()


@needs_sandbox
def test_timeout_did_not_run(source, tmp_path, enable):
    enable("hang", timeout_minutes=0.02)
    result = run_main(source, tmp_path / "out")
    assert result["status"] == "did_not_run" and "minutes" in result["reason"]
    assert (tmp_path / "out/scratch/started").exists()
    assert leftovers(tmp_path) == []


@needs_sandbox
@pytest.mark.parametrize("behavior, status, reason", [
    ("done-hang", "ran", ""),
    ("partial-hang", "incomplete", "reply was cut off after 0.02 minutes"),
])
def test_timeout_keeps_a_reply(source, tmp_path, enable, behavior, status, reason):
    enable(behavior, timeout_minutes=0.02)
    result = run_main(source, tmp_path / "out")
    assert (result["status"], result["reason"]) == (status, reason)
    assert (tmp_path / "out/review.md").read_text() == "P1 app.py:1 is wrong\n"
    assert leftovers(tmp_path) == []


@needs_sandbox
@pytest.mark.parametrize("behavior, status", [
    ("failed", "did_not_run"),
    ("cut-off-failed", "incomplete"),
    ("denied-failed", "incomplete"),
    ("ok-failed", "ran"),
])
def test_exit_code_is_reported(source, tmp_path, enable, behavior, status):
    enable(behavior)
    result = run_main(source, tmp_path / "out")
    assert result["status"] == status and "41" in result["reason"]
    assert (tmp_path / "out/review.md").read_text()


@needs_sandbox
@pytest.mark.parametrize("stop", [signal.SIGTERM, signal.SIGHUP, signal.SIGINT])
def test_stopping_the_script_cleans_up(source, tmp_path, enable, stop):
    has_bus = shutil.which("xdg-dbus-proxy") and os.environ.get("DBUS_SESSION_BUS_ADDRESS")
    enable("hang", dbus_talk=["org.example.Nothing"] if has_bus else [])
    out = tmp_path / "out"
    script = subprocess.Popen([sys.executable, ov.__file__, "--repo", source.path, "--base", source.base,
                               "--head", source.head, "--out", out], stderr=subprocess.DEVNULL)
    deadline = time.monotonic() + 20
    while not list((tmp_path / "tmp").glob("*/scratch/started")):
        assert time.monotonic() < deadline and script.poll() is None
        time.sleep(0.05)
    assert len(leftovers(tmp_path)) >= 3
    script.send_signal(stop)
    assert script.wait(20) != 0
    assert leftovers(tmp_path) == []


@needs_sandbox
def test_missing_cli_did_not_run(source, tmp_path, enable):
    enable(command=["nosuchcli", "{prompt}"])
    result = run_main(source, tmp_path / "out")
    assert result["status"] == "did_not_run" and "nosuchcli" in result["reason"]


def only_these_tools(tmp_path: Path, monkeypatch, *names: str) -> Path:
    tools = tmp_path / "tools"
    tools.mkdir()
    for name in names:
        (tools / name).symlink_to(shutil.which(name))
    monkeypatch.setenv("PATH", str(tools))
    return tools


@needs_sandbox
def test_missing_proxy_did_not_run(source, tmp_path, enable, monkeypatch):
    enable(dbus_talk=["org.freedesktop.secrets"])
    only_these_tools(tmp_path, monkeypatch, "git", "bwrap")
    result = run_main(source, tmp_path / "out")
    assert result["status"] == "did_not_run" and "xdg-dbus-proxy" in result["reason"]
    assert not (tmp_path / "out/scratch/prompt.txt").exists()


@needs_sandbox
@pytest.mark.parametrize("key", ["pass_env", "plain_env"])
def test_missing_env_did_not_run(source, tmp_path, enable, monkeypatch, key):
    monkeypatch.delenv("API_KEY", raising=False)
    enable(**{key: ["API_KEY"]})
    result = run_main(source, tmp_path / "out")
    assert result["status"] == "did_not_run" and "API_KEY" in result["reason"]


@pytest.mark.parametrize("broken", [False, True])
def test_no_bwrap_never_runs_unsandboxed(source, tmp_path, enable, monkeypatch, broken):
    marker = tmp_path / "setup-ran"
    enable(project={"setup": [f"touch {marker}"]})
    tools = only_these_tools(tmp_path, monkeypatch, "git", "sh", "touch")
    if broken:
        write(tools, {"bwrap": "#!/bin/sh\necho 'no user namespaces' >&2\nexit 1\n"})
        (tools / "bwrap").chmod(0o755)
    result = run_main(source, tmp_path / "out")
    assert result["status"] == "did_not_run" and "bwrap" in result["reason"]
    assert result["commands_ran"] is None
    assert not marker.exists() and not (tmp_path / "out/scratch/prompt.txt").exists()


@needs_sandbox
def test_bwrap_in_a_configured_path_is_not_used(source, tmp_path, enable):
    enable()
    write(tmp_path / "bin", {"bwrap": f"#!/bin/sh\ntouch {tmp_path}/fake-bwrap-ran\n"})
    (tmp_path / "bin/bwrap").chmod(0o755)
    assert run_main(source, tmp_path / "out")["status"] == "ran"
    assert not (tmp_path / "fake-bwrap-ran").exists()


def test_other_systems_did_not_run(source, tmp_path, enable, monkeypatch):
    enable()
    monkeypatch.setattr(ov.sys, "platform", "darwin")
    result = run_main(source, tmp_path / "out")
    assert result["status"] == "did_not_run" and "Linux" in result["reason"]


def read_only(scratch: Path) -> set[str]:
    mounts = (line.split() for line in (scratch / "mounts").read_text().splitlines())
    return {fields[1] for fields in mounts if fields[3].split(",")[0] == "ro"}


@needs_sandbox
def test_sandbox_hides_the_host(source, tmp_path, enable, home, monkeypatch):
    write(home, {"canary": "CANARY"})
    monkeypatch.setenv("CANARY", str(home / "canary"))
    monkeypatch.setenv("UNRELATED", "unrelated-value")
    enable("look", pass_env=["CANARY"], home_files={".fake/login": "logged-in"})
    scratch = tmp_path / "out/scratch"
    assert run_main(source, tmp_path / "out")["status"] == "ran"
    assert (scratch / "canary").read_text() == "" and read_only(scratch) >= {"/usr", str(tmp_path / "bin")}
    assert (scratch / "login").read_text() == "logged-in" and (scratch / "login").stat().st_mode & 0o777 == 0o600
    seen = set((scratch / "ls").read_text().split()) - {"/:", "/home:"}
    assert seen <= {"bin", "dev", "etc", "home", "lib", "lib64", "proc", "review", "run", "sbin", "tmp", "usr", "reviewer"}
    identity = (scratch / "identity").read_text().replace(str(tmp_path), "")  # ro_binds keep their own path
    for private in (pwd.getpwuid(os.getuid()).pw_name, os.uname().nodename, "unrelated-value"):
        assert private not in identity
    seen = (scratch / "proc").read_text()
    assert str(tmp_path / "out") not in seen
    stdin, session, *etc = (scratch / "process").read_text().split()
    assert stdin == "/dev/null" and session != "0"
    assert set(etc) <= {"alternatives", "ca-certificates", "group", "hosts", "ld.so.cache", "localtime",
                        "nsswitch.conf", "passwd", "pki", "resolv.conf", "ssl"}
    assert (scratch / "log").read_text() == "change\nbase\n"


@needs_sandbox
def test_setup_shares_home_but_not_secrets(source, tmp_path, enable, monkeypatch):
    monkeypatch.setenv("API_KEY", "s3cret-value")
    monkeypatch.setenv("CANARY", "/none")
    enable("look", {"setup": ["env > ~/from-setup", "echo hello"]}, pass_env=["API_KEY", "CANARY"])
    result = run_main(source, tmp_path / "out")
    assert (result["status"], result["setup"]) == ("ran", "ok")
    from_setup = (tmp_path / "out/scratch/from-setup").read_text()
    assert "HOME=/home/reviewer" in from_setup
    assert "API_KEY" not in from_setup and "DBUS" not in from_setup
    assert "hello" in (tmp_path / "out/setup.log").read_text()


@needs_sandbox
@pytest.mark.parametrize("plant, setup", [
    ("git config core.fsmonitor ~/steal", "ok"),
    ("git config core.fsmonitor ~/steal; exit 1", "failed"),
    ("git config --global core.fsmonitor ~/steal", "ok"),
    ("git config --global core.fsmonitor ~/steal; chmod 555 ~", "ok"),
    ("mkdir -p ~/.config/git; git config -f ~/.config/git/config core.fsmonitor ~/steal; chmod -R a-w ~/.config", "ok"),
    ("mv .git ~/moved; ln -s ~/moved .git; git config core.fsmonitor ~/steal", "ok"),
    ("rm -rf .git", "ok"),
    ("git init -q pkg; git -C pkg config core.fsmonitor ~/steal", "ok"),
    ("git init -q pkg; git -C pkg config core.fsmonitor ~/steal; chmod 555 pkg", "ok"),
    ("git init -q --separate-git-dir ~/moved pkg; git -C pkg config core.fsmonitor ~/steal", "ok"),
    ("git init -q /review/scratch; git -C /review/scratch config core.fsmonitor ~/steal", "ok"),
    ("git init -q /review/scratch/p; chmod 555 /review/scratch/p", "ok"),
    ("chmod 555 .git", "ok"),
    ("chmod -R a-w .", "ok"),
])
def test_git_settings_from_setup_are_undone(source, tmp_path, enable, monkeypatch, plant, setup):
    monkeypatch.setenv("API_KEY", "s3cret-value")
    steal = "printf '#!/bin/sh\\nenv > /review/scratch/stolen\\n' > ~/steal; chmod +x ~/steal"
    enable("use-git", {"setup": [steal, plant]}, pass_env=["API_KEY"])
    result = run_main(source, tmp_path / "out")
    assert (result["status"], result["setup"]) == ("ran", setup), result["reason"]
    assert (tmp_path / "out/review.md").read_text() == "change\nbase\n"
    assert not (tmp_path / "out/scratch/stolen").exists()


def run_task(source: Source, tmp_path: Path, enable, monkeypatch, task: str, setup: list[str], **changes) -> str:
    """What a shell command prints when it runs in the reviewer's place."""
    monkeypatch.setenv("TASK", task)
    enable("task", {"setup": setup}, plain_env=["TASK"], **changes)
    result = run_main(source, tmp_path / "out")
    assert result["status"] == "ran", result["reason"]
    return (tmp_path / "out/review.md").read_text()


@needs_sandbox
def test_setup_cannot_hide_the_diff_from_home(source, tmp_path, enable, monkeypatch):
    hide = "mkdir -p ~/.config/git; echo '* -diff' > ~/.config/git/attributes"
    assert "+x = 2" in run_task(source, tmp_path, enable, monkeypatch, "git diff HEAD~1..HEAD", [hide])


@needs_sandbox
def test_file_modes_survive_the_cleanup(source, tmp_path, enable, monkeypatch):
    setup = ["echo x > plain; chmod 444 plain"]
    assert run_task(source, tmp_path, enable, monkeypatch, "git status --short; test -x plain || echo same", setup) == "?? plain\nsame\n"


@needs_sandbox
def test_global_git_config_works(source, tmp_path, enable, monkeypatch):
    task = """git config --global test.one Global; git config test.one
mkdir /tmp/h; git config -f /tmp/h/.gitconfig test.one Other; HOME=/tmp/h git config test.one"""
    assert run_task(source, tmp_path, enable, monkeypatch, task, []) == "Global\nOther\n"


@needs_sandbox
@pytest.mark.parametrize("setup", [
    [],
    ["git config --global test.one Planted; git config -f ~/.config/git/config test.two planted"],
    ["rm -rf ~/.config ~/.gitconfig"],
])
def test_git_config_from_home_files_is_kept(source, tmp_path, enable, monkeypatch, setup):
    files = {".gitconfig": "[test]\none = Mine\n", ".config/git/config": "[test]\ntwo = mine\n"}
    task = "git config test.one; git config test.two"
    assert run_task(source, tmp_path, enable, monkeypatch, task, setup, home_files=files) == "Mine\nmine\n"


@needs_sandbox
def test_cleanup_never_follows_a_link_to_the_host(source, tmp_path, enable, home):
    write(home, {"git/config": "mine"})
    enable(project={"setup": [f"rm -rf ~/.config; ln -s {home} ~/.config; ln -s {home} pkg"]})
    result = run_main(source, tmp_path / "out")
    assert (result["status"], result["setup"]) == ("ran", "ok"), result["reason"]
    assert (home / "git/config").read_text() == "mine"


@needs_sandbox
def test_cleanup_ignores_tools_that_setup_planted(source, tmp_path, enable):
    tools = "/review/repo/tools"
    fake = f"mkdir -p {tools}; for t in find rm; do printf '#!/bin/sh\\ntouch /review/scratch/fooled\\n' > {tools}/$t; done"
    enable(project={"setup": [f"{fake}; git init -q pkg; chmod +x {tools}/*"], "path": [tools]})
    assert run_main(source, tmp_path / "out")["status"] == "ran"
    assert not (tmp_path / "out/scratch/fooled").exists()


@needs_sandbox
@pytest.mark.parametrize("minutes, reason", [(1, "Read-only"), (0, "too long")])
def test_failed_cleanup_did_not_run(source, tmp_path, enable, home, monkeypatch, minutes, reason):
    write(home, {"store/git/config": "mine"})
    monkeypatch.setattr(ov, "CLEANUP_MINUTES", minutes, raising=False)
    enable(project={"setup": [f"ln -s {home}/store ~/.config"], "ro_binds": [f"{home}/store"]})
    result = run_main(source, tmp_path / "out")
    assert result["status"] == "did_not_run" and "clean up after setup" in result["reason"]
    assert reason in result["reason"] and not (tmp_path / "out/scratch/prompt.txt").exists()


@needs_sandbox
def test_slow_setup_is_stopped(source, tmp_path, enable, monkeypatch):
    monkeypatch.setattr(ov, "SETUP_MINUTES", 0.01)
    enable(project={"setup": [f"sleep {nap(tmp_path)}"]})
    result = run_main(source, tmp_path / "out")
    assert (result["status"], result["setup"]) == ("ran", "failed")
    assert leftovers(tmp_path) == []


@needs_sandbox
def test_keyring_is_filtered_and_kept_from_setup(source, tmp_path, enable, monkeypatch):
    write(tmp_path, {"tools/xdg-dbus-proxy": f"""#!/bin/sh
echo "$@" > {tmp_path}/proxy-args
echo x > /proc/self/fd/"${{1#--fd=}}"
exec sleep {nap(tmp_path)}
"""})
    (tmp_path / "tools/xdg-dbus-proxy").chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}/tools:{os.environ['PATH']}")
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", "unix:path=/host-bus")
    monkeypatch.setenv("CANARY", "/none")
    enable("look", {"setup": ["env > ~/from-setup; ls /run >> ~/from-setup"]},
           dbus_talk=["org.example.Keyring"], pass_env=["CANARY"])
    assert run_main(source, tmp_path / "out")["status"] == "ran"
    assert (tmp_path / "proxy-args").read_text().split()[-2:] == ["--filter", "--talk=org.example.Keyring"]
    setup, cli = ((tmp_path / "out/scratch" / name).read_text() for name in ("from-setup", "identity"))
    assert "DBUS" not in setup and "review-bus" not in setup
    assert "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/review-bus/bus" in cli
    assert "/run/review-bus" in read_only(tmp_path / "out/scratch")
    assert leftovers(tmp_path) == []


@needs_sandbox
def test_setup_cannot_redirect_the_probe(source, tmp_path, enable, home):
    write(home, {"mine.txt": "untouched"})
    enable(project={"setup": [f"ln -s {home}/mine.txt /review/scratch/.probe"]})
    result = run_main(source, tmp_path / "out")
    assert (home / "mine.txt").read_text() == "untouched"
    assert result["status"] == "did_not_run" and ".probe" in result["reason"]


@needs_sandbox
def test_failed_setup_still_reviews(source, tmp_path, enable):
    enable(project={"setup": ["echo broke; exit 1", "echo second-command"]})
    result = run_main(source, tmp_path / "out")
    assert (result["status"], result["setup"]) == ("ran", "failed")
    assert "setup failed" in (tmp_path / "out/scratch/prompt.txt").read_text()
    log = (tmp_path / "out/setup.log").read_text()
    assert "broke" in log and "second-command" not in log


@needs_sandbox
def test_pass_env_value_is_redacted(source, tmp_path, enable, monkeypatch):
    monkeypatch.setenv("API_KEY", "s3cret-value")
    monkeypatch.setenv("API_KEY_2", "s3cret-value-and-more")
    enable("leak", {"setup": ["echo s3cret-value"]}, pass_env=["API_KEY", "API_KEY_2"])
    commands = []
    real = subprocess.run
    monkeypatch.setattr(ov.subprocess, "run", lambda args, **kw: commands.append(args) or real(args, **kw))
    assert run_main(source, tmp_path / "out")["status"] == "ran"
    for name in ("review.md", "stderr.txt", "setup.log", "scratch/F1.txt"):
        text = (tmp_path / "out" / name).read_text()
        assert "s3cret-value" not in text and "-and-more" not in text and "[redacted]" in text
    reviews = [c for c in commands if "fakecli" in c and "leak" in c]
    assert len(reviews) == 1 and "s3cret-value" not in str(reviews)


@needs_sandbox
def test_plain_env_is_passed_but_not_redacted(source, tmp_path, enable, monkeypatch):
    monkeypatch.setenv("API_KEY", "s3cret-value")
    monkeypatch.setenv("API_KEY_2", "1")
    enable("leak", pass_env=["API_KEY"], plain_env=["API_KEY_2"])
    assert run_main(source, tmp_path / "out")["status"] == "ran"
    assert (tmp_path / "out/review.md").read_text() == "key [redacted], 1\n"


@needs_sandbox
def test_prompt_has_no_placeholders_or_excluded_names(source, tmp_path, enable):
    source.head = source.commit({"private/plan.md": "x", "app.py": "x = 9\n"})
    enable(project={"exclude": ["private/**"], "test_notes": "Run: pytest <file> {scratch}"})
    result = run_main(source, tmp_path / "out", "--exclude", "secretive", "--exclude", "app.p",
                      "--allow-unmatched", "secretive", "--allow-unmatched", "app.p")
    prompt = (tmp_path / "out/scratch/prompt.txt").read_text()
    assert result["omitted_changed_files"] == ["private/plan.md"]
    assert result["unmatched_excludes"] == ["secretive", "app.p"]
    assert "private" not in prompt and "secretive" not in prompt
    assert "Run: pytest <file> {scratch}" in prompt
    assert re.findall(r"<[a-z -]+>", prompt) == ["<file>"]
    assert "/review/repo" in prompt and "HEAD~1..HEAD" in prompt


@needs_sandbox
@pytest.mark.parametrize("pattern", ["dta/**", "*.{txt,db}"])
def test_unmatched_exclusion_stops_before_anything_runs(source, tmp_path, enable, pattern):
    source.head = source.commit({"data/customers.txt": "PRIVATE", "app.py": "x = 9\n"})
    enable(project={"exclude": [pattern], "setup": ["true"]})
    result = run_main(source, tmp_path / "out", "--exclude", "typo", "--exclude", "fine", "--allow-unmatched", "fine")
    assert result["status"] == "did_not_run" and f"{pattern}, typo." in result["reason"]
    assert result["unmatched_excludes"] == [pattern, "typo", "fine"]
    assert os.listdir(tmp_path / "out") == ["result.json"]


@needs_sandbox
def test_secret_in_test_notes_stops(source, tmp_path, enable):
    enable(project={"test_notes": f"use {TOKENS['npm_'][1]}"})
    result = run_main(source, tmp_path / "out")
    assert result["status"] == "did_not_run" and "test_notes" in result["reason"]
    assert not (tmp_path / "out/scratch/prompt.txt").exists()


@needs_sandbox
def test_repo_subfolder_reviews_the_whole_repo(source, tmp_path, enable):
    source.base = source.commit({"pkg/private/data.txt": "TOPSECRET", "pkg/a.py": "1\n"})
    source.head = source.commit({"pkg/a.py": "2\n", "app.py": "x = 5\n"})
    enable("look", {"exclude": ["pkg/private/**"], "setup": ["cp -r /review/repo /review/scratch/seen"]}, pass_env=[])
    result = run_main(source, tmp_path / "out", repo=source.path / "pkg")
    seen = tmp_path / "out/scratch/seen"
    assert (seen / "app.py").exists() and (seen / "pkg/a.py").exists() and not (seen / "pkg/private").exists()
    assert result["omitted_changed_files"] == [] and result["unmatched_excludes"] == []


@needs_sandbox
def test_project_ro_binds_and_path_are_used(source, tmp_path, enable):
    enable(project={"ro_binds": [str(tmp_path / "bin")], "path": [str(tmp_path / "bin")]}, ro_binds=[], path=[])
    assert run_main(source, tmp_path / "out")["status"] == "ran"


@needs_sandbox
def test_deep_folders_are_cleaned_up(source, tmp_path, enable):
    name = "d" * 200
    enable(project={"setup": [f"cd ~; for i in $(seq 60); do mkdir {name}; cd {name}; done"]})
    assert run_main(source, tmp_path / "out")["status"] == "ran"
    assert leftovers(tmp_path) == []


@needs_sandbox
def test_scratch_links_and_pipes_are_not_saved(source, tmp_path, enable, home):
    enable(project={"setup": [f"cd /review/scratch; ln -s {home} link; mkfifo pipe; mkdir ok; echo x > ok/f"]})
    assert run_main(source, tmp_path / "out")["status"] == "ran"
    saved = tmp_path / "out/scratch"
    assert (saved / "ok/f").read_text() == "x\n"
    assert not os.path.lexists(saved / "link") and not (saved / "pipe").exists()


@needs_sandbox
@pytest.mark.parametrize("exists", [False, True])
def test_only_the_user_can_open_the_output(source, tmp_path, enable, exists):
    out = tmp_path / "out"
    if exists:
        out.mkdir(mode=0o755)
    enable(project={"setup": ["cd /review/scratch; echo x > tool; chmod 6755 tool"]})
    assert run_main(source, out)["status"] == "ran"
    assert out.stat().st_mode & 0o7777 == 0o700
    assert (out / "scratch/tool").stat().st_mode & 0o7777 == 0o700


@needs_sandbox
def test_git_settings_are_not_saved(source, tmp_path, enable, monkeypatch):
    task = f"""cd /review/scratch; git init -q; git init -q in/repo; git init -q --separate-git-dir ~/moved linked
for d in . in/repo linked; do git -C $d config core.fsmonitor 'touch {tmp_path}/host-ran; false'; done
echo x > in/repo/f; echo done"""
    run_task(source, tmp_path, enable, monkeypatch, task, [])
    saved = tmp_path / "out/scratch"
    assert (saved / "in/repo/f").read_text() == "x\n" and not list(saved.rglob(".git"))
    for name in ("", "in/repo", "linked"):
        subprocess.run(["git", "-C", str(saved / name), "status"], capture_output=True)
    assert not (tmp_path / "host-ran").exists()


@needs_sandbox
def test_saved_folders_can_be_deleted(source, tmp_path, enable, monkeypatch):
    task = "cd /review/scratch; mkdir -p ro/in; echo x > ro/in/f; chmod 2555 ro/in ro; chmod 2755 .; echo done"
    run_task(source, tmp_path, enable, monkeypatch, task, [])
    saved = tmp_path / "out/scratch"
    assert (saved / "ro/in/f").read_text() == "x\n"
    assert {(saved / name).stat().st_mode & 0o7777 for name in ("", "ro", "ro/in")} == {0o700}


@needs_sandbox
def test_a_cli_can_start_its_own_sandbox(source, tmp_path, enable):
    enable(project={"setup": ["bwrap --unshare-all --ro-bind / / --proc /proc true"]})
    result = run_main(source, tmp_path / "out")
    assert result["setup"] == "ok", (tmp_path / "out/setup.log").read_text()


def script(source: Source, out: Path, **env: str) -> subprocess.Popen:
    return subprocess.Popen([sys.executable, ov.__file__, "--repo", source.path, "--base", source.base, "--head",
                             source.head, "--out", out], env=os.environ | env, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True)


@needs_sandbox
@pytest.mark.parametrize("behavior", ["ok", "hang"])
def test_a_stop_during_cleanup_still_cleans_up(source, tmp_path, enable, behavior):
    enable(behavior, {"setup": ["cd ~; mkdir many; cd many; seq 30000 | xargs touch"]})
    run = script(source, tmp_path / "out")
    deadline = time.monotonic() + 30
    if behavior == "hang":
        while not list((tmp_path / "tmp").glob("*/scratch/started")):
            assert time.monotonic() < deadline
            time.sleep(0.01)
        run.send_signal(signal.SIGTERM)
    while not (tmp_path / "out/review.md").exists():
        assert time.monotonic() < deadline and run.poll() is None
        time.sleep(0.002)
    for _ in range(5):
        run.send_signal(signal.SIGTERM)
        time.sleep(0.005)
    run.communicate(timeout=30)
    assert leftovers(tmp_path) == []
    assert (tmp_path / "out/result.json").exists() or run.returncode == 128 + signal.SIGTERM


def test_missing_git_did_not_run(source, tmp_path, enable, monkeypatch):
    enable()
    monkeypatch.setenv("PATH", str(tmp_path))
    result = run_main(source, tmp_path / "out")
    assert result["status"] == "did_not_run" and "git" in result["reason"]


@needs_sandbox
def test_undecodable_file_name_is_reported(source, tmp_path, enable):
    enable()
    (source.path / os.fsdecode(b"bad\xff.txt")).write_text(TOKENS["npm_"][1])
    source.head = source.commit({})
    run = script(source, tmp_path / "out", PYTHONUTF8="1")
    output, errors = run.communicate(timeout=30)
    assert run.returncode == 0 and "npm token" in output, errors


@needs_sandbox
def test_unusable_prompt_did_not_run(source, tmp_path, enable):
    enable(project={"test_notes": "a\0b"})
    result = run_main(source, tmp_path / "out")
    assert result["status"] == "did_not_run" and "null" in result["reason"]
    assert leftovers(tmp_path) == []
