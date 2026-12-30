---
name: challenge-review
description: Use when a review of a diff, branch or PR has produced findings (from /code-review, /test-review, a teammate or any reviewer) that need checking before they are posted or fixed, or when a single review pass may have missed failure paths, data exposure, permission problems or operational limits (timeouts, payload size, cold starts, scale).
---

# Challenge review

## Overview

A single review pass reports what it noticed first and rates findings by argument. This skill widens the search with focused passes that must account for every item in scope, holds P1 and P2 findings to evidence, and has a fresh auditor try to refute each finding without knowing which reviewer raised it.

## Arguments

`/challenge-review [target] [lenses]`. Target is a PR number, branch or `base..head` range, as for `/code-review`. Lenses is a comma list from `failure-paths`, `data-exposure`, `permissions`, `operations`; the default is all four, and `none` skips the focus passes. The findings to challenge are the ones already in this conversation (earlier `/code-review`, `/test-review` or pasted review output), or files named by the user or `/full-review`. Where a finding is in both, the file is the full version.

## Procedure

1. **Set up a cold tree.** Check the head out as a detached worktree in a scratch directory. Every subagent works only there, or in a worktree of its own that you make in step 3, so none can read the plans, briefs and notes in the user's tree (`.ignored/`, untracked files), which hold earlier sessions' conclusions about this code. Never give a focus pass the ticket, the PR body or the findings. Read the project's CLAUDE.md for paths that must never be read, and give them to every subagent with "don't read these or run code that does".
2. **Gather the findings** into one list, recording each one's source. A reviewer that was asked for but errored or didn't run is recorded as "did not run", never as "found nothing". Record the repro file each finding names. If the file isn't there, the finding has no repro.
3. **Focus passes.** Launch one subagent per lens, in parallel (`diff-reviewer` if it exists, else general-purpose). Give each the cold tree's path, the `base..head` range, the text of `lenses/<lens>.md` from this skill's folder, a file of its own outside the cold tree to save its whole reply in before it answers, and this rule:

   > After your findings, add a section headed **Coverage** with one line per item the lens has you list, stating what you checked and the outcome: "ok", the finding it produced, or "unknown" for a limit you couldn't find. Do not finish until every item has a line. An empty findings list with a complete Coverage section is a valid result.

   `operations` runs code, so give it a detached worktree of its own instead of the cold tree, and a scratch directory for its inputs and repros. Tell it to install dependencies only if it has something to measure, to cap test workers at 8, for Python to run with `PYTHONPATH=<worktree>/src` (or the folder that holds the package) and `PYTHONDONTWRITEBYTECODE=1` and print the package's `__file__` to confirm that it is this copy, and to save each repro under its finding's number and name the file.

   Check each ledger. A listed item with no outcome line means the pass stopped early; send it back for those items.
4. **Consolidate.** Merge duplicates and rate on one scale: **P1** (wrong data, a security hole, an outage), **P2** (wrong behavior a user or operator will hit), **P3** (low impact), **P4** (nit). The user picks by these labels ("fix them all", "post the P1s and P2s"), so every finding gets one.
   - **Evidence bar:** a P1 or P2 needs an executed repro (the command and what it printed) or a break no test caught. Without one, cap it at P3 and tag it *unverified*. A synthetic input measured over a limit is an executed repro if real data is confirmed to reach that size. If the real size is unknown, or the figure is an estimate, cap it at P3 *unverified* and name the size to check. A rule mismatch that nothing triggers yet is P3; name what would trigger it.
   - A finding that arrives tagged *unverified* keeps the tag and the P3 cap, whatever output it quotes, until the auditor's run settles it. If another source has its own executed repro of the same defect, use that evidence and drop the tag.
   - A break no test caught is never rated below P3.
   - Two sources agreeing counts as corroboration only if neither could see the other's output.
   - Save the list as `findings.md`, with each entry's number, source, level and evidence, in a folder that no subagent is given (`/full-review`'s run folder if there is one). If the conversation is compacted, read it, the brief and the auditor's reply again before going on.
5. **Adversarial round.** Write a brief to the scratch directory:
   - what is under review and the head commit;
   - the P1–P4 scale with its definitions;
   - the findings, numbered F1… (kept) and D1… (dismissed or downgraded), under the line "Several reviewers produced these; treat each as a claim to verify or refute";
   - for an entry about text outside the cold tree (a PR body, a ticket), the passage it is about, quoted, since the auditor may not read those;
   - any "Not probed" lists, appended verbatim.

   Put **no reviewer names** in the brief: an auditor that knows who raised a finding judges the reviewer instead of the claim. Give the brief and the instructions in `adversary-prompt.md` to one fresh general-purpose subagent, along with the cold tree and a scratch directory for experiments. Have it save its whole reply there as `verdicts.md` before it answers. Past about 12 entries, use two: one for the F entries and their fixes, one for the D entries and new findings.

   **Hand over the repros.** The auditor can't read a finder's scratch directory. Read each repro file yourself first. Copy it into the auditor's scratch directory as `<entry ID>-<name>`, with any path to the finder's own folders changed to the cold tree or the auditor's scratch directory, and any relative commit (`HEAD~1`) changed to the commit it stood for. Copy it only if it then touches nothing but the code under review and inputs it generated, and copy those inputs too; otherwise leave it out and say in that entry that no repro was supplied. One that edits files, installs anything or needs dependencies runs against a copy of the code in the auditor's scratch directory, never the cold tree.
6. **Reconcile.** For every entry the auditor moved (refuted, re-rated, revived, fix rejected, or new), check it yourself at the reviewed commit and cite `file:line` before accepting. Auditors are confidently wrong too. Where you disagree with the auditor, keep your ruling and note the dissent.
7. **Report**. Copy the replies and repros of the focus passes next to `findings.md`, because the fixes need them. Then remove the worktrees this skill made and the `operations` scratch directory (`git worktree remove --force`, since installs leave files behind). Leave a checkout that `/full-review` supplied to it. Post or fix nothing until the user picks the items.

## Report

**Reviewers that ran**: each source and lens, and any that did not run.

**Findings**, under one heading per level, P1 to P4; a level with nothing under it says "none". Keep the brief's F numbers and give revived and new findings the next free ones; the fix list and the user's picks refer to these. Each: its ID · `path:line` · the defect in one sentence · a concrete failure scenario · evidence (repro output, an uncaught break, or *unverified*) · source · its movement in the adversarial round (stood, raised, lowered, revived, new) · the fix.

**Didn't survive**: each refuted finding, with the reason.

**Coverage**: per lens, the number of items checked and how many produced findings.

## Common mistakes

| Mistake | Fix |
|---|---|
| Running the focus passes in the user's tree | Cold scratch worktree; the user's notes would steer them |
| Giving a focus pass the ticket or the findings | Focus passes start cold; only the auditor sees findings |
| Naming reviewers in the brief | Number the claims; keep sources in your own notes |
| Rating P1 on argument alone | Repro or uncaught break, or cap at P3 *unverified* |
| Copying a repro to the auditor unread | Read it first; leave out any that uses the network, the home folder or another checkout |
| Accepting the auditor's verdict unchecked | Verify every moved entry at the reviewed commit |
| Letting the auditor read outside the cold tree | `adversary-prompt.md` limits it to the cold tree, the scratch dir and the brief; quote any outside text an entry is about |
| Reporting a failed pass as "found nothing" | "Did not run" |
