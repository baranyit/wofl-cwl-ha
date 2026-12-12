"""The fan stage control. Exists only with write mode on; the stage as read is a sensor.

Off is stage 0 (humidity protection: the unit keeps running), the three speeds are stages 1 to 3. A
chosen stage is shown at once; the first reading that can show the write's effect decides what is
shown next (``coordinator.RequestedValue``).
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.fan import FanEntity, FanEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import WolfCwlConfigEntry
from .catalog import FAN_STAGES
from .const import DOMAIN
from .entity import WolfCwlEntity, known_keys
from .errors import CommandRejectedError, EbusdCommandError, RejectReason, WolfCwlError

KEY = "fan_stage"
SPEED_COUNT = len(FAN_STAGES) - 1
TURN_ON_STAGE = "1"


# The steps are thirds. Clients cut them off, round them, or add a cut-off step to one (66 + 33), so
# the whole numbers next to a step mean it too. Anything else is refused, not rounded to a stage.
STAGE_BY_PERCENTAGE = {0: "0", 33: "1", 34: "1", 66: "2", 67: "2", 99: "3", 100: "3"}


def stage_to_percentage(stage: str) -> int:
    return int(stage) * 100 // SPEED_COUNT


def percentage_to_stage(percentage: int) -> str:
    if (stage := STAGE_BY_PERCENTAGE.get(percentage)) is None:
        steps = ", ".join(str(stage_to_percentage(stage)) for stage in FAN_STAGES)
        raise CommandRejectedError(
            RejectReason.INVALID_VALUE, f"{percentage} % is not one of {steps}"
        )
    return stage


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WolfCwlConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    if entry.runtime_data.executor is not None and KEY in known_keys(entry):
        async_add_entities([WolfCwlFan(entry, KEY)])


class WolfCwlFan(WolfCwlEntity, FanEntity):
    _attr_supported_features = (
        FanEntityFeature.SET_SPEED | FanEntityFeature.TURN_ON | FanEntityFeature.TURN_OFF
    )
    _attr_speed_count = SPEED_COUNT

    @property
    def percentage(self) -> int | None:
        stage = self.coordinator.requested_value(self._key)
        if stage is None and self.reading is not None:
            stage = str(self.reading.value)
        return None if stage is None else stage_to_percentage(stage)

    async def async_turn_on(
        self, percentage: int | None = None, preset_mode: str | None = None, **kwargs: Any
    ) -> None:
        if percentage is not None:
            await self.async_set_percentage(percentage)
        elif not self.is_on:  # a running fan keeps its stage
            await self.async_set_percentage(stage_to_percentage(TURN_ON_STAGE))

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.async_set_percentage(0)

    async def async_set_percentage(self, percentage: int) -> None:
        try:
            await self.coordinator.async_send(self._key, percentage_to_stage(percentage))
        except CommandRejectedError as err:
            raise _error(ServiceValidationError, "command_rejected", err) from err
        except EbusdCommandError as err:
            raise _error(HomeAssistantError, "command_refused", err) from err
        except WolfCwlError as err:
            raise _error(HomeAssistantError, "command_failed", err) from err


def _error(kind: type[HomeAssistantError], key: str, err: WolfCwlError) -> HomeAssistantError:
    return kind(
        translation_domain=DOMAIN,
        translation_key=key,
        translation_placeholders={"reason": str(err)},
    )
