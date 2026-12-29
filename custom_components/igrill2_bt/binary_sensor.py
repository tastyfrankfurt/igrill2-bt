"""Temperature alarm per probe, worked out from the reading and the limits."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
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
    async_add_entities(
        IGrillAlarmSensor(coordinator, probe)
        for probe in range(1, len(coordinator.data.probes) + 1)
    )


class IGrillAlarmSensor(IGrillEntity, BinarySensorEntity):
    """On when the target is reached, or the temperature leaves the range."""

    _attr_translation_key = "alarm"
    _attr_icon = "mdi:thermometer-alert"

    def __init__(self, coordinator: IGrillCoordinator, probe: int) -> None:
        super().__init__(coordinator, f"probe_{probe}_alarm")
        self._index = probe - 1
        self._attr_translation_placeholders = {"probe": str(probe)}

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data.probes[self._index] is not None

    @property
    def is_on(self) -> bool:
        return self.coordinator.alarms[self._index].reason is not None

    @property
    def extra_state_attributes(self) -> dict[str, str | bool | None]:
        alarm = self.coordinator.alarms[self._index]
        return {"reason": alarm.reason, "acknowledged": alarm.acknowledged}
