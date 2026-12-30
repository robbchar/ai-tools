# ai-tools

Every file I use to configure or extend AI coding tools, mainly [Claude Code](https://code.claude.com/docs) with wrappers for Codex: global rules, settings, agents, commands, skills, hooks and mods.

My Linux desktop setup is a separate repo, linux-setup. It clones this one and runs its installer.

## Install

```bash
bash install.sh --dry-run   # see what it would link
bash install.sh             # link it into ~/.agents, ~/.claude and ~/.codex
```

Anything already in the way moves to `~/.dotfiles-backup/`. To take a single tool instead, copy or symlink it as its section below says.

## Structure

```
ai-tools/
├── install.sh         links everything into ~
├── global/AGENTS.md   rules for every agent in every project
├── claude/
│   ├── settings.json  permissions, hooks, env
│   ├── agents/        subagents
│   ├── commands/      slash commands
│   ├── skills/        skills
│   ├── hooks/         scripts settings.json runs
│   ├── mods/          Claude Code plugins
│   └── wt/            lists worktrees with live sessions
└── codex/             Codex wrappers for the review skills
```

## Claude

### Agents

Subagent definitions that Claude hands work to; you don't call them yourself. Install one by copying or symlinking its file into `~/.claude/agents/`.

- **`Explore`**: read-only codebase exploration on a cheaper model than the built-in one. Answers "where is X" and "how is Y wired" with `file:line` anchors, never file contents.
- **`diff-reviewer`**: a cold review of a change set by a reviewer that doesn't know why the code was written that way. Reports findings only as concrete failure scenarios.
- **`sleuth`**: reproduces a failing build, test or command in its own worktree and narrows it to a cause. Returns the diagnosis and a suggested fix, not the fix.
- **`test-runner`**: runs tests, lint and typecheck after a change and reports only the failures.

### Commands

- **`/git-remote`**: creates the GitHub remote, once the repo has a real README, license and contributing guide.
- **`herdr-agent-state.sh`** (SessionStart): not in this repo. Herdr installs and updates it: `herdr integration install claude`.

### Hooks

`claude/settings.json` runs these. See the [hooks documentation](https://code.claude.com/docs/en/hooks).

- **`quiet_flags.py`** (PreToolUse): adds a quiet reporter to Vitest and a 30-commit limit to a bare `git log`. Leaves ranges and path lists alone.
- **`subagent_log.py`** (SubagentStop): logs how much each subagent returned to the parent. `subagent_report.py` summarizes the log.
- **`precompact_summary_instructions.md`** and **`postcompact_reminder.md`**: what a compaction must keep, and what to do right after one. `test_compaction_contract.py` checks that both use the same heading and fit the 10,000-character cap on hook output.
- **`memory_lint_hook.py`** (PostToolUse): see `memory-upkeep` below.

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

A full review is `/code-review`, `/test-review`, `/drift-check` and a cold pass, then `/challenge-review` over what they found. A `deep` one can add `/outside-review`, a reviewer from another vendor. `/full-review` runs that flow in one command.

---

##### `full-review`

Runs the review flow in one command: the finders in parallel (`/test-review`, `/drift-check` and a cold pass as background subagents while `/code-review` runs), then `/challenge-review` over everything they found. The cold pass is a fresh reviewer that gets one prompt, [cold-prompt.md](claude/skills/full-review/cold-prompt.md): find what breaks, and prove it by running the code. Every finding is labeled P1–P4 (see `challenge-review`), and it ends with a fix list grouped by those labels, so you can answer "fix them all" or "post the P1s and P2s". It changes nothing until you pick. Every report is saved to a scratch folder as it's written, so a compaction in the middle of a long review doesn't lose findings.

```
/full-review [PR number | branch | base..head] [quick | standard | deep]
```

| Level | Runs | Roughly |
|---|---|---|
| `quick` | a small, obvious change: `/code-review` (medium), then the audit | ~200–250k tokens, ~15–20 min |
| `standard` (default) | anything complex: `/code-review` at xhigh, `/test-review`, the cold pass, and `/drift-check` when the diff removes or renames something or touches workflows | ~500–600k tokens, ~30–35 min |
| `deep` | auth, permissions, money, infrastructure, service endpoints and jobs, or removals: also `/drift-check` every time, the four focus passes, and `/outside-review` if you've turned it on for the project | ~1M+ tokens, ~35–45 min |

The figures are for a PR of about 1,500 changed lines, estimated from timed runs of each part rather than an end-to-end run; a small PR takes roughly half as long. The cold pass is about 115–130k of the tokens, and the operations pass 110–155k. The finders run in parallel, so a level takes about as long as its slowest finder plus the audit, which grows with the number of findings it has to check. The outside reviewer isn't in these figures: at the example's settings it can take up to 35 minutes, so it may be the slowest.

---

##### `outside-review`

Asks an AI CLI from another vendor to review a change, using the same prompt as the cold pass. `/full-review deep` runs it with the other finders, or run it alone:

```
/outside-review [PR number | branch | base..head]
```

It reports only what that reviewer found, each finding tagged unverified until `/challenge-review` checks it. The skill leaves out the paths that your CLAUDE.md, AGENTS.md and Claude Code `Read` deny rules put off limits. If a rule there isn't about a path, such as "no file with customer data" or "don't share this code", it sends nothing until you answer for that rule. Finding the rules is the model's job, so put anything that must never leave in the config's `exclude` as well.

It needs Linux and [bubblewrap](https://github.com/containers/bubblewrap); on other systems an enabled project reports `did_not_run` and sends nothing.

**Is it worth keeping?** A `deep` report has a line, "Only the outside reviewer found: …". If five in a row say "none", not counting incomplete runs, turn it off by removing the project's entry.

**It's off until you turn it on for a project.** Copy [config.example.json](claude/skills/outside-review/config.example.json) to `~/.config/ai-tools/outside-review.json`, then fill in the model and the project's main checkout. Its worktrees use the same entry. That entry is your OK to send the project's code to that vendor on every run, so first check your employer's rules and the vendor's data-use setting.

The skill runs `outside_review.py`, which you can also run by hand. It doesn't read CLAUDE.md, so pass those paths with `--exclude`:

```bash
python3 ~/.claude/skills/outside-review/outside_review.py --repo . --base "$(git merge-base origin/main HEAD)" --head HEAD --out /tmp/outside-review
```

`result.json` in the output folder says what happened, and `review.md` holds the reply. Only you can open that folder:

| Status | Means |
|---|---|
| `ran` | the reviewer ran commands and finished its reply |
| `incomplete` | it replied, but couldn't run commands or was cut off |
| `did_not_run` | no review; `reason` says why. If the CLI had started, the code may still have been sent. It never falls back to running without the sandbox |
| `off` | the project has no entry in your config |

The output folder's `scratch/` holds files the reviewer wrote, so read them before you run them, and don't run git there: any `.git` is left out, but a bare repo isn't, and its settings can run commands on your machine.

The example's other settings:

| Setting | What it does |
|---|---|
| `setup` | commands to run first, such as installing packages. They share 10 minutes; if one fails, the review goes ahead without them. Any repo they clone into the copy or scratch folder loses its `.git` |
| `test_notes` | how to run the tests. It's added to the prompt |
| `ro_binds`, `path` | extra folders the sandbox can read, and folders to add to its `PATH`. Node installed under your home folder needs both |
| `timeout_minutes` | how long the CLI gets, not counting setup |
| `pass_env` | variables to pass to the CLI, such as an API key. Their values are replaced with `[redacted]` wherever they appear in the saved output |
| `plain_env` | variables to pass that aren't secret, such as a region or `1`. Their values stay in the output, so they can't garble the review |
| `home_files` | files to create in the sandbox's empty home folder. `agy` needs the one shown to find its login |

**What the vendor can see:** the prompt, and every tracked file at both commits, not only the changed ones. Left out are `.env*`, `*.env`, `*.tfvars`, `*.tfstate`, `*.tfstate.*`, `*.pem`, `*.key`, `*.p12`, `*.pfx`, `*.jks`, `*.parquet`, `*.csv`, `*.jsonl`, and whatever you add with `exclude` or `--exclude`. A pattern without a slash matches a name at any depth; one with a slash is a path from the repo root. The run stops if a file looks like it holds a key or token, but that check only knows common formats and skips JWTs.

An exclusion that matches no file stops the run before anything is sent, since it may be a typo. Correct it, or, if git just doesn't track that path, repeat the pattern with `--allow-unmatched`. Braces don't work: write `*.{xlsx,db}` as two patterns.

**What the sandbox allows:** the CLI gets the copy, an empty home folder, a scratch folder, and read-only `/usr` and `ro_binds`. Some things stay exposed:

- **Network.** The CLI needs it, so it can also reach dev servers on your machine and your local network. `setup` commands have it too.
- **Some desktop services**, such as D-Bus, through Linux's abstract sockets, which come with the network.
- **Your keyring**, if `dbus_talk` lists `org.freedesktop.secrets`: the CLI can ask for any password saved there, not only its own. Setup commands don't get that access themselves, but they share the copy and home folder with the CLI. Code they install, such as a tool in `node_modules`, can use the CLI's keyring access and `pass_env` values if the CLI runs it later. Before the CLI starts, the script restores the copy's own `.git`, deletes any other `.git` in the copy or scratch folder, and resets `~/.gitconfig` and `~/.config/git` to what `home_files` sets. If it can't, the review doesn't run. That doesn't cover everything: setup can still leave a `.gitattributes` that hides part of the diff, turn a subfolder into a bare git repo with settings of its own, or link the copy to a repo in the home folder. So only run setup commands you trust.
- **`pass_env` and `plain_env` values and `ro_binds` folders**, by design. `ro_binds` refuses your home folder itself, but a folder inside it shows its full path, username included.
- **Basic facts about the machine**, such as the kernel's boot options, which can include a disk ID. Hiding them would stop `agy`'s own sandbox from starting.

Your username, hostname and project path are otherwise hidden, unless your `TMPDIR` is inside your home folder.

`agy --sandbox` is there to block the network for commands the model runs. Check that any other CLI you add does the same.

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

- **Focus passes**, one subagent each for failure paths, data exposure, permissions, and operations (limits, scale, cold starts, and routes that disagree about shared data). Each must list every item in scope (each operation, sink or API call) and give an outcome for every one, so it can't stop after its first few finds.
- **One scale**: every finding is labeled P1 (wrong data, a security hole, an outage), P2 (wrong behavior a user or operator will hit), P3 (low impact) or P4 (nit). `/test-review` and `/drift-check` rate on it too.
- **An evidence bar**: a P1 or P2 finding needs a repro that was actually run, or a code change no test caught. Otherwise it's capped at P3 and tagged unverified. A size limit also needs proof that real data gets that big.
- **An audit round**: a fresh subagent gets the findings numbered, with no reviewer names, and confirms or refutes each one, checks each proposed fix, and reconsiders dismissed findings. Repro files the finders saved are read, then handed to it.

Every subagent works in a scratch worktree, so it can't read plans or notes left in your own tree.

```
/challenge-review [PR number | branch | base..head] [failure-paths,data-exposure,permissions,operations | none]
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

##### Other skills

- **`design-aesthetic`**: my UI preferences: density, motion, color, components.
- **`firebase`**: rules for the shared Firebase project my personal apps live in.
- **`github`**: commit, branch, issue and PR conventions.
- **`security-web`**: security traps specific to React/Vite, Firebase and MySQL.

---

## Roadmap / Ideas

Codex wrappers for the skills are in [codex/](codex/README.md). They haven't been
run in Codex itself yet.

This repo is intentionally open-ended. Some directions it could grow:

- **Other AI platforms** — Cursor rules, Copilot config, platform-agnostic prompt utilities
- **Prompt libraries** — Reusable system prompts or task templates
- **MCP utilities** — Helpers for building or debugging MCP servers

## Contributing

This is a personal tools repo. If something here is useful to you, feel free to adapt it.

## License

MIT
