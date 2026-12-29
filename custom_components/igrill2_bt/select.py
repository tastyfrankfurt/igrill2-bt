"""Colour of each probe, matching the silicone sleeve on it. Stored in Home Assistant only."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import IGrillConfigEntry
from .coordinator import IGrillCoordinator
from .entity import IGrillEntity

COLORS = ["red", "blue", "green", "yellow"]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: IGrillConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        IGrillProbeColor(coordinator, probe)
        for probe in range(1, len(coordinator.data.targets) + 1)
    )


class IGrillProbeColor(IGrillEntity, SelectEntity, RestoreEntity):
    """Which colour sleeve is on a probe."""

    _attr_translation_key = "color"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:palette"
    _attr_options = COLORS

    def __init__(self, coordinator: IGrillCoordinator, probe: int) -> None:
        super().__init__(coordinator, f"probe_{probe}_color")
        self._attr_translation_placeholders = {"probe": str(probe)}
        self._attr_current_option = COLORS[(probe - 1) % len(COLORS)]

    @property
    def available(self) -> bool:
        # Needs no connection to the iGrill.
        return True

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last and last.state in COLORS:
            self._attr_current_option = last.state

    async def async_select_option(self, option: str) -> None:
        self._attr_current_option = option
        self.async_write_ha_state()
