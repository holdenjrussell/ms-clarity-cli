from __future__ import annotations

import pytest

from ms_clarity_cli.config import CONFIG_KEYS


@pytest.fixture(autouse=True)
def clear_clarity_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in (*CONFIG_KEYS, "MS_CLARITY_CONFIG", "XDG_CONFIG_HOME"):
        monkeypatch.delenv(key, raising=False)
