#!/usr/bin/env bash
set -euo pipefail

if ! command -v ms-clarity >/dev/null 2>&1; then
  echo "ERROR: ms-clarity is not installed. Run this repository's scripts/bootstrap.sh first." >&2
  exit 1
fi

exec ms-clarity warehouse "$@"
