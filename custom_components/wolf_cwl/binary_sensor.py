"""Read-only binary sensors: the filter change warning."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import WolfCwlConfigEntry
from .entity import WolfCwlEntity, known_keys

DESCRIPTIONS: tuple[BinarySensorEntityDescription, ...] = (
    BinarySensorEntityDescription(key="filter_dirty", device_class=BinarySensorDeviceClass.PROBLEM),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WolfCwlConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    known = known_keys(entry)
    async_add_entities(
        WolfCwlBinarySensor(entry, description)
        for description in DESCRIPTIONS
        if description.key in known
    )


class WolfCwlBinarySensor(WolfCwlEntity, BinarySensorEntity):
    def __init__(
        self, entry: WolfCwlConfigEntry, description: BinarySensorEntityDescription
    ) -> None:
        super().__init__(entry, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        reading = self.reading
        return reading.value if reading is not None and isinstance(reading.value, bool) else None
