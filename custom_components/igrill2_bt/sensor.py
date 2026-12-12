"""Probe temperature and battery sensors."""

from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import IGrillConfigEntry
from .coordinator import IGrillCoordinator
from .entity import IGrillEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: IGrillConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    entities: list[SensorEntity] = [
        IGrillProbeSensor(coordinator, probe)
        for probe in range(1, len(coordinator.data.probes) + 1)
    ]
    entities.append(IGrillBatterySensor(coordinator))
    async_add_entities(entities)


class IGrillProbeSensor(IGrillEntity, SensorEntity):
    """Temperature of one probe. Unavailable while the probe is unplugged."""

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_translation_key = "probe"

    def __init__(self, coordinator: IGrillCoordinator, probe: int) -> None:
        super().__init__(coordinator, f"probe_{probe}")
        self._index = probe - 1
        self._attr_translation_placeholders = {"probe": str(probe)}

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data.probes[self._index] is not None

    @property
    def native_value(self) -> int | None:
        return self.coordinator.data.probes[self._index]

    @property
    def native_unit_of_measurement(self) -> str:
        celsius = self.coordinator.data.celsius
        return UnitOfTemperature.CELSIUS if celsius else UnitOfTemperature.FAHRENHEIT


class IGrillBatterySensor(IGrillEntity, SensorEntity):
    """Battery level of the iGrill."""

    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: IGrillCoordinator) -> None:
        super().__init__(coordinator, "battery")

    @property
    def native_value(self) -> int | None:
        return self.coordinator.data.battery
