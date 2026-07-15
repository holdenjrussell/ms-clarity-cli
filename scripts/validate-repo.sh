#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

python3 scripts/scan-public-safety.py
python3 scripts/validate-skill.py skills/microsoft-clarity
python3 scripts/audit-source-parity.py --portable-only >/dev/null

while IFS= read -r script; do
  bash -n "$script"
done < <(find scripts examples skills -type f -name '*.sh' -print)

if command -v uv >/dev/null 2>&1; then
  uv run --extra dev ruff check .
  uv run --extra dev pytest -q
  uv build
else
  python3 -m ruff check .
  python3 -m pytest -q
  python3 -m build
fi

echo "Repository validation passed."
