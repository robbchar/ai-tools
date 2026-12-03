# ai-tools

A collection of utilities, hooks, and scripts for working with AI tools and platforms. Currently focused on [Claude Code](https://docs.anthropic.com/en/docs/claude-code), with room to grow.

## Structure

```
ai-tools/
└── claude/
    ├── Claude.md
    ├── agents/
    │   ├── Explore.md
    │   ├── diff-reviewer.md
    │   ├── scout.md
    │   ├── sleuth.md
    │   └── test-runner.md
    ├── hooks/
    │   ├── PreToolsUse/
    │   │   ├── smart_approver.py
    │   │   └── test_smart_approver.py
    │   └── compaction/
    │       ├── postcompact_reminder.md
    │       ├── precompact_summary_instructions.md
    │       └── test_compaction_contract.py
    ├── mods/
    │   ├── seasonal-theme/
    │   └── term-here/
    └── skills/
        ├── challenge-review/
        │   ├── SKILL.md
        │   ├── adversary-prompt.md
        │   └── lenses/
        ├── drift-check/
        │   ├── SKILL.md
        │   ├── removed_names.py
        │   └── workflow_paths.py
        ├── full-review/
        │   └── SKILL.md
        ├── memory-upkeep/
        │   ├── SKILL.md
        │   ├── memory_lint.py
        │   ├── memory_lint_hook.py
        │   └── pr_status.py
        ├── ready-check/
        │   └── SKILL.md
        └── test-review/
            └── SKILL.md
```

## Claude

Tools and configuration for Claude Code, Anthropic's agentic coding CLI.

### Agents

Subagent definitions that Claude hands work to; you don't call them yourself. Install one by copying or symlinking its file into `~/.claude/agents/`.

- **`Explore`**: read-only codebase exploration on a fast model. Returns file paths, line numbers and how the pieces connect.
- **`diff-reviewer`**: a cold review of a change set by a reviewer that doesn't know why the code was written that way. Reports findings only as concrete failure scenarios.
- **`scout`**: answers "where is X" and "how is Y wired" with `file:line` anchors, never file contents.
- **`sleuth`**: reproduces a failing build, test or command in its own worktree and narrows it to a cause. Returns the diagnosis and a suggested fix, not the fix.
- **`test-runner`**: runs tests, lint and typecheck after a change and reports only the failures.

### Hooks

Claude Code supports lifecycle hooks that run at set points in a session, such as before a tool runs or around a compaction. These live in `.claude/settings.json` and are invoked with JSON on stdin.

See the [Claude Code hooks documentation](https://docs.anthropic.com/en/docs/claude-code/hooks) for the full hook API.

#### PreToolUse

Hooks that run before Claude Code executes a tool, allowing you to approve, deny, or pass through the action.

---

##### `smart_approver.py`

Decomposes compound bash commands and checks each sub-command against the `allow`/`deny` patterns in your `settings.json`. Solves the problem of Claude Code's built-in pattern matching not handling `&&`, `||`, `;`, pipes, subshells `$()`, or git's `-C` flag.

**What it handles:**
- Compound operators: `&&`, `||`, `;`, `|`, newlines
- Subshell extraction: `$(...)`  and backticks
- git global flags: `-C /path`, `--git-dir`, `--work-tree`
- Environment variable prefixes: `FOO=bar git status`
- Heredoc stripping
- Shell structural keywords (`do`, `done`, `then`, etc.)
- Merged settings from global, project, and project-local `settings.json` layers

**Install:**

Add to your `~/.claude/settings.json`:

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          {
            "type": "command",
            "command": "python3 /path/to/ai-tools/claude/hooks/PreToolsUse/smart_approver.py"
          }
        ]
      }
    ]
  }
}
```

**Verbose logging:**

```bash
SMART_APPROVER_VERBOSE=1 claude
```

---

#### Compaction

A pair of hooks that keep what matters when a compaction replaces the conversation with a summary.

---

##### `precompact_summary_instructions.md`

A PreCompact hook. Claude Code uses its output as instructions for the summary. It asks the summary to:

- quote the user's approvals, rulings and don'ts, marking each approval used or pending
- keep pending work, running background tasks, unanswered questions and identifiers exact
- list under "Not yet in memory" what a later session would need that wasn't saved and isn't in the repo or git history

##### `postcompact_reminder.md`

A SessionStart hook with the `compact` matcher. Claude Code adds its output to Claude's context after the compaction. It tells Claude to save the "Not yet in memory" list to the work's memory topic file, and to act on a summarized approval only if it's quoted with a condition that still holds. It's a SessionStart hook because the output of the PostCompact hook doesn't reach Claude.

The reminder reads the heading the summary instructions create. `test_compaction_contract.py` checks that the two still match and that each file stays under the 10,000-character cap on hook output.

**Install:**

Add to your `~/.claude/settings.json`:

```json
{
  "hooks": {
    "PreCompact": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "cat /path/to/ai-tools/claude/hooks/compaction/precompact_summary_instructions.md"
          }
        ]
      }
    ],
    "SessionStart": [
      {
        "matcher": "compact",
        "hooks": [
          {
            "type": "command",
            "command": "cat /path/to/ai-tools/claude/hooks/compaction/postcompact_reminder.md"
          }
        ]
      }
    ]
  }
}
```

---

### Mods

Claude Code plugins, each loaded from its folder through `CLAUDE_CODE_PLUGIN_DIRS`. Each has its own README with setup steps.

---

##### `seasonal-theme`

A seasonal look for the desktop app, picked by date (fall and winter so far). In fall, as context fills, a big tree loses its leaves to gusts that carry them into a teetering leaf tower in the corner, a turkey dives into its top at 90%, and a compact swirls the leaves back. In winter, snow rises across the window against an A-frame house, a fox dives into it at 90%, and a compact slides the snow off. A wooden sign and the status line show the exact percent, and a `WSL` or `WIN` badge in the status line shows where Claude Code runs. `/scene <season> <percent>` previews a scene, a fill, or both. Setup: [claude/mods/seasonal-theme/README.md](claude/mods/seasonal-theme/README.md).

---

##### `term-here`

Opens a terminal at the directory Claude is working in: a band above the prompt with Terminal and Copy buttons, `/term` to open a terminal there, and `/cwd` to copy the path. Setup: [claude/mods/term-here/README.md](claude/mods/term-here/README.md).

---

### Skills

Personal skills for Claude Code. Install one by copying or symlinking its folder into `~/.claude/skills/`; it then runs as `/<name>`. To run them from Codex, see [codex/README.md](codex/README.md).

A full review is `/code-review`, `/test-review` and `/drift-check`, then `/challenge-review` over what they found. `/full-review` runs that flow in one command.

---

##### `full-review`

Runs the review flow in one command: the finders in parallel (`/test-review` and `/drift-check` as background subagents while `/code-review` runs), then `/challenge-review` over everything they found. It ends with a fix list in priority order (P1 first, by what to do first) and changes nothing until you pick.

```
/full-review [PR number | branch | base..head] [quick | standard | deep]
```

| Level | Runs | Roughly |
|---|---|---|
| `quick` | a small, obvious change: `/code-review` (medium), then the audit | ~200–250k tokens, ~15–20 min |
| `standard` (default) | anything complex: `/code-review` at xhigh, `/test-review`, and `/drift-check` when the diff removes or renames something or touches workflows | ~400–450k tokens, ~30–35 min |
| `deep` | auth, permissions, money, infrastructure or removals: also `/drift-check` every time and the three focus passes | ~750k+ tokens, ~35–45 min |

The figures are for a PR of about 1,500 changed lines, estimated from timed runs of each part rather than an end-to-end run; a small PR takes roughly half as long. The finders run in parallel, so a level takes about as long as its slowest finder plus the audit, which grows with the number of findings it has to check.

---

##### `memory-upkeep`

Keeps Claude Code's auto-memory small, current and lossless: where it lives, what an "update memory" pass does, and the entry shapes. `memory_lint.py` checks a memory folder (load caps, unreachable or duplicate pointers, wrong counts, stray files), and `pr_status.py` prints the live state of the PRs named in `MEMORY.md`'s Active work section.

An optional PostToolUse hook lints after each memory Edit/Write. Add to your `~/.claude/settings.json`:

```json
{
  "hooks": {
    "PostToolUse": [
      {
        "matcher": "Edit|Write",
        "hooks": [
          {
            "type": "command",
            "command": "f=\"$HOME/.claude/skills/memory-upkeep/memory_lint_hook.py\"; [ -f \"$f\" ] && python3 \"$f\" || true",
            "timeout": 15
          }
        ]
      }
    ]
  }
}
```

For a project that sets `autoMemoryDirectory`, append `--dir <absolute path>` after the script path (`~` isn't expanded inside quotes).

---

##### `challenge-review`

Hardens the findings a review has produced before anything is posted or fixed:

- **Focus passes**, one subagent each for failure paths, data exposure and permissions. Each must list every item in scope (each operation, sink or API call) and give an outcome for every one, so it can't stop after its first few finds.
- **An evidence bar**: a High or Medium finding needs a repro that was actually run, or a code change no test caught. Otherwise it's capped at Low and tagged unverified.
- **An audit round**: a fresh subagent gets the findings numbered, with no reviewer names, and confirms or refutes each one, checks each proposed fix, and reconsiders dismissed findings.

Every subagent works in a scratch worktree, so it can't read plans or notes left in your own tree.

```
/challenge-review [PR number | branch | base..head] [failure-paths,data-exposure,permissions | none]
```

---

##### `drift-check`

Finds what still believes the state a change removed:

- **Removed names**: `removed_names.py` lists definitions the diff removed or renamed (functions, classes, keys and fields, flags, env vars, Terraform blocks, headings, files) and every remaining mention. The model then sorts each mention: stale doc, misleading comment, possible dead reference, or expected.
- **Workflow path filters**: `workflow_paths.py` finds files a GitHub workflow uses, directly or through a called workflow, that its own `paths:` filter won't run for.

Neither script hardcodes a repo layout: a token counts as a path only if it names a tracked file or folder. Data, lock and binary files are never read, and the project's off-limits paths go in with `--exclude`. The scripts need Python 3 and PyYAML.

```
/drift-check [PR number | branch | base..head]
```

---

##### `ready-check`

Says whether a ticket can go to an implementer subagent of a given model without that model making design calls or inventing facts. It reads the whole ticket, comments included, and checks every claim against the code. Any set the ticket names (stores, callers, stacks) it rebuilds from its source. Then it lists the decisions still open, each with a recommendation and whose call it is. It ends with a verdict and changes nothing.

```
/ready-check <ticket> [sonnet | haiku | opus]
```

The model defaults to `sonnet`. A run on a mid-sized ticket took about 140k tokens and 8 minutes.

---

##### `test-review`

Checks whether a change's tests would fail if the behavior they cover broke. It works in a scratch worktree: it lists each rule the diff adds or changes, breaks each one twice (removes it, then miswires it), runs the related tests, and reports every break that no test catches. It also reads the new assertions for expected values built with the code under test, text matched anywhere in a row, and counts that don't check which items.

Run it after `/code-review`, which looks for bugs in the code rather than gaps in the tests:

```
/test-review [PR number | branch | base..head] [max-breaks]
```

`max-breaks` defaults to 20. Each break is a test run, so a review costs several minutes. For Python it runs the tests against the scratch tree's own source, since a shared venv's editable install can point at another checkout.

---

## Roadmap / Ideas

Codex wrappers for the skills are in [codex/](codex/README.md), following the
[plan for using the skills in Codex](docs/agent-portability-plan.md). They haven't
been run in Codex itself yet.

This repo is intentionally open-ended. Some directions it could grow:

- **Other Claude hooks** — PostToolUse, Notification, Stop
- **Other AI platforms** — Cursor rules, Copilot config, platform-agnostic prompt utilities
- **Prompt libraries** — Reusable system prompts or task templates
- **MCP utilities** — Helpers for building or debugging MCP servers

## Contributing

This is a personal tools repo. If something here is useful to you, feel free to adapt it.

## License

MIT
