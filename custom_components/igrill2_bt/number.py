"""Target temperature for each probe. The iGrill beeps when a probe reaches it."""

from __future__ import annotations

import voluptuous as vol
from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_platform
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
    entity_platform.async_get_current_platform().async_register_entity_service(
        "set_limits",
        {
            vol.Required("upper"): vol.Coerce(float),
            vol.Optional("lower"): vol.Coerce(float),
        },
        "async_set_limits",
    )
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

    async def async_set_limits(self, upper: float, lower: float | None = None) -> None:
        """Set the target, or a range if lower is given, in one write to the iGrill."""
        target = self.convert_to_native_value(upper)
        if not self.native_min_value <= target <= self.native_max_value:
            raise ServiceValidationError(f"Upper limit {upper} is out of range")
        low = None if lower is None else self._native_low(self.convert_to_native_value(lower))
        try:
            await self.coordinator.async_set_limits(self._probe, low, round(target))
        except (IGrillError, ValueError) as err:
            raise HomeAssistantError(str(err)) from err

    def _native_low(self, value: float) -> int | None:
        """Lower limit for the iGrill; None (off) for 0 in the unit shown to the user.

        With Home Assistant in Celsius and the iGrill in Fahrenheit, a 0 arrives as 32.
        """
        off = max(0, round(self.convert_to_native_value(0)))
        return None if round(value) <= off else round(value)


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
            await self.coordinator.async_set_low(self._probe, self._native_low(value))
        except (IGrillError, ValueError) as err:
            raise HomeAssistantError(str(err)) from err
