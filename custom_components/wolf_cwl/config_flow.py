"""Config, reconfigure and options flows. Setup only reads ebusd's ``/data`` once."""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlowWithReload
from homeassistant.const import CONF_HOST, CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    CONF_HTTP_PORT,
    CONF_POLL_INTERVAL,
    CONF_TCP_PORT,
    CONF_WRITE_ENABLED,
    DEFAULT_HTTP_PORT,
    DEFAULT_NAME,
    DEFAULT_POLL_INTERVAL,
    DEFAULT_TCP_PORT,
    DOMAIN,
    MAX_POLL_INTERVAL,
    MIN_POLL_INTERVAL,
)
from .errors import ProtocolError, TransportError, WolfCwlError
from .runtime import build_read_client

if TYPE_CHECKING:
    from . import WolfCwlConfigEntry

PORT = vol.All(vol.Coerce(int), vol.Range(min=1, max=65535))


def _connection_schema(defaults: Mapping[str, Any], with_name: bool) -> vol.Schema:
    fields: dict[Any, Any] = {}
    if with_name:
        fields[vol.Required(CONF_NAME, default=defaults.get(CONF_NAME, DEFAULT_NAME))] = str
    fields[vol.Required(CONF_HOST, default=defaults.get(CONF_HOST, vol.UNDEFINED))] = str
    fields[
        vol.Required(CONF_HTTP_PORT, default=defaults.get(CONF_HTTP_PORT, DEFAULT_HTTP_PORT))
    ] = PORT
    fields[vol.Required(CONF_TCP_PORT, default=defaults.get(CONF_TCP_PORT, DEFAULT_TCP_PORT))] = (
        PORT
    )
    return vol.Schema(fields)


class WolfCwlConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def _probe(self, data: Mapping[str, Any]) -> str | None:
        """Error key, or ``None`` when an ebusd answers. One GET of ``/data``, nothing else."""
        client = build_read_client(
            async_get_clientsession(self.hass), data[CONF_HOST], int(data[CONF_HTTP_PORT])
        )
        try:
            await client.probe()
        except TransportError:
            return "cannot_connect"
        except ProtocolError:
            return "not_ebusd"
        except WolfCwlError:
            return "unknown"
        return None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            await self.async_set_unique_id(DOMAIN)
            self._abort_if_unique_id_configured()
            error = await self._probe(user_input)
            if error is None:
                return self.async_create_entry(
                    title=user_input[CONF_NAME],
                    data=user_input,
                    options={
                        CONF_POLL_INTERVAL: DEFAULT_POLL_INTERVAL,
                        CONF_WRITE_ENABLED: False,
                    },
                )
            errors["base"] = error
        return self.async_show_form(
            step_id="user", data_schema=_connection_schema(user_input or {}, True), errors=errors
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {**entry.data, **user_input}
            error = await self._probe(data)
            if error is None:
                return self.async_update_reload_and_abort(entry, data=data)
            errors["base"] = error
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_connection_schema(user_input or entry.data, False),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: WolfCwlConfigEntry) -> WolfCwlOptionsFlow:
        return WolfCwlOptionsFlow()


class WolfCwlOptionsFlow(OptionsFlowWithReload):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        current = self.config_entry.options
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_POLL_INTERVAL,
                    default=current.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL),
                ): vol.All(
                    vol.Coerce(int), vol.Range(min=MIN_POLL_INTERVAL, max=MAX_POLL_INTERVAL)
                ),
                vol.Required(
                    CONF_WRITE_ENABLED, default=current.get(CONF_WRITE_ENABLED, False)
                ): bool,
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
