#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TMP_ROOT="$(mktemp -d)"
trap 'rm -rf "$TMP_ROOT"' EXIT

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
  uv venv --python '>=3.10' "$TMP_ROOT/venv" >/dev/null
  uv pip install --quiet --python "$TMP_ROOT/venv/bin/python" "$REPO_ROOT"
else
  PYTHON_BIN="$(find_supported_python || true)"
  if [[ -z "$PYTHON_BIN" ]]; then
    echo "ERROR: Python 3.10 or newer is required for the clean-home smoke test." >&2
    exit 1
  fi
  "$PYTHON_BIN" -m venv "$TMP_ROOT/venv"
  "$TMP_ROOT/venv/bin/python" -m pip install --quiet "$REPO_ROOT"
fi

export HOME="$TMP_ROOT/home"
export XDG_CONFIG_HOME="$TMP_ROOT/config"
export CODEX_HOME="$TMP_ROOT/codex"
export PATH="$TMP_ROOT/venv/bin:$PATH"
mkdir -p "$HOME"

DB_PASSWORD="synthetic-db-password"
printf '%s' 'synthetic-token-for-smoke-test' | ms-clarity configure \
  --non-interactive \
  --brand 'Example | Unicode Client' \
  --database-url "postgresql://example:${DB_PASSWORD}@127.0.0.1:6543/clarity" \
  --token-stdin >/dev/null

CONFIG_OUTPUT="$(ms-clarity config show)"
if [[ "$CONFIG_OUTPUT" == *"synthetic-token-for-smoke-test"* ]]; then
  echo "ERROR: config output exposed the token." >&2
  exit 1
fi
if [[ "$CONFIG_OUTPUT" == *"synthetic-db-password"* ]]; then
  echo "ERROR: config output exposed the database password." >&2
  exit 1
fi

ms-clarity doctor --skip-database >/dev/null
ms-clarity mcp-check >/dev/null
ms-clarity agent-config codex >/dev/null
"$REPO_ROOT/scripts/install-skill.sh" --target codex >/dev/null

if [[ ! -f "$CODEX_HOME/skills/microsoft-clarity/SKILL.md" ]]; then
  echo "ERROR: clean-home skill install failed." >&2
  exit 1
fi
if find "$CODEX_HOME/skills/microsoft-clarity" -type l -print -quit | grep -q .; then
  echo "ERROR: clean-home skill install created a symlink." >&2
  exit 1
fi

echo "Clean-home smoke test passed."
