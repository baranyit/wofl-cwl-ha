"""Setup, entities, bus safety, the fan stage control and diagnostics."""

from __future__ import annotations

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.wolf_cwl.catalog import DEFAULT_MAX_AGE
from custom_components.wolf_cwl.diagnostics import async_get_config_entry_diagnostics

from ..fakes import NOW, FakeEbusd, message
from .conftest import HOST, make_entry


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_entities_and_values(hass: HomeAssistant, ebusd: FakeEbusd) -> None:
    await _setup(hass, make_entry())
    assert hass.states.get("sensor.wolf_cwl_outdoor_air_temperature").state == "3.5"
    assert hass.states.get("sensor.wolf_cwl_extract_air_humidity") is None  # no RH sensor
    assert hass.states.get("sensor.wolf_cwl_supply_air_flow").state == "180.0"
    assert hass.states.get("sensor.wolf_cwl_extract_air_flow").state == "175.0"
    assert hass.states.get("sensor.wolf_cwl_fan_stage").state == "2"
    assert hass.states.get("sensor.wolf_cwl_bypass").state == "closed"
    assert hass.states.get("binary_sensor.wolf_cwl_filter").state == "off"
    registry = er.async_get(hass)
    entity = registry.async_get("sensor.wolf_cwl_extract_air_temperature")
    assert entity is not None and entity.unique_id == "wolf_cwl_extract_air_temperature"
    bypass = registry.async_get("sensor.wolf_cwl_bypass")
    assert bypass is not None and bypass.unique_id == "wolf_cwl_bypass_state"


async def test_reads_never_touch_the_bus(hass: HomeAssistant, ebusd: FakeEbusd) -> None:
    entry = make_entry()
    await _setup(hass, entry)
    await entry.runtime_data.coordinator.async_refresh()
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    await hass.config_entries.async_unload(entry.entry_id)
    assert set(ebusd.paths) == {"/data/cwl"}
    assert ebusd.lines == []


async def test_no_select_without_write_mode(hass: HomeAssistant, ebusd: FakeEbusd) -> None:
    await _setup(hass, make_entry())
    assert hass.states.get("select.wolf_cwl_fan_stage") is None


async def test_no_select_in_the_read_phase_even_with_write_mode(
    hass: HomeAssistant, ebusd: FakeEbusd
) -> None:
    await _setup(hass, make_entry(write_enabled=True))
    assert hass.states.get("select.wolf_cwl_fan_stage") is None
    assert ebusd.lines == []


async def test_messages_missing_from_the_csv_get_no_entity(
    hass: HomeAssistant, ebusd: FakeEbusd
) -> None:
    del ebusd.messages["SupplyAirFlow"]
    await _setup(hass, make_entry())
    assert hass.states.get("sensor.wolf_cwl_supply_air_flow") is None
    assert hass.states.get("sensor.wolf_cwl_supply_fan_speed") is not None


async def test_stale_value_is_unavailable(hass: HomeAssistant, ebusd: FakeEbusd) -> None:
    ebusd.messages["ExtractAirTemp"] = message(
        "ExtractAirTemp", 21.0, lastup=NOW - DEFAULT_MAX_AGE - 10
    )
    await _setup(hass, make_entry())
    assert hass.states.get("sensor.wolf_cwl_extract_air_temperature").state == STATE_UNAVAILABLE


async def test_unreachable_ebusd_retries_setup(hass: HomeAssistant, ebusd: FakeEbusd) -> None:
    ebusd.reachable = False
    entry = make_entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


@pytest.mark.usefixtures("writable_fan_stage")
async def test_fan_stage_write(hass: HomeAssistant, ebusd: FakeEbusd) -> None:
    await _setup(hass, make_entry(write_enabled=True))
    assert hass.states.get("select.wolf_cwl_fan_stage").state == "2"
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": "select.wolf_cwl_fan_stage", "option": "3"},
        blocking=True,
    )
    assert ebusd.lines == ["write -c cwl FanStage 3"]
    await hass.async_block_till_done()
    assert hass.states.get("select.wolf_cwl_fan_stage").state == "3"


@pytest.mark.usefixtures("writable_fan_stage")
async def test_invalid_option_is_refused_without_io(hass: HomeAssistant, ebusd: FakeEbusd) -> None:
    await _setup(hass, make_entry(write_enabled=True))
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            "select",
            "select_option",
            {"entity_id": "select.wolf_cwl_fan_stage", "option": "9"},
            blocking=True,
        )
    assert ebusd.lines == []


@pytest.mark.usefixtures("writable_fan_stage")
async def test_readonly_ebusd_refusal_is_shown(hass: HomeAssistant, ebusd: FakeEbusd) -> None:
    ebusd.answer = "ERR: read-only"
    await _setup(hass, make_entry(write_enabled=True))
    with pytest.raises(HomeAssistantError, match="read-only"):
        await hass.services.async_call(
            "select",
            "select_option",
            {"entity_id": "select.wolf_cwl_fan_stage", "option": "1"},
            blocking=True,
        )
    assert len(ebusd.lines) == 1


async def test_diagnostics_redact_the_host(hass: HomeAssistant, ebusd: FakeEbusd) -> None:
    entry = make_entry(write_enabled=True)
    await _setup(hass, entry)
    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert HOST not in str(diagnostics)
    assert diagnostics["ebusd"]["signal"] is True
    assert diagnostics["readings"]["fan_stage"]["value"] == "2"
    assert diagnostics["write"] == {"enabled": True, "writes_sent": 0, "errors": []}
