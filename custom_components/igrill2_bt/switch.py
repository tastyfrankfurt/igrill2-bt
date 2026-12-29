"""Switch that holds or releases the Bluetooth connection."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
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
    async_add_entities([IGrillConnectionSwitch(entry.runtime_data)])


class IGrillConnectionSwitch(IGrillEntity, SwitchEntity):
    """On: Home Assistant connects. Off: the iGrill is free for the Weber app."""

    _attr_translation_key = "connection"

    def __init__(self, coordinator: IGrillCoordinator) -> None:
        super().__init__(coordinator, "connection")

    @property
    def available(self) -> bool:
        return True

    @property
    def is_on(self) -> bool:
        return self.coordinator.enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_enabled(True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_enabled(False)
        self.async_write_ha_state()
