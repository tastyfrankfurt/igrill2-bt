"""Temperature alarm per probe, worked out from the reading and the limits."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant, callback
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
    """On when the target is reached, or the temperature is outside the range."""

    _attr_translation_key = "alarm"
    _attr_icon = "mdi:thermometer-alert"

    def __init__(self, coordinator: IGrillCoordinator, probe: int) -> None:
        super().__init__(coordinator, f"probe_{probe}_alarm")
        self._index = probe - 1
        self._attr_translation_placeholders = {"probe": str(probe)}
        self._reason: str | None = None
        self._evaluate()

    def _evaluate(self) -> None:
        data = self.coordinator.data
        temp = data.probes[self._index]
        low, target = data.lows[self._index], data.targets[self._index]
        self._reason = None
        if temp is None or target is None:
            return
        if low is None:
            if temp >= target:
                self._reason = "reached"
        elif temp > target:
            self._reason = "above"
        elif temp < low:
            self._reason = "below"

    @callback
    def _handle_coordinator_update(self) -> None:
        self._evaluate()
        super()._handle_coordinator_update()

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data.probes[self._index] is not None

    @property
    def is_on(self) -> bool:
        return self._reason is not None

    @property
    def extra_state_attributes(self) -> dict[str, str | None]:
        return {"reason": self._reason}
