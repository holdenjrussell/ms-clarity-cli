from __future__ import annotations

import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ms_clarity_cli.config import Settings
from ms_clarity_cli.warehouse import Warehouse


def markdown_cell(value: Any) -> str:
    if value is None:
        return ""
    return str(value).replace("\n", " ").replace("|", "\\|")


def markdown_table(headers: list[str], rows: list[list[Any]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    lines.extend("| " + " | ".join(markdown_cell(value) for value in row) + " |" for row in rows)
    return "\n".join(lines)


def build_report(settings: Settings, warehouse: Warehouse) -> str:
    status = warehouse.status()
    latest_rows: list[Any] = []
    bucket_rows: list[Any] = []
    metric_rows: list[Any] = []
    if status["initialized"]:
        with warehouse.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT request_kind,
                       coalesce(bucket, array_to_string(dimensions, ',')) AS pull,
                       status_code,
                       row_count,
                       fetched_at
                FROM {warehouse.qschema}.api_responses
                ORDER BY id DESC
                LIMIT 10
                """
            )
            latest_rows = list(cur.fetchall())
            cur.execute(
                f"""
                SELECT bucket,
                       count(*) AS recordings,
                       count(recording_url) AS with_player_url,
                       min(session_start) AS earliest_session,
                       max(session_start) AS latest_session
                FROM {warehouse.qschema}.recording_samples
                GROUP BY 1
                ORDER BY recordings DESC
                """
            )
            bucket_rows = list(cur.fetchall())
            cur.execute(
                f"""
                SELECT metric_name, count(*) AS rows
                FROM {warehouse.qschema}.metric_rows
                GROUP BY 1
                ORDER BY rows DESC
                """
            )
            metric_rows = list(cur.fetchall())

    generated_at = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    latest_table = markdown_table(
        ["Kind", "Pull", "Status", "Rows", "Fetched"],
        [[row[0], row[1], row[2], row[3], row[4]] for row in latest_rows],
    )
    bucket_table = markdown_table(
        ["Bucket", "Recordings", "Player URLs", "Earliest", "Latest"],
        [[row[0], row[1], row[2], row[3], row[4]] for row in bucket_rows],
    )
    metric_table = markdown_table(
        ["Metric", "Rows"],
        [[row[0], row[1]] for row in metric_rows],
    )
    schema = warehouse.schema
    yaml_brand_name = settings.brand_name.replace('"', '\\"')
    remaining_budget = status["local_budget_remaining_assuming_no_external_calls"]
    return f"""---
title: "Microsoft Clarity Source Contract"
client: "{yaml_brand_name}"
updated: "{generated_at}"
tags:
  - microsoft-clarity
  - cro
  - ux
---

# Microsoft Clarity Source Contract

This note describes the local Microsoft Clarity evidence warehouse for {settings.brand_name}.

## Data contract

- MCP server: Microsoft Clarity MCP through `ms-clarity mcp`.
- Warehouse schema: `{schema}`.
- Local attempts recorded today: {status['calls_recorded_today']}.
- Local call budget remaining, excluding calls made elsewhere: {remaining_budget}.
- Raw API responses are stored before derived rows.
- Tokens and database credentials are not included in this report.

## Warehouse tables

| Table | Purpose | Rows |
| --- | --- | --- |
| `{schema}.api_responses` | Raw API responses with request metadata. | Not summarized separately |
| `{schema}.metric_rows` | Flattened dashboard metrics and dimensions. | {status['metric_rows']} |
| `{schema}.recording_samples` | Focused recording samples by friction bucket. | {status['recording_samples']} |
| `{schema}.sync_runs` | Sync status, call counts, and errors. | See recent runs |

## Latest pulls

{latest_table}

## Recording buckets

{bucket_table}

## Metrics indexed

{metric_table}

## Agent workflow

1. Start with aggregate warehouse metrics by URL, device, source, campaign, browser, and country.
2. Cluster repeated friction signals before opening individual recordings.
3. Select a small representative replay sample for repeated patterns or hard bugs.
4. Capture the filter, date, page, and device context with every heatmap export.
5. Convert confirmed patterns into specific fixes or experiments with evidence counts.

## Recommendation contract

```text
Finding:
Evidence:
Affected surface:
Likely cause:
Fix/test:
Priority:
Replay links:
```

## Useful local queries

```sql
select request_kind, status_code, row_count, fetched_at
from {schema}.api_responses
order by id desc
limit 20;
```

```sql
select bucket, count(*) as recordings, count(recording_url) as with_urls
from {schema}.recording_samples
group by 1
order by recordings desc;
```
"""


def write_report(path: Path, contents: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent, text=True)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(contents)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, path)
    finally:
        if os.path.exists(temporary_name):
            os.unlink(temporary_name)
    return path
