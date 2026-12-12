"""Keeps one connection to the iGrill open and polls it."""

from __future__ import annotations

import logging
from datetime import timedelta

from bleak_retry_connector import close_stale_connections_by_address
from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL, DOMAIN
from .igrill_device import IGrillData, IGrillDevice, IGrillError

_LOGGER = logging.getLogger(__name__)


class IGrillCoordinator(DataUpdateCoordinator[IGrillData]):
    """Connects to the iGrill, logs in, and reads it every few seconds."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.entry = entry
        self.address: str = entry.data[CONF_ADDRESS]
        self.device: IGrillDevice | None = None
        interval = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {self.address}",
            update_interval=timedelta(seconds=interval),
        )

    @callback
    def _on_disconnect(self) -> None:
        # Show the entities as unavailable straight away rather than at the next poll.
        self.hass.loop.call_soon_threadsafe(self.async_request_refresh_soon)

    @callback
    def async_request_refresh_soon(self) -> None:
        self.hass.async_create_task(self.async_request_refresh())

    async def _async_update_data(self) -> IGrillData:
        if self.device is None or not self.device.is_connected:
            await self._connect()
        assert self.device is not None
        try:
            return await self.device.read()
        except IGrillError as err:
            await self.device.disconnect()
            raise UpdateFailed(str(err)) from err

    async def _connect(self) -> None:
        ble_device = bluetooth.async_ble_device_from_address(
            self.hass, self.address, connectable=True
        )
        if ble_device is None:
            raise UpdateFailed(
                f"iGrill {self.address} is not in range or is switched off. It also stops "
                "advertising while the Weber app on your phone is connected to it."
            )
        if self.device is None:
            self.device = IGrillDevice(ble_device, self._on_disconnect)
        else:
            self.device.ble_device = ble_device
        try:
            await self.device.connect()
        except IGrillError as err:
            raise UpdateFailed(str(err)) from err
        _LOGGER.info("Connected to %s %s", self.device.model, self.address)

    async def async_set_target(self, probe: int, value: int | None) -> None:
        if self.device is None or not self.device.is_connected:
            raise IGrillError("write", "iGrill is not connected")
        await self.device.set_target(probe, value)
        await self.async_request_refresh()

    async def async_shutdown(self) -> None:
        await super().async_shutdown()
        if self.device is not None:
            await self.device.disconnect()
            self.device = None
        try:
            await close_stale_connections_by_address(self.address)
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Could not close stale connection: %s", err)
