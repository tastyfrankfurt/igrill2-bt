"""Target temperature for each probe. The iGrill beeps when a probe reaches it."""

from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import IGrillConfigEntry
from .const import TARGET_MAX_C, TARGET_MAX_F, TARGET_MIN
from .coordinator import IGrillCoordinator
from .entity import IGrillEntity
from .igrill_device import IGrillError


async def async_setup_entry(
    hass: HomeAssistant,
    entry: IGrillConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        cls(coordinator, probe)
        for probe in range(1, len(coordinator.data.targets) + 1)
        for cls in (IGrillTargetNumber, IGrillLowNumber)
    )


class IGrillTargetNumber(IGrillEntity, NumberEntity):
    """Probe target temperature, in the unit the iGrill is set to."""

    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_mode = NumberMode.BOX
    _attr_native_step = 1
    _attr_native_min_value = TARGET_MIN
    _attr_translation_key = "target"

    def __init__(self, coordinator: IGrillCoordinator, probe: int) -> None:
        super().__init__(coordinator, f"probe_{probe}_target")
        self._probe = probe
        self._attr_translation_placeholders = {"probe": str(probe)}

    @property
    def native_unit_of_measurement(self) -> str:
        celsius = self.coordinator.data.celsius
        return UnitOfTemperature.CELSIUS if celsius else UnitOfTemperature.FAHRENHEIT

    @property
    def native_max_value(self) -> float:
        return TARGET_MAX_C if self.coordinator.data.celsius else TARGET_MAX_F

    @property
    def native_value(self) -> int | None:
        return self.coordinator.data.targets[self._probe - 1]

    async def async_set_native_value(self, value: float) -> None:
        try:
            await self.coordinator.async_set_target(self._probe, round(value))
        except (IGrillError, ValueError) as err:
            raise HomeAssistantError(str(err)) from err


class IGrillLowNumber(IGrillTargetNumber):
    """Lower limit of a temperature range. Empty when off; entering 0 turns it off."""

    _attr_translation_key = "low"

    def __init__(self, coordinator: IGrillCoordinator, probe: int) -> None:
        super().__init__(coordinator, probe)
        self._attr_unique_id = f"{self._attr_unique_id.removesuffix('_target')}_low"

    @property
    def native_value(self) -> int | None:
        return self.coordinator.data.lows[self._probe - 1]

    async def async_set_native_value(self, value: float) -> None:
        try:
            await self.coordinator.async_set_low(self._probe, round(value) or None)
        except (IGrillError, ValueError) as err:
            raise HomeAssistantError(str(err)) from err
