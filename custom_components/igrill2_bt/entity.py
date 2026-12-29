"""Base entity for the iGrill."""

from __future__ import annotations

from homeassistant.const import CONF_ADDRESS, CONF_NAME
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DEFAULT_NAME, DOMAIN
from .coordinator import IGrillCoordinator


class IGrillEntity(CoordinatorEntity[IGrillCoordinator]):
    """An entity that belongs to one iGrill."""

    _attr_has_entity_name = True

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.enabled

    def __init__(self, coordinator: IGrillCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.entry
        address = entry.data[CONF_ADDRESS]
        self._attr_unique_id = f"{address}_{key}"
        data = coordinator.data
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, address)},
            connections={(CONNECTION_BLUETOOTH, address)},
            name=entry.data.get(CONF_NAME, DEFAULT_NAME),
            manufacturer="Weber",
            model=data.model if data else None,
            sw_version=data.firmware if data else None,
        )
