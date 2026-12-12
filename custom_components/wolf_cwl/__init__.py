"""Wolf CWL-400 Excellent integration for Home Assistant (eBUS through ebusd, no cloud, no MQTT).

Reads come from ebusd's HTTP cache and cause no bus traffic. Writing is off by default; with write
mode on, only the fan stage can be set, once per user action, through ebusd's TCP command port.
The core (``catalog``, ``client``, ``commands``, ``ebusd_http``, ``ebusd_tcp``, ...) stays free of
Home Assistant imports.
"""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .commands import CommandExecutor
from .const import (
    CONF_HTTP_PORT,
    CONF_POLL_INTERVAL,
    CONF_TCP_PORT,
    CONF_WRITE_ENABLED,
    DEFAULT_HTTP_PORT,
    DEFAULT_POLL_INTERVAL,
    DEFAULT_TCP_PORT,
    DEVICE_MANUFACTURER,
    DEVICE_MODEL,
    DOMAIN,
)
from .coordinator import WolfCwlCoordinator
from .runtime import build_executor, build_read_client

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.FAN, Platform.SENSOR]


@dataclass(slots=True)
class WolfCwlRuntimeData:
    coordinator: WolfCwlCoordinator
    executor: CommandExecutor | None


type WolfCwlConfigEntry = ConfigEntry[WolfCwlRuntimeData]


def device_identifier(entry: WolfCwlConfigEntry) -> tuple[str, str]:
    return (DOMAIN, entry.unique_id or entry.entry_id)


async def async_setup_entry(hass: HomeAssistant, entry: WolfCwlConfigEntry) -> bool:
    host: str = entry.data[CONF_HOST]
    client = build_read_client(
        async_get_clientsession(hass), host, int(entry.data.get(CONF_HTTP_PORT, DEFAULT_HTTP_PORT))
    )
    executor: CommandExecutor | None = None
    if entry.options.get(CONF_WRITE_ENABLED, False):
        executor = build_executor(host, int(entry.data.get(CONF_TCP_PORT, DEFAULT_TCP_PORT)))

    interval = int(entry.options.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL))
    coordinator = WolfCwlCoordinator(hass, entry, client, executor, interval)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = WolfCwlRuntimeData(coordinator, executor)

    dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={device_identifier(entry)},
        manufacturer=DEVICE_MANUFACTURER,
        model=DEVICE_MODEL,
        name=entry.title,
        sw_version=coordinator.data.status.version if coordinator.data else None,
    )
    registry = er.async_get(hass)
    # The fan stage was a select before 0.5.0.
    if old := registry.async_get_entity_id(Platform.SELECT, DOMAIN, f"{DOMAIN}_fan_stage"):
        registry.async_remove(old)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: WolfCwlConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
