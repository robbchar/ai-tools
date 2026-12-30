# CLAUDE.md

Context for Claude sessions working in this repo.

## What this repo is for

**ai-tools is the one home of every file that configures or extends an AI
coding tool**: global rules, settings, agents, commands, skills, hooks, mods,
statuslines and Codex wrappers. `install.sh` links them into `~/.agents`,
`~/.claude` and `~/.codex`.

It is not for anything else about the machine. Shell, git, desktop, packages and
apps belong in **linux-setup** (`~/Projects/linux-setup`), which tracks the
current Linux install. Its `ai-tools` step clones this repo and runs `install.sh`.

**Which repo?** If the file would still matter on another OS running Claude Code
or Codex, it goes here. If it would still matter with no AI tool installed, it
goes in linux-setup. The `wt` shell function is there; the `wt.py` it calls,
which reads Claude Code's session files, is here.

## Layout

```
install.sh            links everything below into ~; safe to re-run; --dry-run
global/AGENTS.md      rules every agent loads in every project (~/.agents/AGENTS.md)
claude/settings.json  Claude Code settings: permissions, hooks, env
claude/agents/        subagents
claude/commands/      slash commands
claude/skills/        skills, one folder each
claude/hooks/         scripts and text that settings.json runs
claude/mods/          Claude Code plugins, loaded through CLAUDE_CODE_PLUGIN_DIRS
claude/wt/            wt.py: which worktrees have live Claude Code sessions
codex/skills/         Codex wrappers around the Claude skills
```

This file is about this repo only. Rules for all projects go in `global/AGENTS.md`.

## Rules

1. **Edits are live.** `~/.claude` links here, so a saved file, or a branch
   switch, changes every new session at once. After adding, moving or deleting a
   file, run `bash install.sh`.
2. **Edit here, never in `~/.claude`.**
3. **This repo is public.** No keys, client details or personal notes. The `you`
   and `linear-issues` skills and all auto-memory stay untracked in `~/.claude`.
4. **Keep allow rules narrow.** In auto mode an allow rule skips the safety
   classifier. Don't allow commands that can push, merge, upload or delete.
5. **Don't contradict `global/AGENTS.md`** in a skill or command. When a rule
   there changes, grep the skills and commands for the old one.
6. **Name models by alias** (`haiku`, `sonnet`, `opus`), not by version.
7. **Update `README.md`** when a tool is added, removed or changes behavior.

## Checking your work

```bash
bash -n install.sh && bash install.sh --dry-run
python3 -m json.tool claude/settings.json >/dev/null
python3 -m py_compile claude/hooks/*.py
(cd claude/skills/memory-upkeep && python3 -m pytest -q)
(cd claude/skills/outside-review && python3 -m pytest -q)
```
