from __future__ import annotations

import os
from pathlib import Path

import pytest

from ms_clarity_cli.config import Settings
from ms_clarity_cli.report import build_report
from ms_clarity_cli.warehouse import SyncAlreadyRunning, Warehouse


@pytest.mark.skipif(not os.environ.get("CLARITY_TEST_DATABASE_URL"), reason="isolated PostgreSQL URL not provided")
def test_postgres_schema_status_report_and_lock(tmp_path: Path) -> None:
    settings = Settings(
        brand_name="Example | Unicode Client",
        database_url=os.environ["CLARITY_TEST_DATABASE_URL"],
        schema="clarity_integration",
        mcp_command="npx --yes @microsoft/clarity-mcp-server@2.0.1",
        max_daily_calls=10,
        request_timeout_seconds=1,
        token=None,
        config_file=tmp_path / "config.env",
    )
    warehouse = Warehouse(settings)

    assert warehouse.init_db() == {"initialized": True, "schema": "clarity_integration"}
    assert warehouse.init_db() == {"initialized": True, "schema": "clarity_integration"}
    status = warehouse.status()
    assert status["initialized"] is True
    assert status["calls_recorded_today"] == 0
    assert status["metric_rows"] == 0
    assert status["recording_samples"] == 0

    with warehouse.sync_lock(), pytest.raises(SyncAlreadyRunning), Warehouse(settings).sync_lock():
        pass

    report = build_report(settings, warehouse)
    assert "Example | Unicode Client" in report
    assert "Tokens and database credentials are not included" in report
