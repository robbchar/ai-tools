---
name: github
description: >-
  Robb's conventions for commits, branches, GitHub issues and pull requests:
  naming, templates and safety rules. Use when committing, branching, pushing,
  or opening an issue or PR.
---

# GitHub conventions

Write commits, issues and PRs that still read clearly weeks later. Be specific
and skip the filler.

## Branches

- New or unrelated work goes on a short-lived branch, small fixes included.
  Commit straight to `main` only when the user asks for it.
- Name: `<type>/<short-slug>`, such as `fix/signature-header-case`. Type is
  `feat`, `fix`, `chore`, `docs`, `refactor` or `test`.

## Commits

- One logical change per commit. Stage files by name; don't sweep unrelated
  edits in with `-a`. Ask before committing a diff that mixes concerns.
- Conventional Commits. Summary under 72 characters, 50 if possible.
- Add a body unless the diff speaks for itself: what changed, why, and any
  alternative you rejected. Don't restate the diff.
- Reference issues with `Refs #N`, or `Closes #N` to close on merge.

## Issues

Title in Conventional Commit style. Take acceptance criteria from the source or
ask; never invent them. Show the draft before creating it. Body:

```markdown
## Context
<where this came from and why it matters, with links>

## What we want
<the concrete change or behavior>

## Acceptance criteria
- [ ] <observable outcome>

## Notes
<optional: links, screenshots, related PRs>
```

## Pull requests

Open early and always as a draft (`--draft`). Run `gh pr ready` only when asked.
Title in Conventional Commit style, covering every commit on the branch. Show the
title and body before creating it. Body:

```markdown
## Summary
- <headline change first, then the rest, then what it doesn't change>

## Why
<the motivation, linking the ticket or issue>

## How to verify
- [ ] <a concrete check, ideally a command>

## Risk / rollback
<what could go wrong and how to revert; "low, revert the commit" is fine if true>

Closes #<issue, if any>
```

## Safety

- Never force-push to `main`.
- Never use `--no-verify` unless the user explicitly asks.
- Check the diff for secrets (`.env`, tokens, keys), large binaries and
  `node_modules/` before committing.
- Look into unexpected untracked files before staging: they may be the user's
  work in progress.
