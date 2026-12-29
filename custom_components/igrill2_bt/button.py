"""Buttons to clear a probe's target and to silence the alarm."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import IGrillConfigEntry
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
        [
            IGrillAcknowledgeButton(coordinator),
            *(
                IGrillClearTargetButton(coordinator, probe)
                for probe in range(1, len(coordinator.data.targets) + 1)
            ),
        ]
    )


class IGrillClearTargetButton(IGrillEntity, ButtonEntity):
    """Remove the target temperature stored on the iGrill for one probe."""

    _attr_translation_key = "clear_target"

    def __init__(self, coordinator: IGrillCoordinator, probe: int) -> None:
        super().__init__(coordinator, f"probe_{probe}_clear_target")
        self._probe = probe
        self._attr_translation_placeholders = {"probe": str(probe)}

    async def async_press(self) -> None:
        try:
            await self.coordinator.async_set_target(self._probe, None)
        except IGrillError as err:
            raise HomeAssistantError(str(err)) from err


class IGrillAcknowledgeButton(IGrillEntity, ButtonEntity):
    """Stop the iGrill beeping."""

    _attr_translation_key = "acknowledge"
    _attr_icon = "mdi:bell-off"

    def __init__(self, coordinator: IGrillCoordinator) -> None:
        super().__init__(coordinator, "acknowledge")

    async def async_press(self) -> None:
        try:
            await self.coordinator.async_acknowledge()
        except IGrillError as err:
            raise HomeAssistantError(str(err)) from err
