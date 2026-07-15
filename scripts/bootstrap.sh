#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DRY_RUN=0
TARGET_ARGS=()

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
      TARGET_ARGS+=(--target "$2")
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

if [[ ${#TARGET_ARGS[@]} -eq 0 ]]; then
  TARGET_ARGS=(--target codex)
fi

if ! command -v npx >/dev/null 2>&1; then
  echo "ERROR: Node.js with npx is required for the Microsoft Clarity MCP server." >&2
  exit 1
fi

if [[ "$DRY_RUN" == "1" ]]; then
  echo "Would install the ms-clarity CLI from: $REPO_ROOT"
  "$REPO_ROOT/scripts/install-skill.sh" --dry-run "${TARGET_ARGS[@]}"
  echo "Would leave credentials, runtime config, database setup, and scheduling unchanged."
  exit 0
fi

find_supported_python() {
  local candidate
  for candidate in "${PYTHON:-}" python3.14 python3.13 python3.12 python3.11 python3.10 python3; do
    [[ -n "$candidate" ]] || continue
    if command -v "$candidate" >/dev/null 2>&1 \
      && "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
      command -v "$candidate"
      return 0
    fi
  done
  return 1
}

if command -v uv >/dev/null 2>&1; then
  uv tool install --python '>=3.10' --force "$REPO_ROOT"
else
  PYTHON_BIN="$(find_supported_python || true)"
  if [[ -z "$PYTHON_BIN" ]]; then
    echo "ERROR: Python 3.10 or newer is required." >&2
    exit 1
  fi
  if command -v pipx >/dev/null 2>&1; then
    pipx install --python "$PYTHON_BIN" --force "$REPO_ROOT"
  else
    VENV_PATH="${MS_CLARITY_VENV:-$HOME/.local/share/ms-clarity/venv}"
    "$PYTHON_BIN" -m venv "$VENV_PATH"
    "$VENV_PATH/bin/python" -m pip install --upgrade pip
    "$VENV_PATH/bin/python" -m pip install "$REPO_ROOT"
    mkdir -p "$HOME/.local/bin"
    ln -sfn "$VENV_PATH/bin/ms-clarity" "$HOME/.local/bin/ms-clarity"
    echo "Installed CLI wrapper at $HOME/.local/bin/ms-clarity"
    echo "Ensure $HOME/.local/bin is on PATH."
  fi
fi

"$REPO_ROOT/scripts/install-skill.sh" "${TARGET_ARGS[@]}"

if command -v ms-clarity >/dev/null 2>&1; then
  ms-clarity --version
else
  echo "WARNING: installation completed, but ms-clarity is not visible on the current PATH." >&2
fi

echo "Next: run ms-clarity configure, then ms-clarity doctor."
