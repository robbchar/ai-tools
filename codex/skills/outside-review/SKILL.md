---
name: outside-review
description: Use when the user asks for a review by an outside model or another vendor's AI, or when $full-review runs at deep.
---

# Outside review (Codex)

This is the Claude Code skill of the same name, run in Codex.

1. Run `pwd -P` in the folder this file was loaded from. `<repo>` is three levels up from the result.
2. Read `<repo>/claude/skills/outside-review/SKILL.md` completely and follow it, with the substitutions below. Where it says "this skill's folder", use `<repo>/claude/skills/outside-review/`; the script and example config are there. In its commands and paths, `<repo>` and `/review/repo/` mean the project under review, not this repo.

| The Claude skill says | Do this in Codex |
| --- | --- |
| Every CLAUDE.md, CLAUDE.local.md and AGENTS.md | Those, plus `AGENTS.override.md` and any name in `project_doc_fallback_filenames` in Codex's config. |
| Run the script as a background command | Request it with `sandbox_permissions: "require_escalated"`: the script starts its own sandbox and needs the network, which Codex's sandbox can block. In `justification`, say that it sends the project's code to the configured vendor. Don't suggest a `prefix_rule`. While it runs, `exec_command` returns a `session_id`; poll that with `write_stdin` until there is an exit code. |
| If the command is refused | The same: "did not run". |
| `/challenge-review`, `/full-review` | `$challenge-review`, `$full-review`. |
