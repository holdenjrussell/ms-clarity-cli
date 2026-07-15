#!/usr/bin/env bash
set -euo pipefail

if ! command -v ms-clarity >/dev/null 2>&1; then
  echo "ERROR: ms-clarity is not on PATH." >&2
  exit 1
fi

if [[ "${CLARITY_STATUS_ONLY:-0}" == "1" ]]; then
  exec ms-clarity warehouse status
fi

MAX_CALLS="${CLARITY_WAREHOUSE_MAX_CALLS:-9}"
INSIGHT_CALLS="${CLARITY_WAREHOUSE_INSIGHT_CALLS:-6}"
RECORDING_DAYS="${CLARITY_WAREHOUSE_RECORDING_DAYS:-30}"

exec ms-clarity warehouse backfill \
  --days "$RECORDING_DAYS" \
  --max-calls "$MAX_CALLS" \
  --insight-calls "$INSIGHT_CALLS"
