from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import psycopg
import pytest

from ms_clarity_cli.config import Settings
from ms_clarity_cli.warehouse import (
    Warehouse,
    WarehouseError,
    dated_filters,
    derive_run_status,
    dimension_sets_for_plan,
    flatten_metric_rows,
    parse_dimension,
    parse_timestamp,
    recording_identity,
    recording_items,
    validate_schema,
)


def test_default_dimension_plan_stays_within_scheduled_budget() -> None:
    dimensions = dimension_sets_for_plan("default")
    assert len(dimensions) <= 9
    assert ("URL",) in dimensions
    assert ("Device", "URL") in dimensions
    assert all(1 <= len(item) <= 3 for item in dimensions)


def test_flatten_metric_rows_handles_valid_and_ugly_payloads() -> None:
    payload = [
        {
            "metricName": "Traffic",
            "information": [
                {"URL": "https://example.invalid/", "totalSessionCount": "10"},
                "not-a-row",
            ],
        },
        {"metricName": "Empty", "information": []},
        None,
    ]

    rows = flatten_metric_rows(payload)

    assert len(rows) == 1
    assert rows[0]["metric_name"] == "Traffic"
    assert rows[0]["dimension_values"] == {"URL": "https://example.invalid/"}
    assert rows[0]["metrics"] == {"totalSessionCount": "10"}
    assert flatten_metric_rows({"unexpected": "shape"}) == []


def test_recording_payload_shapes_and_identity() -> None:
    items = recording_items({"sessions": [{"id": "one"}, None, {"recordingId": "two"}]})
    assert len(items) == 2
    assert recording_identity({"link": "https://example.invalid/recordings/session-1"}) == (
        "session-1",
        "https://example.invalid/recordings/session-1",
    )


def test_schema_and_dimensions_reject_injection_or_invalid_shape() -> None:
    assert validate_schema("client_clarity_2") == "client_clarity_2"
    with pytest.raises(WarehouseError):
        validate_schema('clarity"; drop schema public; --')
    with pytest.raises(WarehouseError):
        parse_dimension("one,two,three,four")


def test_dates_and_run_status_are_deterministic() -> None:
    end = datetime(2026, 1, 2, 12, 0, tzinfo=timezone.utc)
    filters = dated_filters({"deviceType": ["Mobile"]}, 1, end=end)
    assert filters["date"] == {"start": "2026-01-01T12:00:00.000Z", "end": "2026-01-02T12:00:00.000Z"}
    assert derive_run_status(0, 1) == "failed"
    assert derive_run_status(1, 2) == "partial"
    assert derive_run_status(2, 2) == "completed"
    assert parse_timestamp("not-a-date") is None
    with pytest.raises(WarehouseError):
        dated_filters({}, 0, end=end)


def test_connection_errors_redact_database_password(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    password = "synthetic-db-password"
    database_url = f"postgresql://agent:{password}@127.0.0.1:1/clarity"
    settings = Settings(
        brand_name="Example Client",
        database_url=database_url,
        schema="clarity",
        mcp_command="npx --yes @microsoft/clarity-mcp-server@2.0.1",
        max_daily_calls=10,
        request_timeout_seconds=1,
        token=None,
        config_file=tmp_path / "config.env",
    )

    def fail_connect(*args: object, **kwargs: object) -> None:
        raise psycopg.OperationalError(f"failed for {database_url} password=another-secret")

    monkeypatch.setattr(psycopg, "connect", fail_connect)

    with pytest.raises(WarehouseError) as error_info:
        Warehouse(settings).connect()

    message = str(error_info.value)
    assert password not in message
    assert "another-secret" not in message
    assert "[REDACTED]" in message
