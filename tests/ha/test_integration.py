"""Setup, entities, bus safety, the fan stage control and diagnostics."""

from __future__ import annotations

import asyncio
from unittest.mock import patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.wolf_cwl.catalog import DEFAULT_MAX_AGE
from custom_components.wolf_cwl.diagnostics import async_get_config_entry_diagnostics

from ..fakes import NOW, FakeEbusd, message
from .conftest import HOST, make_entry

SELECT = "select.wolf_cwl_fan_stage"
PANEL_THEN_CWL = ["write -c cwl FanStageSet 3", "write -c cwl FanStageNow 3"]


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


async def _select(hass: HomeAssistant, option: str) -> None:
    await hass.services.async_call(
        "select", "select_option", {"entity_id": SELECT, "option": option}, blocking=True
    )
    await hass.async_block_till_done()


async def test_setup_with_write_mode_writes_nothing(hass: HomeAssistant, ebusd: FakeEbusd) -> None:
    entry = make_entry(write_enabled=True)
    await _setup(hass, entry)
    await entry.runtime_data.coordinator.async_refresh()
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(SELECT).state == "2"
    assert ebusd.lines == []


async def _refresh_at(hass: HomeAssistant, entry: MockConfigEntry, seconds: int) -> State:
    coordinator = entry.runtime_data.coordinator
    with patch.object(type(coordinator), "now", return_value=float(NOW + seconds)):
        await coordinator.async_refresh()
    await hass.async_block_till_done()
    state = hass.states.get(SELECT)
    assert state is not None
    return state


async def test_a_chosen_stage_stays_requested_until_the_panel_kept_it(
    hass: HomeAssistant, ebusd: FakeEbusd
) -> None:
    entry = make_entry(write_enabled=True)
    await _setup(hass, entry)
    await _select(hass, "3")
    assert ebusd.lines == PANEL_THEN_CWL
    state = hass.states.get(SELECT)
    assert state.state == "2", "ebusd has not read the CWL again: no guess"
    assert state.attributes["requested_option"] == "3"

    ebusd.poll_stage(NOW + 10)
    state = await _refresh_at(hass, entry, 10)
    assert state.state == "3", "the CWL switched at once"
    assert state.attributes["requested_option"] == "3", "the panel may still take it back"

    ebusd.keep_alive(NOW + 100)
    state = await _refresh_at(hass, entry, 100)
    assert state.state == "3" and state.attributes["requested_option"] is None
    assert hass.states.get("sensor.wolf_cwl_fan_stage").state == "3"
    assert ebusd.lines == PANEL_THEN_CWL
    assert not entry.runtime_data.executor.errors


async def test_a_stage_the_panel_takes_back_is_reported_not_repeated(
    hass: HomeAssistant, ebusd: FakeEbusd, caplog: pytest.LogCaptureFixture
) -> None:
    entry = make_entry(write_enabled=True)
    await _setup(hass, entry)
    await _select(hass, "3")
    ebusd.panel_stage = 2  # the panel ignored the write
    ebusd.keep_alive(NOW + 100)
    state = await _refresh_at(hass, entry, 100)
    assert state.state == "2" and state.attributes["requested_option"] is None
    assert ebusd.lines == PANEL_THEN_CWL
    assert "fan_stage=3: the unit did not keep it" in caplog.text
    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostics["write"]["writes_sent"] == 2
    assert diagnostics["write"]["errors"] == ["fan_stage=3: the unit did not keep it"]


async def test_without_a_new_reading_the_request_is_given_up(
    hass: HomeAssistant, ebusd: FakeEbusd
) -> None:
    entry = make_entry(write_enabled=True)
    await _setup(hass, entry)
    await _select(hass, "3")
    assert (await _refresh_at(hass, entry, 200)).attributes["requested_option"] == "3"
    assert (await _refresh_at(hass, entry, 400)).attributes["requested_option"] is None
    assert list(entry.runtime_data.executor.errors) == ["fan_stage=3: no new reading confirmed it"]


async def test_a_broken_transmission_is_shown_and_not_pending(
    hass: HomeAssistant, ebusd: FakeEbusd
) -> None:
    ebusd.answers["FanStageSet"] = "ERR: SYN received"
    await _setup(hass, make_entry(write_enabled=True))
    with pytest.raises(HomeAssistantError, match="SYN received"):
        await _select(hass, "3")
    assert len(ebusd.lines) == 1
    assert hass.states.get(SELECT).attributes["requested_option"] is None


async def test_a_cancelled_action_still_reaches_the_cwl(
    hass: HomeAssistant, ebusd: FakeEbusd
) -> None:
    """A restarted script must not leave the pair of writes half done."""
    entry = make_entry(write_enabled=True)
    await _setup(hass, entry)
    ebusd.hold = asyncio.Event()
    action = hass.async_create_task(entry.runtime_data.coordinator.async_send("fan_stage", "3"))
    await ebusd.writing.wait()
    action.cancel()
    with pytest.raises(asyncio.CancelledError):
        await action
    ebusd.hold.set()
    await hass.async_block_till_done()
    assert ebusd.lines == PANEL_THEN_CWL
    assert (await _refresh_at(hass, entry, 10)).attributes["requested_option"] == "3"


async def test_a_lost_answer_is_an_error_but_the_outcome_is_still_watched(
    hass: HomeAssistant, ebusd: FakeEbusd
) -> None:
    ebusd.lose_answer = True
    entry = make_entry(write_enabled=True)
    await _setup(hass, entry)
    with pytest.raises(HomeAssistantError, match="connection lost"):
        await _select(hass, "3")
    assert ebusd.lines == PANEL_THEN_CWL[:1]
    assert hass.states.get(SELECT).attributes["requested_option"] == "3"
    ebusd.keep_alive(NOW + 100)  # the panel had taken it
    state = await _refresh_at(hass, entry, 100)
    assert state.state == "3" and state.attributes["requested_option"] is None


async def test_a_failed_change_keeps_watching_the_one_before(
    hass: HomeAssistant, ebusd: FakeEbusd
) -> None:
    await _setup(hass, make_entry(write_enabled=True))
    await _select(hass, "3")
    ebusd.answers["FanStageSet"] = "ERR: SYN received"
    with pytest.raises(HomeAssistantError):
        await _select(hass, "1")
    assert hass.states.get(SELECT).attributes["requested_option"] == "3"


async def test_the_latest_choice_is_shown_at_once(hass: HomeAssistant, ebusd: FakeEbusd) -> None:
    await _setup(hass, make_entry(write_enabled=True))
    for option in ("3", "1"):
        await _select(hass, option)
        assert hass.states.get(SELECT).attributes["requested_option"] == option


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


async def test_readonly_ebusd_refusal_is_shown(hass: HomeAssistant, ebusd: FakeEbusd) -> None:
    ebusd.answers["FanStageSet"] = "ERR: read-only"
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
