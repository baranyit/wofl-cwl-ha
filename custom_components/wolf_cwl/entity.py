"""Base entity. Properties read the coordinator snapshot only; no I/O."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import WolfCwlConfigEntry, device_identifier
from .const import DOMAIN
from .coordinator import WolfCwlCoordinator
from .models import Reading


def unique_id_for(key: str) -> str:
    return f"{DOMAIN}_{key}"


def known_keys(entry: WolfCwlConfigEntry) -> frozenset[str]:
    """Messages ebusd's CSV defines at setup; the others get no entity."""
    data = entry.runtime_data.coordinator.data
    return data.known if data else frozenset()


class WolfCwlEntity(CoordinatorEntity[WolfCwlCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, entry: WolfCwlConfigEntry, key: str) -> None:
        super().__init__(entry.runtime_data.coordinator)
        self._key = key
        self._attr_unique_id = unique_id_for(key)
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(identifiers={device_identifier(entry)})

    @property
    def reading(self) -> Reading | None:
        data = self.coordinator.data
        return data.readings.get(self._key) if data else None

    @property
    def available(self) -> bool:
        return super().available and self.reading is not None
