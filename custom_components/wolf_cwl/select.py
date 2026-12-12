"""The fan stage control. Exists only with write mode on; the read-only stage is a sensor.

The state is always the stage ebusd last read from the CWL. A stage the user chose is in the
``requested_option`` attribute until a later reading shows that the unit kept it, or did not.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import WolfCwlConfigEntry
from .catalog import MESSAGE_BY_KEY
from .const import DOMAIN
from .entity import WolfCwlEntity, known_keys
from .errors import CommandRejectedError, EbusdCommandError, WolfCwlError


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WolfCwlConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    if entry.runtime_data.executor is None:
        return
    known = known_keys(entry)
    writable = [m.key for m in MESSAGE_BY_KEY.values() if m.writable and m.key in known]
    async_add_entities(WolfCwlSelect(entry, key) for key in writable)


class WolfCwlSelect(WolfCwlEntity, SelectEntity):
    def __init__(self, entry: WolfCwlConfigEntry, key: str) -> None:
        super().__init__(entry, key)
        self._attr_options = list(MESSAGE_BY_KEY[key].options)

    @property
    def current_option(self) -> str | None:
        reading = self.reading
        return reading.value if reading is not None and isinstance(reading.value, str) else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        request = self.coordinator.requests.get(self._key)
        return {"requested_option": request.value if request else None}

    async def async_select_option(self, option: str) -> None:
        try:
            await self.coordinator.async_send(self._key, option)
        except CommandRejectedError as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="command_rejected",
                translation_placeholders={"reason": str(err)},
            ) from err
        except EbusdCommandError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_refused",
                translation_placeholders={"reason": str(err)},
            ) from err
        except WolfCwlError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"reason": str(err)},
            ) from err
