#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
PORTABLE_CHECKS: dict[str, tuple[tuple[str, str], ...]] = {
    "secure-token-configuration": (
        ("src/ms_clarity_cli/cli.py", "configure_command"),
        ("src/ms_clarity_cli/config.py", "CLARITY_API_TOKEN"),
    ),
    "mcp-wrapper": (
        ("src/ms_clarity_cli/cli.py", "mcp_command"),
        ("skills/microsoft-clarity/scripts/mcp-wrapper.sh", "ms-clarity mcp"),
    ),
    "mcp-discovery": (
        ("src/ms_clarity_cli/mcp_check.py", "query-analytics-dashboard"),
        ("src/ms_clarity_cli/mcp_check.py", "list-session-recordings"),
        ("src/ms_clarity_cli/mcp_check.py", "query-documentation-resources"),
    ),
    "raw-first-warehouse": (
        ("src/ms_clarity_cli/warehouse.py", "reserve_response"),
        ("src/ms_clarity_cli/warehouse.py", "api_responses"),
        ("src/ms_clarity_cli/warehouse.py", "metric_rows"),
        ("src/ms_clarity_cli/warehouse.py", "recording_samples"),
        ("src/ms_clarity_cli/warehouse.py", "sync_runs"),
    ),
    "insight-sync": (("src/ms_clarity_cli/warehouse.py", "fetch_insights"),),
    "recording-sync": (("src/ms_clarity_cli/warehouse.py", "fetch_recordings"),),
    "combined-backfill": (("src/ms_clarity_cli/warehouse.py", "backfill"),),
    "status-and-budget": (
        ("src/ms_clarity_cli/warehouse.py", "remaining_call_budget"),
        ("src/ms_clarity_cli/warehouse.py", "calls_recorded_today"),
    ),
    "markdown-report": (("src/ms_clarity_cli/report.py", "build_report"),),
    "agent-workflow": (
        ("skills/microsoft-clarity/SKILL.md", "Default analysis sequence"),
        ("skills/microsoft-clarity/references/cro-workflow.md", "Evidence-backed CRO workflow"),
    ),
}

SOURCE_CHECKS: dict[str, tuple[str, ...]] = {
    "secure-token-configuration": ("CLARITY_API_TOKEN", "configure-clarity-token"),
    "mcp-wrapper": ("clarity-mcp-server", "clarity-mcp-wrapper"),
    "raw-first-warehouse": ("api_responses", "metric_rows", "recording_samples", "sync_runs"),
    "insight-sync": ("fetch_insights",),
    "recording-sync": ("fetch_recordings",),
    "combined-backfill": ("backfill",),
    "status-and-budget": ("calls_recorded_today",),
    "markdown-report": ("clarity_obsidian_index",),
    "agent-workflow": ("rage clicks", "dead clicks", "heatmap"),
}


def portable_results() -> dict[str, bool]:
    results: dict[str, bool] = {}
    for capability, checks in PORTABLE_CHECKS.items():
        results[capability] = all(
            (ROOT / relative_path).is_file()
            and needle in (ROOT / relative_path).read_text(encoding="utf-8")
            for relative_path, needle in checks
        )
    return results


def source_results(source_skill: Path) -> dict[str, bool]:
    if not source_skill.is_dir():
        raise ValueError(f"Source skill directory does not exist: {source_skill}")
    source_text = "\n".join(
        path.read_text(encoding="utf-8", errors="ignore")
        for path in sorted(source_skill.rglob("*"))
        if path.is_file()
    ).lower()
    return {
        capability: all(needle.lower() in source_text for needle in needles)
        for capability, needles in SOURCE_CHECKS.items()
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit portable capability parity with an operational Clarity skill.")
    parser.add_argument("--source-skill", type=Path)
    parser.add_argument("--portable-only", action="store_true")
    args = parser.parse_args()
    if not args.portable_only and args.source_skill is None:
        parser.error("provide --source-skill or --portable-only")

    portable = portable_results()
    source = source_results(args.source_skill) if args.source_skill else {}
    capabilities = sorted(set(portable) | set(source))
    rows = [
        {
            "capability": capability,
            "portable": portable.get(capability, False),
            "source": source.get(capability) if source else None,
        }
        for capability in capabilities
    ]
    ok = all(row["portable"] and (row["source"] is not False) for row in rows)
    print(json.dumps({"ok": ok, "capabilities": rows}, indent=2, sort_keys=True))
    return 0 if ok else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc
