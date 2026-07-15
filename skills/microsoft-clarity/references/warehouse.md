# Warehouse and call budgets

## Source contract

The warehouse stores every reserved request in `api_responses` before the network call completes. Successful payloads are then modeled into `metric_rows` or `recording_samples`. `sync_runs` records budgets, attempts, successes, status, and errors.

The configured PostgreSQL schema contains:

- `api_responses`: raw request metadata and API payloads
- `metric_rows`: flattened aggregate dashboard metrics and dimension values
- `recording_samples`: focused session samples and raw timelines
- `sync_runs`: run receipts and failure state

## Initialization

```bash
ms-clarity warehouse init
ms-clarity warehouse status
```

Initialization is idempotent. Live syncs use a PostgreSQL advisory lock, so a second process fails closed while another sync is active.

## Call budget

Microsoft Clarity limits Data Export API calls per project. The CLI defaults to a local maximum of ten attempts per UTC day and counts reserved attempts conservatively, including network failures. Calls made from other devices or tools are not visible to the local counter.

Primary source: [Microsoft Clarity Data Export API](https://learn.microsoft.com/en-us/clarity/setup-and-installation/clarity-data-export-api).

For a scheduled run, use at most nine calls and preserve one for investigation:

```bash
ms-clarity warehouse backfill --days 30 --max-calls 9 --insight-calls 6
```

The aggregate export accepts only one, two, or three days per request. A 30-day backfill therefore stores fresh three-day aggregate snapshots while applying the requested window to recording filters.

The aggregate response is limited to 1,000 rows and cannot be paginated. Treat it as a bounded snapshot, not a complete event export.

Do not rerun a failed fetch blindly. Read the recent `sync_runs` and `api_responses` error fields first.

## Analysis queries

Use aggregate and anonymized output. Do not paste raw session payloads into chat.

```sql
select metric_name, count(*)
from clarity.metric_rows
group by 1
order by 2 desc;
```

```sql
select bucket, count(*), count(recording_url)
from clarity.recording_samples
group by 1
order by 2 desc;
```

Replace `clarity` with the configured schema.
