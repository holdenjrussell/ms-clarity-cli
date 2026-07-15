from __future__ import annotations

import json
import os
import shutil
import stat
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

DEFAULT_SCHEMA = "clarity"
DEFAULT_MCP_COMMAND = "npx --yes @microsoft/clarity-mcp-server@2.0.1"
CONFIG_KEYS = (
    "CLARITY_BRAND_NAME",
    "CLARITY_DATABASE_URL",
    "CLARITY_SCHEMA",
    "CLARITY_MCP_COMMAND",
    "CLARITY_MAX_DAILY_CALLS",
    "CLARITY_REQUEST_TIMEOUT_SECONDS",
    "CLARITY_API_TOKEN",
)


class ConfigError(ValueError):
    """Raised when local configuration is invalid."""


@dataclass(frozen=True)
class Settings:
    brand_name: str
    database_url: str | None
    schema: str
    mcp_command: str
    max_daily_calls: int
    request_timeout_seconds: int
    token: str | None
    config_file: Path

    def require_token(self) -> str:
        if not self.token:
            raise ConfigError("CLARITY_API_TOKEN is not configured. Run `ms-clarity configure`.")
        return self.token

    def require_database_url(self) -> str:
        if not self.database_url:
            raise ConfigError("CLARITY_DATABASE_URL is not configured. Run `ms-clarity configure`.")
        return self.database_url


def default_config_file() -> Path:
    explicit = os.environ.get("MS_CLARITY_CONFIG", "").strip()
    if explicit:
        return Path(explicit).expanduser()
    xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
    base = Path(xdg).expanduser() if xdg else Path.home() / ".config"
    return base / "ms-clarity" / "config.env"


def _decode_value(raw: str) -> str:
    value = raw.strip()
    if not value:
        return ""
    if value.startswith('"'):
        try:
            decoded = json.loads(value)
        except json.JSONDecodeError as exc:
            raise ConfigError(f"Invalid quoted value in config: {exc}") from exc
        if not isinstance(decoded, str):
            raise ConfigError("Config values must be strings.")
        return decoded
    if value.startswith("'") and value.endswith("'") and len(value) >= 2:
        return value[1:-1]
    return value


def read_config_file(path: Path | None = None) -> dict[str, str]:
    config_file = path or default_config_file()
    if not config_file.exists():
        return {}
    values: dict[str, str] = {}
    for line_number, raw in enumerate(config_file.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        if "=" not in line:
            raise ConfigError(f"Invalid config line {line_number}: expected KEY=VALUE.")
        key, value = line.split("=", 1)
        key = key.strip()
        if key not in CONFIG_KEYS:
            continue
        values[key] = _decode_value(value)
    return values


def _positive_int(value: str, key: str) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise ConfigError(f"{key} must be an integer.") from exc
    if parsed <= 0:
        raise ConfigError(f"{key} must be greater than zero.")
    return parsed


def _single_line(value: str, key: str) -> str:
    if "\n" in value or "\r" in value:
        raise ConfigError(f"{key} cannot contain newlines.")
    return value


def load_settings(config_file: Path | None = None) -> Settings:
    path = config_file or default_config_file()
    file_values = read_config_file(path)

    def get(key: str, default: str = "") -> str:
        if key in os.environ:
            return os.environ[key].strip()
        return file_values.get(key, default).strip()

    brand_name = _single_line(get("CLARITY_BRAND_NAME", "Client") or "Client", "CLARITY_BRAND_NAME")
    database_url_value = _single_line(get("CLARITY_DATABASE_URL"), "CLARITY_DATABASE_URL")
    database_url = database_url_value or None
    schema = _single_line(get("CLARITY_SCHEMA", DEFAULT_SCHEMA) or DEFAULT_SCHEMA, "CLARITY_SCHEMA")
    mcp_command = _single_line(
        get("CLARITY_MCP_COMMAND", DEFAULT_MCP_COMMAND) or DEFAULT_MCP_COMMAND,
        "CLARITY_MCP_COMMAND",
    )
    if "clarity_api_token" in mcp_command.lower():
        raise ConfigError("CLARITY_MCP_COMMAND must not contain a token argument. Use `ms-clarity mcp`.")
    max_daily_calls = _positive_int(get("CLARITY_MAX_DAILY_CALLS", "10"), "CLARITY_MAX_DAILY_CALLS")
    request_timeout_seconds = _positive_int(
        get("CLARITY_REQUEST_TIMEOUT_SECONDS", "90"),
        "CLARITY_REQUEST_TIMEOUT_SECONDS",
    )
    token_value = _single_line(get("CLARITY_API_TOKEN"), "CLARITY_API_TOKEN")
    token = token_value or None
    return Settings(
        brand_name=brand_name,
        database_url=database_url,
        schema=schema,
        mcp_command=mcp_command,
        max_daily_calls=max_daily_calls,
        request_timeout_seconds=request_timeout_seconds,
        token=token,
        config_file=path,
    )


def _encode_value(value: str) -> str:
    if "\n" in value or "\r" in value:
        raise ConfigError("Config values cannot contain newlines.")
    return json.dumps(value, ensure_ascii=False)


def write_config(values: dict[str, str], path: Path | None = None, *, backup: bool = True) -> Path:
    config_file = path or default_config_file()
    unknown = sorted(set(values) - set(CONFIG_KEYS))
    if unknown:
        raise ConfigError(f"Unsupported config key(s): {', '.join(unknown)}")
    existing = read_config_file(config_file)
    merged = {**existing, **{key: value for key, value in values.items() if value is not None}}
    config_file.parent.mkdir(parents=True, exist_ok=True)

    if config_file.exists() and backup:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        backup_path = config_file.with_name(f"{config_file.name}.bak.{stamp}.{os.getpid()}")
        shutil.copy2(config_file, backup_path)
        backup_path.chmod(0o600)

    lines = ["# Generated by ms-clarity. Do not commit this file."]
    for key in CONFIG_KEYS:
        if key in merged and merged[key] != "":
            lines.append(f"{key}={_encode_value(merged[key])}")
    contents = "\n".join(lines) + "\n"

    fd, temporary_name = tempfile.mkstemp(prefix=".config.", dir=config_file.parent, text=True)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(contents)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, config_file)
        config_file.chmod(0o600)
    finally:
        if os.path.exists(temporary_name):
            os.unlink(temporary_name)
    return config_file


def config_permissions_are_private(path: Path) -> bool:
    if not path.exists():
        return False
    return stat.S_IMODE(path.stat().st_mode) & 0o077 == 0


def redact_database_url(database_url: str | None) -> str | None:
    if not database_url:
        return None
    parts = urlsplit(database_url)
    if not parts.scheme:
        return database_url
    netloc = parts.netloc
    if parts.netloc and parts.password is not None:
        host = parts.hostname or ""
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        port = f":{parts.port}" if parts.port else ""
        username = parts.username or ""
        netloc = f"{username}:***@{host}{port}"
    sensitive_query_keys = {"password", "pass", "sslpassword"}
    query = urlencode(
        [
            (key, "***" if key.lower() in sensitive_query_keys else value)
            for key, value in parse_qsl(parts.query, keep_blank_values=True)
        ]
    )
    return urlunsplit((parts.scheme, netloc, parts.path, query, parts.fragment))


def public_settings(settings: Settings) -> dict[str, object]:
    mcp_command = settings.mcp_command
    if settings.token:
        mcp_command = mcp_command.replace(settings.token, "[REDACTED]")
    return {
        "brand_name": settings.brand_name,
        "database_url": redact_database_url(settings.database_url),
        "schema": settings.schema,
        "mcp_command": mcp_command,
        "max_daily_calls": settings.max_daily_calls,
        "request_timeout_seconds": settings.request_timeout_seconds,
        "token_configured": bool(settings.token),
        "config_file": str(settings.config_file),
        "config_file_exists": settings.config_file.exists(),
        "config_file_private": config_permissions_are_private(settings.config_file),
    }
