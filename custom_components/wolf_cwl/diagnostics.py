"""Redacted diagnostics. The ebusd host never appears."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant

from . import WolfCwlConfigEntry

TO_REDACT = {CONF_HOST, "unique_id"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: WolfCwlConfigEntry
) -> dict[str, Any]:
    snapshot = entry.runtime_data.coordinator.data
    executor = entry.runtime_data.executor
    result: dict[str, Any] = {
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "options": dict(entry.options),
        "write": {
            "enabled": executor is not None,
            "writes_sent": executor.writes_sent if executor else 0,
            "errors": list(executor.errors) if executor else [],
        },
    }
    if snapshot is None:
        return result
    return {
        **result,
        "ebusd": {"version": snapshot.status.version, "signal": snapshot.status.signal},
        "readings": {
            key: {"value": reading.value, "lastup": reading.lastup}
            for key, reading in snapshot.readings.items()
        },
        "known": sorted(snapshot.known),
        "stale": sorted(snapshot.stale),
        "invalid": dict(snapshot.invalid),
    }
