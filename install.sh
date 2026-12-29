#!/usr/bin/env bash
# Link this repo's AI config into ~. Safe to re-run; changes only what's missing.
#
#   bash install.sh             link everything
#   bash install.sh --dry-run   show what would change
#
# Anything already in the way moves to ~/.dotfiles-backup/<timestamp>/.
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
backup="$HOME/.dotfiles-backup/$(date +%Y%m%d-%H%M%S)"
dry=0
case "${1:-}" in
  "") ;;
  -n|--dry-run) dry=1 ;;
  *) echo "usage: bash install.sh [--dry-run]" >&2; exit 2 ;;
esac

run() { if [[ $dry == 1 ]]; then echo "  [dry-run] $*"; else "$@"; fi; }

already=0
link() { # link SRC DEST
  local src="$1" dest="$2" rel="${2#"$HOME"/}"
  if [[ -L "$dest" && "$(readlink -f "$dest")" == "$(readlink -f "$src")" ]]; then
    already=$((already + 1))
    return 0
  fi
  if [[ -e "$dest" || -L "$dest" ]]; then
    run mkdir -p "$(dirname "$backup/$rel")"
    run mv "$dest" "$backup/$rel"
    echo "  moved existing ~/$rel to $backup/"
  fi
  run mkdir -p "$(dirname "$dest")"
  run ln -s "$src" "$dest"
  echo "  linked ~/$rel"
}

link "$repo/global/AGENTS.md" "$HOME/.agents/AGENTS.md"
# Omarchy makes this link itself; elsewhere Claude Code needs it.
if [[ ! -e "$HOME/.claude/CLAUDE.md" && ! -L "$HOME/.claude/CLAUDE.md" ]]; then
  run mkdir -p "$HOME/.claude"
  run ln -s "$HOME/.agents/AGENTS.md" "$HOME/.claude/CLAUDE.md"
  echo "  linked ~/.claude/CLAUDE.md"
fi

# Each file, except the skills (whole folders) and the mods (loaded by path).
while IFS= read -r -d '' f; do
  link "$f" "$HOME/.claude/${f#"$repo"/claude/}"
done < <(find "$repo/claude" \( -path "$repo/claude/skills" -o -path "$repo/claude/mods" \
  -o -name __pycache__ -o -name .pytest_cache \) -prune -o -type f -print0 | sort -z)
for d in "$repo"/claude/skills/*/; do d="${d%/}"; link "$d" "$HOME/.claude/skills/${d##*/}"; done
for d in "$repo"/codex/skills/*/; do d="${d%/}"; link "$d" "$HOME/.codex/skills/${d##*/}"; done
echo "  $already links already in place"

# Broken links to files that have since moved or left this repo.
while IFS= read -r -d '' l; do
  if [[ ! -e "$l" && "$(readlink "$l")" == "$repo"/* ]]; then
    run rm "$l"
    echo "  removed broken link ~/${l#"$HOME"/}"
  fi
done < <(find "$HOME/.claude" "$HOME/.codex/skills" -maxdepth 2 -type l -print0 2>/dev/null)
