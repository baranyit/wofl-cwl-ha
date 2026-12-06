"""Home Assistant fixtures: the real integration code behind the in-process ebusd double."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from typing import Any
from unittest.mock import patch

import pytest
from homeassistant.const import CONF_HOST, CONF_NAME
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.wolf_cwl.catalog import MESSAGE_BY_KEY
from custom_components.wolf_cwl.client import EbusdReadClient
from custom_components.wolf_cwl.commands import CommandExecutor
from custom_components.wolf_cwl.const import (
    CONF_HTTP_PORT,
    CONF_POLL_INTERVAL,
    CONF_TCP_PORT,
    CONF_WRITE_ENABLED,
    DOMAIN,
)

from ..fakes import NOW, FakeEbusd

HOST = "192.0.2.20"  # TEST-NET-1, never reached: the backends are the in-process double


@pytest.fixture(autouse=True)
def _auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Let HA load custom_components/wolf_cwl in every HA test."""


@pytest.fixture(autouse=True)
def _fixed_clock() -> Iterator[None]:
    with patch(
        "custom_components.wolf_cwl.coordinator.WolfCwlCoordinator.now", return_value=float(NOW)
    ):
        yield


@pytest.fixture
def ebusd() -> Iterator[FakeEbusd]:
    fake = FakeEbusd()

    def read_client(session: Any, host: str, port: int) -> EbusdReadClient:
        assert host == HOST
        return EbusdReadClient(fake)

    def executor(host: str, port: int) -> CommandExecutor:
        assert host == HOST
        return CommandExecutor(fake)

    with (
        patch("custom_components.wolf_cwl.build_read_client", read_client),
        patch("custom_components.wolf_cwl.build_executor", executor),
        patch("custom_components.wolf_cwl.config_flow.build_read_client", read_client),
    ):
        yield fake


@pytest.fixture
def writable_fan_stage(monkeypatch: pytest.MonkeyPatch) -> None:
    """The write phase in a test: ``fan_stage`` writable, as it will be once a write is verified."""
    stage = replace(MESSAGE_BY_KEY["fan_stage"], writable=True)
    monkeypatch.setitem(MESSAGE_BY_KEY, "fan_stage", stage)


def make_entry(**options: Any) -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        title="Wolf CWL",
        unique_id=DOMAIN,
        data={CONF_NAME: "Wolf CWL", CONF_HOST: HOST, CONF_HTTP_PORT: 8080, CONF_TCP_PORT: 8888},
        options={CONF_POLL_INTERVAL: 30, CONF_WRITE_ENABLED: False, **options},
    )
