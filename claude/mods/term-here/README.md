# term-here

Claude Code mod: open a terminal at the directory the model is working in right now.

- **Band above the prompt:** `cwd: <path>  [ Terminal ] [ Copy ]`
- **`/term`:** opens a terminal there. It picks launchers by the platform Claude Code runs on, tries them in order, and uses the first one that starts. To change the preference, reorder the lists in `hooks/register.tsx`.
  - **Linux:** Omarchy's default terminal, the same one Super+Return opens (`omarchy-launch-terminal`), then the freedesktop default terminal (`xdg-terminal-exec`) on other distros. The terminal is detached, so it stays open after the command returns.
  - **Windows:** Windows Terminal with its "Git Bash" profile (same window as the pinned shortcut), then Git's own Git Bash window, then a PowerShell window, then Windows Terminal's default profile.
  - **WSL:** a new tab in Windows Terminal's "Ubuntu" profile, then the Windows launchers. The path to `wt.exe` includes the Windows user name, so change `WSL_LAUNCHER` on another machine.
  - **macOS:** Terminal.app.
- **`/cwd`:** copies the path to the clipboard, so you can `cd` there in the built-in terminal panel.

The path is re-read after every Bash call, because a foreground `cd` is what moves the session's directory.

## Load it in the desktop app

Add this to the `env` block of `~/.claude/settings.json`, using the path to this folder. On Linux:

```json
"env": {
  "CLAUDE_CODE_PLUGIN_DIRS": "~/Projects/ai-tools/claude/mods/term-here",
  "CLAUDE_CODE_PLUGIN_DIR_WATCH": "1"
}
```

On Windows, use the absolute Windows path, such as `C:\\Users\\Admin\\Projects\\ai-tools\\claude\\mods\\term-here`.

New Code sessions pick it up. `CLAUDE_CODE_PLUGIN_DIR_WATCH=1` makes edits to the mod hot-reload in open sessions. To load several plugin folders, separate them with `;` on Windows or `:` on Linux and WSL. Under WSL, use the path to a clone inside the Linux filesystem, such as `~/Projects/ai-tools/claude/mods/term-here`.

## Develop

```
claude plugin validate .
claude plugin test .
```
