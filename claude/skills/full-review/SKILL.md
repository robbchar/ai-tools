---
name: full-review
description: Use when a diff, branch or PR needs more than one review pass, such as before marking an important PR ready, or when the user asks for a full, deep or thorough review.
---

# Full review

## Overview

One command for the whole review flow. `/code-review`, `/test-review`, `/drift-check` and a cold pass look for problems, joined at `deep` by `/outside-review`, a reviewer from another vendor that only runs in projects the user enabled; `/challenge-review` then checks what they found; the user picks what gets fixed. The finders run in parallel, so the wall time is close to the slowest one.

## Arguments

`/full-review [target] [quick | standard | deep]`. Target is a PR number, branch or `base..head` range, as for `/code-review`; the default is the current branch against its merge base with the default branch. The level defaults to `standard`.

| Level | Finders | `/code-review` level | Challenge |
|---|---|---|---|
| `quick` | `/code-review` | `medium` | audit only |
| `standard` | `/code-review`, `/test-review`, cold pass, and `/drift-check` when step 3 says so | `xhigh` | audit only |
| `deep` | `/code-review`, `/test-review`, cold pass, `/drift-check`, `/outside-review` | `xhigh` | focus passes and audit |

`quick` suits a small, obvious change; `standard` anything complex; `deep` changes to auth, permissions, money or infrastructure, new or changed service endpoints and jobs, or anything that removes behavior.

Never run `/code-review` at `max` or `ultra` unless the user asks for it.

## Procedure

The sibling skills live next to this one: `<this skill's folder>/../<name>/SKILL.md`.

1. **Resolve the target.** Record the base and head commits. For a PR, fetch its head (`gh pr view <N> --json headRefOid,baseRefName`). Read the project's CLAUDE.md for paths that must never be read, and pass them to every subagent below.
2. **Make one read-only checkout:** a detached worktree of the head in a scratch directory. `/drift-check`, the auditor and the focus passes other than `operations` all read it. `/test-review`, the cold pass and `operations` each get their own, because they run or edit code; `/challenge-review` makes and removes the one for `operations`.

   Also make a new **run folder** in the scratch directory, `full-review-<short head>`, with a suffix if that name is taken. Keep `notes.md` in it: the target, base and head, level, off-limits paths, every checkout and scratch directory, each reviewer's status, and the step you are on. Update it as you go. No subagent is told about this folder. **If the conversation is compacted, read `notes.md` and every report it lists before going on**; a summary drops evidence.
3. **Decide on `/drift-check`** (`standard` only). Run it when the diff touches `.github/workflows/`, or when `python3 -I <drift-check folder>/removed_names.py --tree <checkout> --base <base>`, with the project's off-limits paths as `--exclude`, reports any name with remaining mentions.
4. **Launch the background finders in one message**, as subagents. Run the skill finders as general-purpose ones, and give each the path of its skill file, the target, the project's off-limits paths, a scratch directory of its own, and "follow the skill exactly and return its report format; save the same report as `report.md` in your scratch directory first; don't commit or push":
   - `/test-review` (`standard` and `deep`);
   - `/drift-check` (`deep`, or `standard` per step 3), pointed at the read-only checkout;
   - the **cold pass** (`standard` and `deep`), as a `diff-reviewer` subagent if it exists, else general-purpose. Make it a detached worktree of the head and a scratch directory. Its whole message is `cold-prompt.md` from this skill's folder with the placeholders filled, in the run notes too: `<repo>` is that worktree and `<scratch>` that directory. Add no skill file, ticket, PR text or findings. Off-limits paths are "none" if the project has none. The run notes are:

     > Install dependencies in the repo first. Cap test workers at 8 (`--maxWorkers=8`, or `-n 8` for pytest-xdist). For Python, run with `PYTHONPATH=<repo>/src` (or the folder that holds the package) and `PYTHONDONTWRITEBYTECODE=1`, and print the package's `__file__` to confirm that you are testing this copy. If you can't run the code, say so at the top and review by reading. Before you reply, save your whole reply as `<scratch>/report.md`.

   At `deep`, start `/outside-review` in the same message. Run it yourself, not through a subagent: follow its skill file through the step that starts the script, with `outside-review` in the run folder as `--out`. If it says to stop, record "did not run" with the reason and carry on; the question for the user goes in the final report.
5. **Run `/code-review`** on the target at the level in the table, while they work. Save its findings in full as `code-review.md` in the run folder.
6. **Wait for every finder.** One that errored or returned nothing "did not run"; never report it as "found nothing". If one replied but saved no `report.md`, save its reply in the run folder yourself. When the `/outside-review` script exits, finish that skill's steps; its `report.md` is one of the saved reports.
7. **Invoke `/challenge-review`** on the target, with lenses `none` for `quick` and `standard`, and the default lenses for `deep`. Tell it to reuse the read-only checkout. Give it each finder's scratch directory, for the repros, and the list of saved reports, which it takes the findings from.
8. **Report, then stop.**
   - A header: target, base and head commits, level, and each reviewer with whether it ran, for the cold pass whether it could run the code, and for the outside reviewer its status, "off for this project" included, with its name if it has one. Under that, whatever its report lists of: changed files not sent, exclusions that matched nothing, a failed setup, and code sent without a review.
   - `/challenge-review`'s report.
   - Only if the outside reviewer's status was `ran` or `incomplete`, one line: "Only the outside reviewer found: F3, F7", listing the surviving findings that have no other source, or "none". The user keeps or drops that reviewer on this line, so add "(incomplete run)" when it was.
   - **Fix list**, grouped by level, P1 first: the surviving findings this change should fix, each at the P level `/challenge-review` gave it. Within a level, rank by what the author should do first: move an item up when later work builds on it or it blocks the merge. An item never changes level; when a lower one must land first, say so on the higher item. Each item: `P<n>` · Blocking or Non-blocking · finding IDs · the fix · one clause on why it sits at that rank. Mark an *unverified* P3 "decide" rather than "fix".
   - **Not this change's to fix**, after the list: findings that belong to another PR in the stack, gaps older than the change (a spin-off ticket), and findings that no longer apply. Each says where it goes, or why it dropped.

   Save the report as `report.md` in the run folder, and leave that folder for the fixes. Copy each finder's `report.md` and the repros it cites into a folder of its own there, such as `cold/`, and point `notes.md` at the copies, because the fixes need them. Then remove the read-only checkout and the cold pass's worktree and scratch directory (`git worktree remove --force`, since installs leave files behind). Fix, post or push nothing until the user picks from the list.

## Common mistakes

| Mistake | Fix |
|---|---|
| Running the finders one after another | Launch the other finders in the background, then run `/code-review` |
| `/test-review` in the shared checkout | It edits code; it makes its own worktree |
| Telling the cold pass about the PR, the ticket or other findings | Only the filled-in `cold-prompt.md` |
| Giving `/outside-review` to a subagent | Start the script yourself, in the background |
| Reporting a finder that failed as "found nothing" | "Did not run" |
| Working from the summary after a compaction | Read `notes.md` and the saved reports again |
| Fixing before the user picks | Stop at the fix list |
| Fix list sorted by severity alone | Rank by what to do first within each level, with the reason |
| Moving an item to another level so it ranks first | Keep its level; note the dependency on the higher item |
| `/code-review` at `max` or `ultra` by default | Only when the user asks |
