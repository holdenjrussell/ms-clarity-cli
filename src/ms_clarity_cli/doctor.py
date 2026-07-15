from __future__ import annotations

import shlex
import shutil
import sys
from dataclasses import asdict, dataclass
from typing import Any

from ms_clarity_cli.config import Settings, config_permissions_are_private, redact_database_url
from ms_clarity_cli.warehouse import Warehouse


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    detail: str
    required: bool = True


def _safe_error(exc: Exception, settings: Settings) -> str:
    message = f"{exc.__class__.__name__}: {exc}"
    if settings.token:
        message = message.replace(settings.token, "[REDACTED]")
    if settings.database_url:
        message = message.replace(settings.database_url, redact_database_url(settings.database_url) or "[REDACTED]")
    return message


def run_doctor(settings: Settings, *, check_database: bool = True) -> dict[str, Any]:
    checks: list[Check] = []
    checks.append(
        Check(
            "python",
            sys.version_info >= (3, 10),
            f"Python {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        )
    )
    checks.append(Check("config", settings.config_file.exists(), str(settings.config_file)))
    permission_detail = (
        "owner-only"
        if config_permissions_are_private(settings.config_file)
        else "missing or readable by group/others"
    )
    checks.append(
        Check(
            "config-permissions",
            settings.config_file.exists() and config_permissions_are_private(settings.config_file),
            permission_detail,
        )
    )
    checks.append(Check("token", bool(settings.token), "configured" if settings.token else "missing"))
    checks.append(
        Check(
            "database-url",
            bool(settings.database_url),
            redact_database_url(settings.database_url) or "missing",
        )
    )

    try:
        command = shlex.split(settings.mcp_command)
    except ValueError as exc:
        command = []
        checks.append(Check("mcp-command", False, _safe_error(exc, settings)))
    if command:
        executable = shutil.which(command[0])
        checks.append(
            Check(
                "mcp-command",
                executable is not None,
                executable or f"{command[0]} not found on PATH",
            )
        )

    if check_database and settings.database_url:
        try:
            warehouse_status = Warehouse(settings).status()
        except Exception as exc:  # noqa: BLE001
            checks.append(Check("database", False, _safe_error(exc, settings)))
        else:
            checks.append(
                Check(
                    "database",
                    True,
                    "connected; warehouse initialized"
                    if warehouse_status["initialized"]
                    else "connected; warehouse not initialized",
                )
            )
    elif not check_database:
        checks.append(Check("database", True, "check skipped", required=False))

    return {
        "ok": all(check.ok for check in checks if check.required),
        "checks": [asdict(check) for check in checks],
    }
