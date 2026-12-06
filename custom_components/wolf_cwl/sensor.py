"""Read-only sensors: temperatures, humidity, fan speeds, air flows, bypass and fan stage."""

from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    REVOLUTIONS_PER_MINUTE,
    UnitOfTemperature,
    UnitOfVolumeFlowRate,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import WolfCwlConfigEntry
from .catalog import BYPASS_STATES, FAN_STAGES
from .entity import WolfCwlEntity, known_keys


def _temperature(key: str) -> SensorEntityDescription:
    return SensorEntityDescription(
        key=key,
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
    )


def _fan_speed(key: str) -> SensorEntityDescription:
    return SensorEntityDescription(
        key=key,
        native_unit_of_measurement=REVOLUTIONS_PER_MINUTE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
    )


def _air_flow(key: str) -> SensorEntityDescription:
    return SensorEntityDescription(
        key=key,
        device_class=SensorDeviceClass.VOLUME_FLOW_RATE,
        native_unit_of_measurement=UnitOfVolumeFlowRate.CUBIC_METERS_PER_HOUR,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
    )


DESCRIPTIONS: tuple[SensorEntityDescription, ...] = (
    _temperature("outdoor_air_temperature"),
    _temperature("extract_air_temperature"),
    SensorEntityDescription(
        key="extract_air_humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
    ),
    _fan_speed("supply_fan_speed"),
    _fan_speed("exhaust_fan_speed"),
    _air_flow("supply_air_flow"),
    _air_flow("extract_air_flow"),
    SensorEntityDescription(
        key="bypass_state", device_class=SensorDeviceClass.ENUM, options=list(BYPASS_STATES)
    ),
    SensorEntityDescription(
        key="fan_stage", device_class=SensorDeviceClass.ENUM, options=list(FAN_STAGES)
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WolfCwlConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    known = known_keys(entry)
    async_add_entities(
        WolfCwlSensor(entry, description)
        for description in DESCRIPTIONS
        if description.key in known
    )


class WolfCwlSensor(WolfCwlEntity, SensorEntity):
    def __init__(self, entry: WolfCwlConfigEntry, description: SensorEntityDescription) -> None:
        super().__init__(entry, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float | str | None:
        reading = self.reading
        if reading is None or isinstance(reading.value, bool):
            return None
        return reading.value
