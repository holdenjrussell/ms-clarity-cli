from __future__ import annotations

import stat
from pathlib import Path

import pytest

from ms_clarity_cli.config import ConfigError, load_settings, public_settings, write_config


def test_config_is_private_and_public_view_redacts_secrets(tmp_path: Path) -> None:
    config_file = tmp_path / "config.env"
    token = "synthetic-token-value-12345"
    password = "synthetic-password-value"
    write_config(
        {
            "CLARITY_BRAND_NAME": "Example | Unicode Client",
            "CLARITY_DATABASE_URL": f"postgresql://agent:{password}@127.0.0.1:5432/clarity",
            "CLARITY_API_TOKEN": token,
        },
        config_file,
    )

    settings = load_settings(config_file)
    public = public_settings(settings)

    assert settings.token == token
    assert stat.S_IMODE(config_file.stat().st_mode) == 0o600
    assert token not in str(public)
    assert password not in str(public)
    assert "***" in str(public["database_url"])


def test_config_rejects_newlines(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="newlines"):
        write_config({"CLARITY_BRAND_NAME": "Bad\nClient"}, tmp_path / "config.env")


def test_environment_overrides_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    config_file = tmp_path / "config.env"
    write_config({"CLARITY_BRAND_NAME": "File Client"}, config_file)
    monkeypatch.setenv("CLARITY_BRAND_NAME", "Environment Client")

    assert load_settings(config_file).brand_name == "Environment Client"


def test_settings_reject_multiline_or_token_bearing_commands(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("CLARITY_BRAND_NAME", "Bad\nClient")
    with pytest.raises(ConfigError, match="newlines"):
        load_settings(tmp_path / "missing.env")

    monkeypatch.setenv("CLARITY_BRAND_NAME", "Client")
    monkeypatch.setenv("CLARITY_MCP_COMMAND", "clarity-mcp-server --clarity_api_token=secret")
    with pytest.raises(ConfigError, match="token argument"):
        load_settings(tmp_path / "missing.env")


def test_redacts_query_string_password(tmp_path: Path) -> None:
    config_file = tmp_path / "config.env"
    write_config(
        {"CLARITY_DATABASE_URL": "postgresql://db.example/clarity?sslpassword=synthetic-query-password"},
        config_file,
    )

    public = public_settings(load_settings(config_file))

    assert "synthetic-query-password" not in str(public)
    assert "sslpassword=%2A%2A%2A" in str(public["database_url"])
