"""Setup, entities, bus safety, the fan stage control and diagnostics."""

from __future__ import annotations

import asyncio
from typing import Any
from unittest.mock import patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.wolf_cwl.catalog import DEFAULT_MAX_AGE
from custom_components.wolf_cwl.diagnostics import async_get_config_entry_diagnostics
from custom_components.wolf_cwl.errors import EbusdCommandError

from ..fakes import NOW, FakeEbusd, message
from .conftest import HOST, make_entry

FAN = "fan.wolf_cwl_ventilation"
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


async def test_no_control_without_write_mode(hass: HomeAssistant, ebusd: FakeEbusd) -> None:
    await _setup(hass, make_entry())
    assert hass.states.get(FAN) is None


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


async def _call(hass: HomeAssistant, service: str, **data: Any) -> None:
    await hass.services.async_call("fan", service, {"entity_id": FAN, **data}, blocking=True)
    await hass.async_block_till_done()


async def _set(hass: HomeAssistant, percentage: int) -> None:
    await _call(hass, "set_percentage", percentage=percentage)


def _percentage(hass: HomeAssistant) -> int:
    state = hass.states.get(FAN)
    assert state is not None
    assert state.state == ("on" if state.attributes["percentage"] else "off")
    return state.attributes["percentage"]


async def _refresh_at(hass: HomeAssistant, entry: MockConfigEntry, seconds: int) -> int:
    coordinator = entry.runtime_data.coordinator
    with patch.object(type(coordinator), "now", return_value=float(NOW + seconds)):
        await coordinator.async_refresh()
    await hass.async_block_till_done()
    return _percentage(hass)


async def test_setup_with_write_mode_writes_nothing(hass: HomeAssistant, ebusd: FakeEbusd) -> None:
    entry = make_entry(write_enabled=True)
    await _setup(hass, entry)
    await entry.runtime_data.coordinator.async_refresh()
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert _percentage(hass) == 66
    entity = er.async_get(hass).async_get(FAN)
    assert entity is not None and entity.unique_id == "wolf_cwl_fan_stage"
    assert ebusd.lines == []


async def test_the_select_of_0_4_is_removed(hass: HomeAssistant, ebusd: FakeEbusd) -> None:
    entry = make_entry(write_enabled=True)
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    old = registry.async_get_or_create(
        "select", "wolf_cwl", "wolf_cwl_fan_stage", config_entry=entry
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert registry.async_get(old.entity_id) is None
    assert registry.async_get("sensor.wolf_cwl_fan_stage") is not None


@pytest.mark.parametrize(
    ("stage", "percentage"), [(0, 0), (1, 33), (2, 66), (3, 100)], ids=["0", "1", "2", "3"]
)
async def test_each_stage_is_shown_as_a_percentage(
    hass: HomeAssistant, ebusd: FakeEbusd, stage: int, percentage: int
) -> None:
    ebusd.messages["FanStage"] = message("FanStage", stage)
    await _setup(hass, make_entry(write_enabled=True))
    assert _percentage(hass) == percentage


@pytest.mark.parametrize(
    ("percentage", "stage"),
    # The frontend cuts off (66), others round (67) or add a cut-off step (Alexa: 66 + 33 = 99).
    [(0, 0), (33, 1), (34, 1), (66, 2), (67, 2), (99, 3), (100, 3)],
)
async def test_each_step_sets_its_stage(
    hass: HomeAssistant, ebusd: FakeEbusd, percentage: int, stage: int
) -> None:
    await _setup(hass, make_entry(write_enabled=True))
    await _set(hass, percentage)
    assert ebusd.lines == [f"write -c cwl FanStageSet {stage}", f"write -c cwl FanStageNow {stage}"]


@pytest.mark.parametrize("percentage", [1, 32, 35, 50, 65, 68, 98])
async def test_a_percentage_between_the_stages_is_refused_without_io(
    hass: HomeAssistant, ebusd: FakeEbusd, percentage: int
) -> None:
    await _setup(hass, make_entry(write_enabled=True))
    with pytest.raises(ServiceValidationError):
        await _set(hass, percentage)
    assert ebusd.lines == []
    assert _percentage(hass) == 66


async def test_turn_off_is_stage_0_and_turn_on_is_stage_1(
    hass: HomeAssistant, ebusd: FakeEbusd
) -> None:
    await _setup(hass, make_entry(write_enabled=True))
    await _call(hass, "turn_off")
    assert ebusd.lines == ["write -c cwl FanStageSet 0", "write -c cwl FanStageNow 0"]
    assert _percentage(hass) == 0
    ebusd.lines.clear()
    await _call(hass, "turn_on")
    assert ebusd.lines == ["write -c cwl FanStageSet 1", "write -c cwl FanStageNow 1"]
    assert _percentage(hass) == 33


async def test_turn_on_keeps_the_stage_of_a_running_fan(
    hass: HomeAssistant, ebusd: FakeEbusd
) -> None:
    await _setup(hass, make_entry(write_enabled=True))
    await _call(hass, "turn_on")
    assert ebusd.lines == []
    await _call(hass, "turn_on", percentage=100)
    assert ebusd.lines == PANEL_THEN_CWL


async def test_a_chosen_stage_is_shown_at_once_and_stays(
    hass: HomeAssistant, ebusd: FakeEbusd
) -> None:
    entry = make_entry(write_enabled=True)
    await _setup(hass, entry)
    await _set(hass, 100)
    assert ebusd.lines == PANEL_THEN_CWL
    assert _percentage(hass) == 100
    assert hass.states.get("sensor.wolf_cwl_fan_stage").state == "2", "the sensor only shows reads"

    assert await _refresh_at(hass, entry, 30) == 100, "ebusd has not read the CWL again"
    ebusd.poll_stage(NOW + 40)
    assert await _refresh_at(hass, entry, 40) == 100
    ebusd.keep_alive(NOW + 100)
    assert await _refresh_at(hass, entry, 100) == 100
    assert hass.states.get("sensor.wolf_cwl_fan_stage").state == "3"
    assert ebusd.lines == PANEL_THEN_CWL
    assert not entry.runtime_data.executor.errors


async def test_a_chosen_stage_is_shown_while_it_is_being_sent(
    hass: HomeAssistant, ebusd: FakeEbusd
) -> None:
    await _setup(hass, make_entry(write_enabled=True))
    ebusd.hold = asyncio.Event()
    action = hass.async_create_task(_set(hass, 100))
    async with asyncio.timeout(1):
        await ebusd.writing.wait()
    assert _percentage(hass) == 100
    ebusd.hold.set()
    await action


async def test_the_next_reading_takes_back_a_stage_the_unit_does_not_have(
    hass: HomeAssistant, ebusd: FakeEbusd, caplog: pytest.LogCaptureFixture
) -> None:
    entry = make_entry(write_enabled=True)
    await _setup(hass, entry)
    await _set(hass, 100)
    ebusd.panel_stage = 2  # the panel ignored the write
    ebusd.keep_alive(NOW + 20)
    assert await _refresh_at(hass, entry, 20) == 66
    ebusd.keep_alive(NOW + 80)
    assert await _refresh_at(hass, entry, 80) == 66
    assert ebusd.lines == PANEL_THEN_CWL, "reported, not repeated"
    assert "fan_stage=3: the unit did not keep it" in caplog.text
    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostics["write"]["writes_sent"] == 2
    assert diagnostics["write"]["errors"] == ["fan_stage=3: the unit did not keep it"]


async def test_a_change_on_the_panel_after_the_confirmation_is_shown(
    hass: HomeAssistant, ebusd: FakeEbusd
) -> None:
    entry = make_entry(write_enabled=True)
    await _setup(hass, entry)
    await _set(hass, 100)
    ebusd.poll_stage(NOW + 20)
    assert await _refresh_at(hass, entry, 20) == 100
    ebusd.panel_stage = 1
    ebusd.keep_alive(NOW + 50)
    assert await _refresh_at(hass, entry, 50) == 33


async def test_without_the_direct_write_the_panel_gets_time_to_pass_the_stage_on(
    hass: HomeAssistant, ebusd: FakeEbusd
) -> None:
    ebusd.answers["FanStageNow"] = "ERR: SYN received"
    entry = make_entry(write_enabled=True)
    await _setup(hass, entry)
    await _set(hass, 100)
    ebusd.poll_stage(NOW + 20)  # the CWL still runs the old stage
    assert await _refresh_at(hass, entry, 20) == 100
    ebusd.keep_alive(NOW + 80)
    assert await _refresh_at(hass, entry, 80) == 100
    assert hass.states.get("sensor.wolf_cwl_fan_stage").state == "3"


async def test_the_wait_for_the_panel_starts_when_the_write_went_out(
    hass: HomeAssistant, ebusd: FakeEbusd
) -> None:
    """Not when the user chose the stage: the action may have waited for another one."""
    ebusd.answers["FanStageNow"] = "ERR: SYN received"
    entry = make_entry(write_enabled=True)
    await _setup(hass, entry)
    coordinator = entry.runtime_data.coordinator
    with patch.object(type(coordinator), "now", side_effect=[NOW, *[NOW + 20] * 9]):
        await _set(hass, 100)
    ebusd.poll_stage(NOW + 80)
    assert await _refresh_at(hass, entry, 80) == 100
    ebusd.keep_alive(NOW + 96)
    assert await _refresh_at(hass, entry, 96) == 100
    assert not [e for e in entry.runtime_data.executor.errors if "keep" in e]


async def test_without_a_new_reading_the_request_is_given_up(
    hass: HomeAssistant, ebusd: FakeEbusd
) -> None:
    entry = make_entry(write_enabled=True)
    await _setup(hass, entry)
    await _set(hass, 100)
    assert await _refresh_at(hass, entry, 200) == 100
    assert await _refresh_at(hass, entry, 400) == 66
    assert list(entry.runtime_data.executor.errors) == ["fan_stage=3: no new reading confirmed it"]


@pytest.mark.parametrize("answer", ["ERR: SYN received", "ERR: read-only"])
async def test_a_write_that_did_not_go_out_is_an_error_and_not_shown(
    hass: HomeAssistant, ebusd: FakeEbusd, answer: str
) -> None:
    ebusd.answers["FanStageSet"] = answer
    await _setup(hass, make_entry(write_enabled=True))
    with pytest.raises(HomeAssistantError, match=answer.removeprefix("ERR: ")):
        await _set(hass, 100)
    assert len(ebusd.lines) == 1
    assert _percentage(hass) == 66


async def test_a_cancelled_action_still_reaches_the_cwl(
    hass: HomeAssistant, ebusd: FakeEbusd
) -> None:
    """A restarted script must not leave the pair of writes half done."""
    entry = make_entry(write_enabled=True)
    await _setup(hass, entry)
    ebusd.hold = asyncio.Event()
    action = hass.async_create_task(entry.runtime_data.coordinator.async_send("fan_stage", "3"))
    async with asyncio.timeout(1):
        await ebusd.writing.wait()
    action.cancel()
    with pytest.raises(asyncio.CancelledError):
        await action
    ebusd.hold.set()
    await hass.async_block_till_done()
    assert ebusd.lines == PANEL_THEN_CWL
    assert await _refresh_at(hass, entry, 10) == 100


async def test_a_lost_answer_shows_the_last_reading_and_is_still_watched(
    hass: HomeAssistant, ebusd: FakeEbusd
) -> None:
    ebusd.lose_answer = True
    entry = make_entry(write_enabled=True)
    await _setup(hass, entry)
    with pytest.raises(HomeAssistantError, match="connection lost"):
        await _set(hass, 100)
    assert ebusd.lines == PANEL_THEN_CWL[:1]
    assert _percentage(hass) == 66
    ebusd.panel_stage = 2  # the panel had not taken it
    ebusd.keep_alive(NOW + 100)
    assert await _refresh_at(hass, entry, 100) == 66
    assert entry.runtime_data.executor.errors[-1] == "fan_stage=3: the unit did not keep it"


async def test_a_failed_change_shows_the_one_before(hass: HomeAssistant, ebusd: FakeEbusd) -> None:
    await _setup(hass, make_entry(write_enabled=True))
    await _set(hass, 100)
    ebusd.answers["FanStageSet"] = "ERR: SYN received"
    with pytest.raises(HomeAssistantError):
        await _set(hass, 33)
    assert _percentage(hass) == 100


async def test_two_failed_changes_at_once_leave_the_last_reading(
    hass: HomeAssistant, ebusd: FakeEbusd
) -> None:
    entry = make_entry(write_enabled=True)
    await _setup(hass, entry)
    ebusd.answers["FanStageSet"] = "ERR: SYN received"
    ebusd.hold = asyncio.Event()
    send = entry.runtime_data.coordinator.async_send
    actions = asyncio.gather(send("fan_stage", "3"), send("fan_stage", "1"), return_exceptions=True)
    async with asyncio.timeout(1):
        await ebusd.writing.wait()
    ebusd.hold.set()
    assert [type(result) for result in await actions] == [EbusdCommandError] * 2
    await hass.async_block_till_done()
    assert _percentage(hass) == 66


async def test_the_latest_choice_is_shown_at_once(hass: HomeAssistant, ebusd: FakeEbusd) -> None:
    await _setup(hass, make_entry(write_enabled=True))
    for percentage in (100, 33):
        await _set(hass, percentage)
        assert _percentage(hass) == percentage


async def test_diagnostics_redact_the_host(hass: HomeAssistant, ebusd: FakeEbusd) -> None:
    entry = make_entry(write_enabled=True)
    await _setup(hass, entry)
    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert HOST not in str(diagnostics)
    assert diagnostics["ebusd"]["signal"] is True
    assert diagnostics["readings"]["fan_stage"]["value"] == "2"
    assert diagnostics["write"] == {"enabled": True, "writes_sent": 0, "errors": []}
