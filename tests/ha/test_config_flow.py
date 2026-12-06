"""Config, reconfigure and options flows."""

from __future__ import annotations

import pytest
from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.wolf_cwl.const import (
    CONF_HTTP_PORT,
    CONF_POLL_INTERVAL,
    CONF_TCP_PORT,
    CONF_WRITE_ENABLED,
    DOMAIN,
)
from custom_components.wolf_cwl.errors import ProtocolError

from ..fakes import FakeEbusd
from .conftest import HOST, make_entry

USER_INPUT = {CONF_NAME: "Wolf CWL", CONF_HOST: HOST, CONF_HTTP_PORT: 8080, CONF_TCP_PORT: 8888}


async def test_user_flow_creates_a_read_only_entry(hass: HomeAssistant, ebusd: FakeEbusd) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == USER_INPUT
    assert result["options"] == {CONF_POLL_INTERVAL: 30, CONF_WRITE_ENABLED: False}
    assert ebusd.paths[0] == "/data"
    assert ebusd.lines == []


async def test_unreachable_ebusd(hass: HomeAssistant, ebusd: FakeEbusd) -> None:
    ebusd.reachable = False
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}


async def test_not_ebusd(hass: HomeAssistant, ebusd: FakeEbusd, monkeypatch: object) -> None:
    async def not_json(path: str) -> object:
        raise ProtocolError("html")

    ebusd.get_json = not_json  # type: ignore[method-assign]
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["errors"] == {"base": "not_ebusd"}


async def test_single_instance(hass: HomeAssistant, ebusd: FakeEbusd) -> None:
    make_entry().add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "single_instance_allowed"


async def test_reconfigure_changes_the_address(hass: HomeAssistant, ebusd: FakeEbusd) -> None:
    entry = make_entry()
    entry.add_to_hass(hass)
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_HTTP_PORT: 8081, CONF_TCP_PORT: 8889}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data[CONF_HTTP_PORT] == 8081 and entry.data[CONF_TCP_PORT] == 8889


@pytest.mark.usefixtures("writable_fan_stage")
async def test_options_enable_writing(hass: HomeAssistant, ebusd: FakeEbusd) -> None:
    entry = make_entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_POLL_INTERVAL: 15, CONF_WRITE_ENABLED: True}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options == {CONF_POLL_INTERVAL: 15, CONF_WRITE_ENABLED: True}
    assert hass.states.get("select.wolf_cwl_fan_stage") is not None
