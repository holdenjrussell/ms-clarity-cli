from __future__ import annotations

import json
import re
import uuid
from collections.abc import Iterator
from contextlib import contextmanager, nullcontext
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib import error, parse, request

import psycopg

from ms_clarity_cli.config import Settings, redact_database_url

EXPORT_URL = "https://www.clarity.ms/export-data/api/v1/project-live-insights"
RECORDINGS_URL = "https://clarity.microsoft.com/mcp/recordings/sample"
USER_AGENT = "ms-clarity-cli/0.1"
SCHEMA_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

DIMENSION_PLANS: dict[str, tuple[tuple[str, ...], ...]] = {
    "default": (
        ("URL",),
        ("Device", "URL"),
        ("Source", "Medium", "Campaign"),
        ("Channel", "URL", "Device"),
        ("Browser", "OS", "Device"),
        ("Country/Region", "Device", "URL"),
        ("Campaign", "URL", "Device"),
        ("Source", "URL", "Device"),
        ("Channel", "Source", "Medium"),
    ),
    "compact": (
        ("URL",),
        ("Device", "URL"),
        ("Source", "Medium", "Campaign"),
        ("Browser", "OS", "Device"),
    ),
}

RECORDING_BUCKETS: dict[str, dict[str, Any]] = {
    "mobile-rage-dead": {
        "filters": {
            "deviceType": ["Mobile"],
            "rageClickPresent": True,
            "deadClickPresent": True,
        },
        "sortBy": "SessionClickCount_DESC",
        "count": 250,
    },
    "checkout-exits": {
        "filters": {
            "visitedUrls": [{"url": "checkout", "operator": "contains"}],
            "productPurchases": False,
        },
        "sortBy": "SessionStart_DESC",
        "count": 250,
    },
    "js-errors": {
        "filters": {"javascriptErrors": [""]},
        "sortBy": "SessionStart_DESC",
        "count": 250,
    },
    "low-scroll-mobile": {
        "filters": {
            "deviceType": ["Mobile"],
            "scrollDepth": {"min": 0, "max": 35},
        },
        "sortBy": "SessionStart_DESC",
        "count": 250,
    },
}


class WarehouseError(RuntimeError):
    """Base exception for warehouse operations."""


class BudgetExhausted(WarehouseError):
    """Raised when the locally tracked call budget is exhausted."""


class SyncAlreadyRunning(WarehouseError):
    """Raised when another warehouse sync holds the advisory lock."""


def validate_schema(schema: str) -> str:
    if not SCHEMA_PATTERN.fullmatch(schema):
        raise WarehouseError(
            "Schema must start with a letter or underscore and contain only letters, numbers, or underscores."
        )
    return schema


def quote_ident(identifier: str) -> str:
    validate_schema(identifier)
    return f'"{identifier}"'


def json_compact(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso_z(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def dimension_sets_for_plan(plan: str) -> list[tuple[str, ...]]:
    if plan not in DIMENSION_PLANS:
        raise WarehouseError(f"Unknown dimension plan {plan!r}. Options: {', '.join(sorted(DIMENSION_PLANS))}")
    return list(DIMENSION_PLANS[plan])


def parse_dimension(raw: str) -> tuple[str, ...]:
    dimensions = tuple(item.strip() for item in raw.split(",") if item.strip())
    if not 1 <= len(dimensions) <= 3:
        raise WarehouseError("Each dimension set must contain between one and three comma-separated dimensions.")
    return dimensions


def split_metric_dimensions(row: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    known_metric_keys = {
        "totalSessionCount",
        "totalBotSessionCount",
        "distantUserCount",
        "PagesPerSessionPercentage",
        "averageScrollDepth",
        "averageEngagementTime",
        "deadClickCount",
        "excessiveScrollCount",
        "rageClickCount",
        "quickbackClickCount",
        "scriptErrorCount",
        "errorClickCount",
    }
    metrics = {key: value for key, value in row.items() if key in known_metric_keys}
    dimensions = {key: value for key, value in row.items() if key not in known_metric_keys}
    return dimensions, metrics


def flatten_metric_rows(payload: Any) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not isinstance(payload, list):
        return rows
    for metric in payload:
        if not isinstance(metric, dict):
            continue
        metric_name = str(metric.get("metricName") or "unknown")
        information = metric.get("information")
        if not isinstance(information, list):
            continue
        for item in information:
            if not isinstance(item, dict):
                continue
            dimensions, metrics = split_metric_dimensions(item)
            rows.append(
                {
                    "metric_name": metric_name,
                    "dimension_values": dimensions,
                    "metrics": metrics,
                    "payload": item,
                }
            )
    return rows


def recording_items(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        for key in ("recordings", "sessions", "items", "data", "result"):
            value = payload.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
    return []


def recording_identity(item: dict[str, Any]) -> tuple[str | None, str | None]:
    recording_id = item.get("id") or item.get("sessionId") or item.get("recordingId")
    recording_url = item.get("url") or item.get("recordingUrl") or item.get("playbackUrl") or item.get("link")
    if recording_id is None and isinstance(recording_url, str):
        recording_id = recording_url.rstrip("/").rsplit("/", 1)[-1] or None
    return (
        str(recording_id) if recording_id is not None else None,
        str(recording_url) if recording_url is not None else None,
    )


def parse_timestamp(value: Any) -> datetime | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None


def dated_filters(base: dict[str, Any], days: int, *, end: datetime | None = None) -> dict[str, Any]:
    if days <= 0:
        raise WarehouseError("Recording window must be greater than zero days.")
    end_at = end or utc_now()
    start_at = end_at - timedelta(days=days)
    merged = json.loads(json.dumps(base))
    merged["date"] = {"start": iso_z(start_at), "end": iso_z(end_at)}
    return merged


def derive_run_status(succeeded: int, attempted: int) -> str:
    if attempted == 0 or succeeded == 0:
        return "failed"
    if succeeded < attempted:
        return "partial"
    return "completed"


class Warehouse:
    def __init__(self, settings: Settings, schema: str | None = None) -> None:
        self.settings = settings
        self.schema = validate_schema(schema or settings.schema)
        self.qschema = quote_ident(self.schema)

    def connect(self, *, autocommit: bool = False) -> psycopg.Connection[Any]:
        database_url = self.settings.require_database_url()
        try:
            return psycopg.connect(
                database_url,
                application_name="ms-clarity-cli",
                autocommit=autocommit,
            )
        except psycopg.Error as exc:
            message = re.sub(r"(?i)(password=)(\S+)", r"\1[REDACTED]", str(exc))
            message = message.replace(database_url, redact_database_url(database_url) or "[REDACTED]")
            raise WarehouseError(f"PostgreSQL connection failed: {message}") from exc

    def init_db(self) -> dict[str, object]:
        with self.connect() as conn, conn.cursor() as cur:
            cur.execute(f"CREATE SCHEMA IF NOT EXISTS {self.qschema}")
            cur.execute(
                f"""
                CREATE TABLE IF NOT EXISTS {self.qschema}.sync_runs (
                    run_id text PRIMARY KEY,
                    started_at timestamptz NOT NULL DEFAULT now(),
                    finished_at timestamptz,
                    mode text NOT NULL,
                    status text NOT NULL DEFAULT 'running',
                    call_budget int NOT NULL DEFAULT 0,
                    calls_attempted int NOT NULL DEFAULT 0,
                    calls_succeeded int NOT NULL DEFAULT 0,
                    metadata_json jsonb NOT NULL DEFAULT '{{}}'::jsonb,
                    error_text text
                )
                """
            )
            cur.execute(
                f"""
                CREATE TABLE IF NOT EXISTS {self.qschema}.api_responses (
                    id bigserial PRIMARY KEY,
                    fetched_at timestamptz NOT NULL DEFAULT now(),
                    run_id text REFERENCES {self.qschema}.sync_runs(run_id),
                    endpoint text NOT NULL,
                    request_kind text NOT NULL,
                    num_of_days int,
                    dimensions text[] NOT NULL DEFAULT ARRAY[]::text[],
                    bucket text,
                    filters_json jsonb NOT NULL DEFAULT '{{}}'::jsonb,
                    request_json jsonb NOT NULL DEFAULT '{{}}'::jsonb,
                    status_code int,
                    payload_json jsonb NOT NULL DEFAULT '{{}}'::jsonb,
                    row_count int NOT NULL DEFAULT 0,
                    error_text text
                )
                """
            )
            cur.execute(
                f"""
                CREATE TABLE IF NOT EXISTS {self.qschema}.metric_rows (
                    response_id bigint NOT NULL REFERENCES {self.qschema}.api_responses(id) ON DELETE CASCADE,
                    fetched_at timestamptz NOT NULL,
                    num_of_days int NOT NULL,
                    dimensions text[] NOT NULL,
                    metric_name text NOT NULL,
                    dimension_values_json jsonb NOT NULL DEFAULT '{{}}'::jsonb,
                    metrics_json jsonb NOT NULL DEFAULT '{{}}'::jsonb,
                    payload_json jsonb NOT NULL DEFAULT '{{}}'::jsonb
                )
                """
            )
            cur.execute(
                f"""
                CREATE TABLE IF NOT EXISTS {self.qschema}.recording_samples (
                    response_id bigint NOT NULL REFERENCES {self.qschema}.api_responses(id) ON DELETE CASCADE,
                    fetched_at timestamptz NOT NULL,
                    bucket text NOT NULL,
                    sort_by text NOT NULL,
                    filters_json jsonb NOT NULL DEFAULT '{{}}'::jsonb,
                    recording_id text,
                    recording_url text,
                    session_start timestamptz,
                    payload_json jsonb NOT NULL
                )
                """
            )
            cur.execute(
                f"CREATE INDEX IF NOT EXISTS metric_rows_metric_idx "
                f"ON {self.qschema}.metric_rows (metric_name)"
            )
            cur.execute(
                f"CREATE INDEX IF NOT EXISTS metric_rows_dims_gin "
                f"ON {self.qschema}.metric_rows USING gin (dimension_values_json)"
            )
            cur.execute(
                f"CREATE INDEX IF NOT EXISTS api_responses_fetched_idx "
                f"ON {self.qschema}.api_responses (fetched_at DESC)"
            )
            cur.execute(
                f"CREATE INDEX IF NOT EXISTS recording_samples_bucket_idx ON {self.qschema}.recording_samples (bucket)"
            )
        return {"initialized": True, "schema": self.schema}

    def is_initialized(self) -> bool:
        with self.connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT EXISTS (
                    SELECT 1 FROM information_schema.tables
                    WHERE table_schema = %s AND table_name = 'api_responses'
                )
                """,
                (self.schema,),
            )
            return bool(cur.fetchone()[0])

    @contextmanager
    def sync_lock(self) -> Iterator[None]:
        lock_name = f"ms-clarity:{self.schema}"
        with self.connect(autocommit=True) as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT pg_try_advisory_lock(hashtext(current_database() || ':' || %s)::bigint)",
                (lock_name,),
            )
            if not bool(cur.fetchone()[0]):
                raise SyncAlreadyRunning(f"Another Clarity sync already holds the lock for schema {self.schema}.")
            try:
                yield
            finally:
                cur.execute(
                    "SELECT pg_advisory_unlock(hashtext(current_database() || ':' || %s)::bigint)",
                    (lock_name,),
                )

    def calls_recorded_today(self) -> int:
        if not self.is_initialized():
            return 0
        with self.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT count(*)
                FROM {self.qschema}.api_responses
                WHERE fetched_at >= date_trunc('day', now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'
                """
            )
            return int(cur.fetchone()[0])

    def remaining_call_budget(self, requested: int) -> int:
        if requested <= 0:
            return 0
        recorded = self.calls_recorded_today()
        return max(0, min(requested, self.settings.max_daily_calls - recorded))

    def begin_run(self, mode: str, call_budget: int, metadata: dict[str, Any]) -> str:
        run_id = str(uuid.uuid4())
        with self.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                INSERT INTO {self.qschema}.sync_runs (run_id, mode, call_budget, metadata_json)
                VALUES (%s, %s, %s, %s::jsonb)
                """,
                (run_id, mode, call_budget, json_compact(metadata)),
            )
        return run_id

    def finish_run(self, run_id: str, status: str, error_text: str | None = None) -> None:
        with self.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                UPDATE {self.qschema}.sync_runs
                SET finished_at = now(), status = %s, error_text = %s
                WHERE run_id = %s
                """,
                (status, error_text, run_id),
            )

    def update_call_counts(self, run_id: str) -> None:
        with self.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                UPDATE {self.qschema}.sync_runs r
                SET calls_attempted = s.attempted,
                    calls_succeeded = s.succeeded
                FROM (
                    SELECT count(*)::int AS attempted,
                           count(*) FILTER (WHERE status_code >= 200 AND status_code < 300)::int AS succeeded
                    FROM {self.qschema}.api_responses
                    WHERE run_id = %s
                ) s
                WHERE r.run_id = %s
                """,
                (run_id, run_id),
            )

    def reserve_response(
        self,
        run_id: str,
        *,
        endpoint: str,
        request_kind: str,
        num_of_days: int | None,
        dimensions: tuple[str, ...] = (),
        bucket: str | None = None,
        filters: dict[str, Any] | None = None,
        request_json: dict[str, Any] | None = None,
    ) -> tuple[int, datetime]:
        with self.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                INSERT INTO {self.qschema}.api_responses
                    (run_id, endpoint, request_kind, num_of_days, dimensions, bucket,
                     filters_json, request_json, payload_json)
                VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, '{{}}'::jsonb)
                RETURNING id, fetched_at
                """,
                (
                    run_id,
                    endpoint,
                    request_kind,
                    num_of_days,
                    list(dimensions),
                    bucket,
                    json_compact(filters or {}),
                    json_compact(request_json or {}),
                ),
            )
            response_id, fetched_at = cur.fetchone()
        return int(response_id), fetched_at

    def complete_response(
        self,
        response_id: int,
        *,
        status_code: int,
        payload: Any,
        row_count: int,
        error_text: str | None,
    ) -> None:
        with self.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                UPDATE {self.qschema}.api_responses
                SET status_code = %s, payload_json = %s::jsonb, row_count = %s, error_text = %s
                WHERE id = %s
                """,
                (status_code, json_compact(payload), row_count, error_text, response_id),
            )

    def store_metric_rows(
        self,
        response_id: int,
        fetched_at: datetime,
        num_days: int,
        dimensions: tuple[str, ...],
        rows: list[dict[str, Any]],
    ) -> None:
        if not rows:
            return
        values = [
            (
                response_id,
                fetched_at,
                num_days,
                list(dimensions),
                row["metric_name"],
                json_compact(row["dimension_values"]),
                json_compact(row["metrics"]),
                json_compact(row["payload"]),
            )
            for row in rows
        ]
        with self.connect() as conn, conn.cursor() as cur:
            cur.executemany(
                f"""
                INSERT INTO {self.qschema}.metric_rows
                    (response_id, fetched_at, num_of_days, dimensions, metric_name,
                     dimension_values_json, metrics_json, payload_json)
                VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb)
                """,
                values,
            )

    def store_recordings(
        self,
        response_id: int,
        fetched_at: datetime,
        bucket: str,
        sort_by: str,
        filters: dict[str, Any],
        items: list[dict[str, Any]],
    ) -> None:
        if not items:
            return
        values = []
        for item in items:
            recording_id, recording_url = recording_identity(item)
            session_start = parse_timestamp(item.get("sessionStart") or item.get("startTime") or item.get("timestamp"))
            values.append(
                (
                    response_id,
                    fetched_at,
                    bucket,
                    sort_by,
                    json_compact(filters),
                    recording_id,
                    recording_url,
                    session_start,
                    json_compact(item),
                )
            )
        with self.connect() as conn, conn.cursor() as cur:
            cur.executemany(
                f"""
                INSERT INTO {self.qschema}.recording_samples
                    (response_id, fetched_at, bucket, sort_by, filters_json,
                     recording_id, recording_url, session_start, payload_json)
                VALUES (%s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s::jsonb)
                """,
                values,
            )

    def http_json(
        self,
        method: str,
        url: str,
        *,
        query: dict[str, Any] | None = None,
        body: Any | None = None,
    ) -> tuple[int, Any, str | None]:
        full_url = url + "?" + parse.urlencode(query) if query else url
        headers = {
            "Authorization": f"Bearer {self.settings.require_token()}",
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
        }
        data = json.dumps(body).encode("utf-8") if body is not None else None
        api_request = request.Request(full_url, data=data, headers=headers, method=method)
        try:
            with request.urlopen(api_request, timeout=self.settings.request_timeout_seconds) as response:
                raw = response.read().decode("utf-8")
                return int(response.status), json.loads(raw) if raw else {}, None
        except error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            try:
                payload = json.loads(raw) if raw else {}
            except json.JSONDecodeError:
                payload = {"raw": raw}
            return int(exc.code), payload, raw[:500]
        except Exception as exc:  # noqa: BLE001
            return 0, {"error": exc.__class__.__name__}, str(exc)[:500]

    def fetch_insights(
        self,
        *,
        num_days: int = 3,
        plan: str = "default",
        dimensions: list[tuple[str, ...]] | None = None,
        max_calls: int = 9,
        acquire_lock: bool = True,
    ) -> dict[str, object]:
        if num_days not in {1, 2, 3}:
            raise WarehouseError("The Data Export API supports one, two, or three days per request.")
        if max_calls <= 0:
            raise WarehouseError("Maximum calls must be greater than zero.")
        self.settings.require_token()
        self.init_db()
        lock = self.sync_lock() if acquire_lock else nullcontext()
        with lock:
            available = self.remaining_call_budget(max_calls)
            if available <= 0:
                raise BudgetExhausted(
                    f"No local Clarity call budget remains today. Recorded attempts: {self.calls_recorded_today()}."
                )
            requested_dimensions = dimensions or dimension_sets_for_plan(plan)
            for item in requested_dimensions:
                if not 1 <= len(item) <= 3:
                    raise WarehouseError("Clarity insight requests support one to three dimensions.")
            selected = requested_dimensions[:available]
            run_id = self.begin_run("insights", len(selected), {"num_days": num_days, "dimensions": selected})
            attempted = 0
            succeeded = 0
            last_error: str | None = None
            try:
                for dimension_set in selected:
                    query: dict[str, str] = {"numOfDays": str(num_days)}
                    for index, dimension in enumerate(dimension_set, start=1):
                        query[f"dimension{index}"] = dimension
                    response_id, fetched_at = self.reserve_response(
                        run_id,
                        endpoint=EXPORT_URL,
                        request_kind="insights",
                        num_of_days=num_days,
                        dimensions=dimension_set,
                        request_json={"query": query},
                    )
                    attempted += 1
                    status_code, payload, error_text = self.http_json("GET", EXPORT_URL, query=query)
                    rows = flatten_metric_rows(payload)
                    self.complete_response(
                        response_id,
                        status_code=status_code,
                        payload=payload,
                        row_count=len(rows),
                        error_text=error_text,
                    )
                    self.store_metric_rows(response_id, fetched_at, num_days, dimension_set, rows)
                    if 200 <= status_code < 300:
                        succeeded += 1
                    else:
                        last_error = error_text or f"Clarity API returned HTTP {status_code}."
                        break
                run_status = derive_run_status(succeeded, attempted)
                self.update_call_counts(run_id)
                self.finish_run(run_id, run_status, last_error)
            except Exception as exc:
                self.update_call_counts(run_id)
                self.finish_run(run_id, "failed", f"{exc.__class__.__name__}: {exc}")
                raise
            return {
                "run_id": run_id,
                "mode": "insights",
                "status": run_status,
                "calls_attempted": attempted,
                "calls_succeeded": succeeded,
                "dimension_sets": [list(item) for item in selected],
            }

    def fetch_recordings(
        self,
        *,
        days: int = 30,
        buckets: list[str] | None = None,
        count: int = 250,
        max_calls: int = 4,
        acquire_lock: bool = True,
    ) -> dict[str, object]:
        if days <= 0:
            raise WarehouseError("Recording window must be greater than zero days.")
        if count <= 0:
            raise WarehouseError("Recording count must be greater than zero.")
        if max_calls <= 0:
            raise WarehouseError("Maximum calls must be greater than zero.")
        self.settings.require_token()
        self.init_db()
        lock = self.sync_lock() if acquire_lock else nullcontext()
        with lock:
            available = self.remaining_call_budget(max_calls)
            if available <= 0:
                raise BudgetExhausted(
                    f"No local Clarity call budget remains today. Recorded attempts: {self.calls_recorded_today()}."
                )
            bucket_names = buckets or list(RECORDING_BUCKETS)
            unknown = sorted(set(bucket_names) - set(RECORDING_BUCKETS))
            if unknown:
                raise WarehouseError(f"Unknown recording bucket(s): {', '.join(unknown)}")
            selected = bucket_names[:available]
            run_id = self.begin_run("recordings", len(selected), {"days": days, "buckets": selected})
            attempted = 0
            succeeded = 0
            last_error: str | None = None
            try:
                for bucket in selected:
                    bucket_config = RECORDING_BUCKETS[bucket]
                    filters = dated_filters(bucket_config["filters"], days)
                    body = {
                        "sortBy": bucket_config.get("sortBy", "SessionStart_DESC"),
                        "start": filters["date"]["start"],
                        "end": filters["date"]["end"],
                        "filters": filters,
                        "count": min(int(bucket_config.get("count", count)), count),
                    }
                    response_id, fetched_at = self.reserve_response(
                        run_id,
                        endpoint=RECORDINGS_URL,
                        request_kind="recordings",
                        num_of_days=days,
                        bucket=bucket,
                        filters=filters,
                        request_json=body,
                    )
                    attempted += 1
                    status_code, payload, error_text = self.http_json("POST", RECORDINGS_URL, body=body)
                    items = recording_items(payload)
                    self.complete_response(
                        response_id,
                        status_code=status_code,
                        payload=payload,
                        row_count=len(items),
                        error_text=error_text,
                    )
                    self.store_recordings(response_id, fetched_at, bucket, body["sortBy"], filters, items)
                    if 200 <= status_code < 300:
                        succeeded += 1
                    else:
                        last_error = error_text or f"Clarity API returned HTTP {status_code}."
                        break
                run_status = derive_run_status(succeeded, attempted)
                self.update_call_counts(run_id)
                self.finish_run(run_id, run_status, last_error)
            except Exception as exc:
                self.update_call_counts(run_id)
                self.finish_run(run_id, "failed", f"{exc.__class__.__name__}: {exc}")
                raise
            return {
                "run_id": run_id,
                "mode": "recordings",
                "status": run_status,
                "calls_attempted": attempted,
                "calls_succeeded": succeeded,
                "buckets": selected,
            }

    def backfill(
        self,
        *,
        days: int = 30,
        plan: str = "default",
        insight_calls: int = 6,
        count: int = 250,
        max_calls: int = 9,
    ) -> dict[str, object]:
        if days <= 0:
            raise WarehouseError("Backfill window must be greater than zero days.")
        if max_calls <= 0:
            raise WarehouseError("Maximum calls must be greater than zero.")
        if insight_calls < 0:
            raise WarehouseError("Insight calls cannot be negative.")
        if count <= 0:
            raise WarehouseError("Recording count must be greater than zero.")
        self.settings.require_token()
        self.init_db()
        with self.sync_lock():
            total_available = self.remaining_call_budget(max_calls)
            if total_available <= 0:
                raise BudgetExhausted(
                    f"No local Clarity call budget remains today. Recorded attempts: {self.calls_recorded_today()}."
                )
            insight_budget = min(total_available, max(0, insight_calls))
            insight_result: dict[str, object] | None = None
            recording_result: dict[str, object] | None = None
            attempted = 0
            if insight_budget:
                insight_result = self.fetch_insights(
                    num_days=min(days, 3),
                    plan=plan,
                    max_calls=insight_budget,
                    acquire_lock=False,
                )
                attempted += int(insight_result["calls_attempted"])
            remaining = min(total_available - attempted, self.remaining_call_budget(total_available - attempted))
            if remaining > 0 and (not insight_result or insight_result["status"] == "completed"):
                recording_result = self.fetch_recordings(
                    days=days,
                    count=count,
                    max_calls=remaining,
                    acquire_lock=False,
                )
                attempted += int(recording_result["calls_attempted"])
            statuses = [result["status"] for result in (insight_result, recording_result) if result]
            overall_status = "completed" if statuses and all(item == "completed" for item in statuses) else "partial"
            return {
                "mode": "backfill",
                "status": overall_status,
                "calls_attempted": attempted,
                "insights": insight_result,
                "recordings": recording_result,
                "note": (
                    "Insight exports use at most the previous three days; "
                    "recording filters use the requested window."
                ),
            }

    def status(self) -> dict[str, object]:
        if not self.is_initialized():
            return {
                "initialized": False,
                "schema": self.schema,
                "calls_recorded_today": 0,
                "local_budget_remaining_assuming_no_external_calls": self.settings.max_daily_calls,
                "metric_rows": 0,
                "recording_samples": 0,
                "recent_runs": [],
            }
        with self.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT count(*)
                FROM {self.qschema}.api_responses
                WHERE fetched_at >= date_trunc('day', now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'
                """
            )
            calls_today = int(cur.fetchone()[0])
            cur.execute(f"SELECT count(*) FROM {self.qschema}.metric_rows")
            metric_rows = int(cur.fetchone()[0])
            cur.execute(f"SELECT count(*) FROM {self.qschema}.recording_samples")
            recording_rows = int(cur.fetchone()[0])
            cur.execute(
                f"""
                SELECT run_id, mode, status, calls_attempted, calls_succeeded, started_at, finished_at
                FROM {self.qschema}.sync_runs
                ORDER BY started_at DESC
                LIMIT 5
                """
            )
            runs = cur.fetchall()
        return {
            "initialized": True,
            "schema": self.schema,
            "calls_recorded_today": calls_today,
            "local_budget_remaining_assuming_no_external_calls": max(
                0,
                self.settings.max_daily_calls - calls_today,
            ),
            "metric_rows": metric_rows,
            "recording_samples": recording_rows,
            "recent_runs": [
                {
                    "run_id": str(row[0]),
                    "mode": row[1],
                    "status": row[2],
                    "calls_attempted": row[3],
                    "calls_succeeded": row[4],
                    "started_at": row[5].isoformat() if row[5] else None,
                    "finished_at": row[6].isoformat() if row[6] else None,
                }
                for row in runs
            ],
        }
