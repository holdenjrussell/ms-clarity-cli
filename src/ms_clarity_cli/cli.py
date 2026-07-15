from __future__ import annotations

import argparse
import getpass
import json
import os
import shlex
import shutil
import sys
from pathlib import Path
from typing import Any

from ms_clarity_cli import __version__
from ms_clarity_cli.config import (
    DEFAULT_MCP_COMMAND,
    ConfigError,
    default_config_file,
    load_settings,
    public_settings,
    write_config,
)
from ms_clarity_cli.doctor import run_doctor
from ms_clarity_cli.mcp_check import McpDiscoveryError, run_mcp_discovery
from ms_clarity_cli.report import build_report, write_report
from ms_clarity_cli.warehouse import (
    RECORDING_BUCKETS,
    BudgetExhausted,
    SyncAlreadyRunning,
    Warehouse,
    WarehouseError,
    parse_dimension,
)


def print_json(value: Any) -> None:
    print(json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True))


def prompt_value(label: str, current: str, fallback: str) -> str:
    default = current or fallback
    response = input(f"{label} [{default}]: ").strip()
    return response or default


def configure_command(args: argparse.Namespace) -> int:
    config_file = args.config or default_config_file()
    current = load_settings(config_file)
    interactive = not args.non_interactive and sys.stdin.isatty()
    brand_name = args.brand or current.brand_name
    database_url = args.database_url or current.database_url or ""
    schema = args.schema or current.schema
    mcp_command = args.mcp_command or current.mcp_command or DEFAULT_MCP_COMMAND

    if interactive:
        brand_name = prompt_value("Client or brand label", brand_name if brand_name != "Client" else "", "Client")
        database_url = prompt_value("PostgreSQL URL", database_url, "postgresql:///clarity")
        schema = prompt_value("Warehouse schema", schema, "clarity")
    elif not database_url:
        raise ConfigError("Non-interactive configuration requires --database-url.")

    values = {
        "CLARITY_BRAND_NAME": brand_name,
        "CLARITY_DATABASE_URL": database_url,
        "CLARITY_SCHEMA": schema,
        "CLARITY_MCP_COMMAND": mcp_command,
        "CLARITY_MAX_DAILY_CALLS": str(args.max_daily_calls or current.max_daily_calls),
        "CLARITY_REQUEST_TIMEOUT_SECONDS": str(args.request_timeout or current.request_timeout_seconds),
    }

    token: str | None = None
    if args.token_stdin:
        token = sys.stdin.read().strip()
        if not token:
            raise ConfigError("No token was received on standard input.")
    elif interactive and not args.skip_token:
        existing_note = " (leave blank to keep current token)" if current.token else ""
        token = getpass.getpass(f"Microsoft Clarity Data Export API token{existing_note}: ").strip()
    if token:
        values["CLARITY_API_TOKEN"] = token
    elif not args.skip_token and not current.token and not interactive:
        raise ConfigError("No token is configured. Use --token-stdin or --skip-token.")

    written = write_config(values, config_file)
    updated = load_settings(written)
    print_json({"configured": True, **public_settings(updated)})
    return 0


def config_show_command(args: argparse.Namespace) -> int:
    print_json(public_settings(load_settings(args.config)))
    return 0


def doctor_command(args: argparse.Namespace) -> int:
    result = run_doctor(load_settings(args.config), check_database=not args.skip_database)
    print_json(result)
    return 0 if result["ok"] or args.allow_unconfigured else 1


def mcp_command(args: argparse.Namespace) -> int:
    settings = load_settings(args.config)
    token = settings.require_token()
    command = shlex.split(settings.mcp_command)
    if not command:
        raise ConfigError("CLARITY_MCP_COMMAND is empty.")
    executable = shutil.which(command[0])
    if not executable:
        raise ConfigError(f"MCP executable {command[0]!r} was not found on PATH.")
    environment = os.environ.copy()
    environment["CLARITY_API_TOKEN"] = token
    os.execvpe(executable, [executable, *command[1:], *args.mcp_args], environment)
    return 0


def mcp_check_command(args: argparse.Namespace) -> int:
    settings = load_settings(args.config)
    settings.require_token()
    print_json(run_mcp_discovery(settings.config_file, timeout_seconds=args.timeout))
    return 0


def warehouse_command(args: argparse.Namespace) -> int:
    settings = load_settings(args.config)
    warehouse = Warehouse(settings, schema=args.schema)
    if args.warehouse_action == "init":
        result = warehouse.init_db()
    elif args.warehouse_action == "status":
        result = warehouse.status()
    elif args.warehouse_action == "fetch-insights":
        dimensions = [parse_dimension(item) for item in args.dimension] if args.dimension else None
        result = warehouse.fetch_insights(
            num_days=args.num_days,
            plan=args.plan,
            dimensions=dimensions,
            max_calls=args.max_calls,
        )
    elif args.warehouse_action == "fetch-recordings":
        result = warehouse.fetch_recordings(
            days=args.days,
            buckets=args.bucket or None,
            count=args.count,
            max_calls=args.max_calls,
        )
    elif args.warehouse_action == "backfill":
        result = warehouse.backfill(
            days=args.days,
            plan=args.plan,
            insight_calls=args.insight_calls,
            count=args.count,
            max_calls=args.max_calls,
        )
    else:
        raise AssertionError(f"Unhandled warehouse action: {args.warehouse_action}")
    print_json(result)
    return 0


def report_command(args: argparse.Namespace) -> int:
    settings = load_settings(args.config)
    warehouse = Warehouse(settings, schema=args.schema)
    contents = build_report(settings, warehouse)
    if args.output:
        output = write_report(args.output.expanduser(), contents)
        print_json({"written": str(output), "bytes": len(contents.encode("utf-8"))})
    else:
        print(contents, end="")
    return 0


def agent_config_command(args: argparse.Namespace) -> int:
    executable = shutil.which("ms-clarity") or str(Path(sys.argv[0]).expanduser().absolute())
    if args.runtime == "codex":
        print("[mcp_servers.clarity]")
        print(f"command = {json.dumps(executable)}")
        print('args = ["mcp"]')
    elif args.runtime == "hermes":
        print("mcp_servers:")
        print("  clarity:")
        print(f"    command: {json.dumps(executable)}")
        print("    args:")
        print('      - "mcp"')
        print("    enabled: true")
    elif args.runtime == "claude-desktop":
        print_json({"mcpServers": {"clarity": {"command": executable, "args": ["mcp"]}}})
    else:
        raise AssertionError(f"Unhandled runtime: {args.runtime}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Brand-neutral Microsoft Clarity CLI")
    parser.add_argument("--config", type=Path, help="Override the local config file path.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subcommands = parser.add_subparsers(dest="command", required=True)

    configure = subcommands.add_parser("configure", help="Write secure local client configuration.")
    configure.add_argument("--brand")
    configure.add_argument("--database-url")
    configure.add_argument("--schema")
    configure.add_argument("--mcp-command")
    configure.add_argument("--max-daily-calls", type=int)
    configure.add_argument("--request-timeout", type=int)
    configure.add_argument("--token-stdin", action="store_true")
    configure.add_argument("--skip-token", action="store_true")
    configure.add_argument("--non-interactive", action="store_true")
    configure.set_defaults(handler=configure_command)

    config = subcommands.add_parser("config", help="Show redacted local configuration.")
    config.add_argument("action", choices=["show"], default="show", nargs="?")
    config.set_defaults(handler=config_show_command)

    doctor = subcommands.add_parser("doctor", help="Verify local runtime, credential, and database setup.")
    doctor.add_argument("--skip-database", action="store_true")
    doctor.add_argument("--allow-unconfigured", action="store_true")
    doctor.set_defaults(handler=doctor_command)

    mcp = subcommands.add_parser("mcp", help="Start the Microsoft Clarity MCP server with the local token.")
    mcp.add_argument("mcp_args", nargs=argparse.REMAINDER)
    mcp.set_defaults(handler=mcp_command)

    mcp_check = subcommands.add_parser("mcp-check", help="Discover MCP tools without making a Clarity data call.")
    mcp_check.add_argument("--timeout", type=float, default=25.0)
    mcp_check.set_defaults(handler=mcp_check_command)

    warehouse = subcommands.add_parser("warehouse", help="Operate the local PostgreSQL warehouse.")
    warehouse.add_argument("--schema", help="Override CLARITY_SCHEMA for this command.")
    warehouse_actions = warehouse.add_subparsers(dest="warehouse_action", required=True)

    warehouse_init = warehouse_actions.add_parser("init", help="Create the schema and tables idempotently.")
    warehouse_init.set_defaults(handler=warehouse_command)

    warehouse_status = warehouse_actions.add_parser("status", help="Show local counts and recent runs.")
    warehouse_status.set_defaults(handler=warehouse_command)

    insights = warehouse_actions.add_parser("fetch-insights", help="Fetch aggregate dashboard dimensions.")
    insights.add_argument("--num-days", type=int, default=3, choices=[1, 2, 3])
    insights.add_argument("--plan", choices=["compact", "default"], default="default")
    insights.add_argument("--dimension", action="append", default=[])
    insights.add_argument("--max-calls", type=int, default=9)
    insights.set_defaults(handler=warehouse_command)

    recordings = warehouse_actions.add_parser("fetch-recordings", help="Fetch focused recording samples.")
    recordings.add_argument("--days", type=int, default=30)
    recordings.add_argument("--bucket", action="append", choices=sorted(RECORDING_BUCKETS), default=[])
    recordings.add_argument("--count", type=int, default=250)
    recordings.add_argument("--max-calls", type=int, default=4)
    recordings.set_defaults(handler=warehouse_command)

    backfill = warehouse_actions.add_parser("backfill", help="Fetch insight snapshots and recording samples.")
    backfill.add_argument("--days", type=int, default=30)
    backfill.add_argument("--plan", choices=["compact", "default"], default="default")
    backfill.add_argument("--insight-calls", type=int, default=6)
    backfill.add_argument("--count", type=int, default=250)
    backfill.add_argument("--max-calls", type=int, default=9)
    backfill.set_defaults(handler=warehouse_command)

    report = subcommands.add_parser("report", help="Build a local Markdown data-source report.")
    report.add_argument("--schema")
    report.add_argument("--output", type=Path)
    report.set_defaults(handler=report_command)

    agent_config = subcommands.add_parser("agent-config", help="Print a token-free MCP client configuration snippet.")
    agent_config.add_argument("runtime", choices=["codex", "hermes", "claude-desktop"])
    agent_config.set_defaults(handler=agent_config_command)
    return parser


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        exit_code = args.handler(args)
    except (ConfigError, WarehouseError, BudgetExhausted, SyncAlreadyRunning, McpDiscoveryError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc
    raise SystemExit(exit_code)
