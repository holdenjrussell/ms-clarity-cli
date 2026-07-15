#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SOURCE_SKILL="$REPO_ROOT/skills/microsoft-clarity"
DRY_RUN=0
TARGETS=()

usage() {
  echo "Usage: $0 [--dry-run] [--target codex|hermes|claude]..."
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    --target)
      [[ $# -ge 2 ]] || { usage >&2; exit 2; }
      TARGETS+=("$2")
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "ERROR: unknown argument: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

if [[ ${#TARGETS[@]} -eq 0 ]]; then
  TARGETS=(codex)
fi

target_path() {
  case "$1" in
    codex)
      echo "${CODEX_HOME:-$HOME/.codex}/skills/microsoft-clarity"
      ;;
    hermes)
      echo "${HERMES_HOME:-$HOME/.hermes}/skills/microsoft-clarity"
      ;;
    claude)
      echo "${CLAUDE_HOME:-$HOME/.claude}/skills/microsoft-clarity"
      ;;
    *)
      echo "ERROR: unsupported target: $1" >&2
      return 2
      ;;
  esac
}

for target in "${TARGETS[@]}"; do
  destination="$(target_path "$target")"
  echo "Skill target ($target): $destination"
  if [[ "$DRY_RUN" == "1" ]]; then
    continue
  fi
  mkdir -p "$(dirname "$destination")"
  if [[ -d "$destination" ]] && diff -qr "$SOURCE_SKILL" "$destination" >/dev/null 2>&1; then
    echo "Skill already current: $destination"
    continue
  fi
  if [[ -e "$destination" ]]; then
    timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
    backup="${destination}.backup.${timestamp}.$$"
    mv "$destination" "$backup"
    echo "Backed up existing skill: $backup"
  fi
  cp -R "$SOURCE_SKILL" "$destination"
  chmod 755 "$destination"/scripts/*.sh
  if find "$destination" -type l -print -quit | grep -q .; then
    echo "ERROR: installed skill contains a symlink." >&2
    exit 1
  fi
  echo "Installed skill: $destination"
done
