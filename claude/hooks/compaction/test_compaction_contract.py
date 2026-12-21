import re
from pathlib import Path

HERE = Path(__file__).parent
SUMMARY = HERE / "precompact_summary_instructions.md"
REMINDER = HERE / "postcompact_reminder.md"

# Claude Code cuts a hook's stdout at 10,000 characters.
STDOUT_CAP = 10_000


def summary_heading() -> str:
    match = re.search(r'Under the heading "([^"]+)"', SUMMARY.read_text())
    assert match, "summary instructions no longer name a heading"
    return match.group(1)


def test_reminder_reads_the_heading_the_summary_creates():
    assert f'"{summary_heading()}"' in REMINDER.read_text()


def test_each_hook_fits_under_the_stdout_cap():
    for path in (SUMMARY, REMINDER):
        assert len(path.read_text()) < STDOUT_CAP, path.name
