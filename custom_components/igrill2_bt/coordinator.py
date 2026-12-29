"""Keeps one connection to the iGrill open and polls it."""

from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from datetime import timedelta

from bleak_retry_connector import close_stale_connections_by_address
from bluetooth_data_tools import monotonic_time_coarse
from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import (
    BluetoothCallbackMatcher,
    BluetoothChange,
    BluetoothScanningMode,
    BluetoothServiceInfoBleak,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .alarm import ProbeAlarm
from .const import CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL, DOMAIN
from .igrill_device import IGrillData, IGrillDevice, IGrillError, ProbeUnitConflict

_LOGGER = logging.getLogger(__name__)


def entry_store(hass: HomeAssistant, entry_id: str) -> Store[dict]:
    """Where the switch and model of one iGrill are remembered."""
    return Store(hass, 1, f"{DOMAIN}.{entry_id}")


class IGrillCoordinator(DataUpdateCoordinator[IGrillData]):
    """Connects to the iGrill, logs in, and reads it every few seconds."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.entry = entry
        self.address: str = entry.data[CONF_ADDRESS]
        self.device: IGrillDevice | None = None
        # When the link last dropped. The iGrill doesn't advertise while it is
        # connected, so an advert newer than this means it is back and worth a try.
        self._disconnected_at: float | None = None
        # The connection switch. Off leaves the iGrill free for the Weber app.
        self.enabled = True
        self._io_lock = asyncio.Lock()
        # Remembers the switch and the model, so the entities (and the switch)
        # exist after a restart without talking to the iGrill.
        self._store = entry_store(hass, entry.entry_id)
        self._cache: dict = {}
        # Alarm state by probe index. Kept here so every dashboard sees the same.
        self.alarms: defaultdict[int, ProbeAlarm] = defaultdict(ProbeAlarm)
        interval = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {self.address}",
            update_interval=timedelta(seconds=interval),
        )

    async def async_load(self) -> None:
        self._cache = await self._store.async_load() or {}
        self.enabled = self._cache.get("enabled", True)

    @property
    def cached(self) -> bool:
        return "probes" in self._cache

    def empty_data(self) -> IGrillData:
        """A reading with no values, shaped like the iGrill we know."""
        probes = self._cache.get("probes", 0)
        return IGrillData(
            model=self._cache.get("model"),
            firmware=self._cache.get("firmware"),
            celsius=self._cache.get("celsius", True),
            battery=None,
            probes=[None] * probes,
            targets=[None] * probes,
            lows=[None] * probes,
        )

    async def async_remember(self, data: IGrillData) -> None:
        cache = {
            "enabled": self.enabled,
            "model": data.model,
            "firmware": data.firmware,
            "celsius": data.celsius,
            "probes": len(data.probes),
        }
        if cache != self._cache:
            self._cache = cache
            await self._store.async_save(cache)

    async def async_set_enabled(self, enabled: bool) -> None:
        """Release or take back the Bluetooth connection."""
        self.enabled = enabled
        self._cache["enabled"] = enabled
        await self._store.async_save(self._cache)
        if enabled:
            self._disconnected_at = None
            await self.async_refresh()
            return
        # Waits for a running connect or read to finish before letting go.
        async with self._io_lock:
            if self.device is not None:
                await self.device.disconnect()
        self.async_set_updated_data(self.empty_data())

    @callback
    def async_start(self) -> CALLBACK_TYPE:
        """Reconnect as soon as the iGrill advertises again. Returns the unsubscribe."""
        return bluetooth.async_register_callback(
            self.hass,
            self._on_advertisement,
            BluetoothCallbackMatcher(address=self.address, connectable=True),
            BluetoothScanningMode.ACTIVE,
        )

    @callback
    def _on_advertisement(self, _info: BluetoothServiceInfoBleak, _change: BluetoothChange) -> None:
        if (
            self.enabled
            and self._disconnected_at is not None
            and (self.device is None or not self.device.is_connected)
        ):
            self.async_request_refresh_soon()

    @callback
    def _on_disconnect(self) -> None:
        self._disconnected_at = monotonic_time_coarse()
        # Show the entities as unavailable straight away rather than at the next poll.
        self.hass.loop.call_soon_threadsafe(self.async_request_refresh_soon)

    @callback
    def async_request_refresh_soon(self) -> None:
        self.hass.async_create_task(self.async_request_refresh())

    async def _async_update_data(self) -> IGrillData:
        async with self._io_lock:
            if not self.enabled:
                return self.empty_data()
            data = await self._poll()
        for index, (temp, low, target) in enumerate(
            zip(data.probes, data.lows, data.targets, strict=True)
        ):
            self.alarms[index].update(temp, low, target)
        await self.async_remember(data)
        return data

    async def _poll(self) -> IGrillData:
        if self.device is None or not self.device.is_connected:
            await self._connect()
        assert self.device is not None
        try:
            return await self.device.read()
        except ProbeUnitConflict as err:
            # A unit change can span sequential reads on a healthy connection.
            raise UpdateFailed(str(err)) from err
        except IGrillError as err:
            await self.device.disconnect()
            raise UpdateFailed(str(err)) from err

    async def _connect(self) -> None:
        info = bluetooth.async_last_service_info(self.hass, self.address, connectable=True)
        if info is None or (
            self._disconnected_at is not None and info.time <= self._disconnected_at
        ):
            # Not seen since it dropped: it is off (e.g. all probes unplugged),
            # out of range, or connected to the Weber app. Don't burn a minute of
            # connect attempts; the advertisement callback retries once it's back.
            raise UpdateFailed(
                f"iGrill {self.address} is switched off, out of range, or connected to "
                "the Weber app. Waiting for it to show up again."
            )
        ble_device = info.device
        if self.device is None:
            self.device = IGrillDevice(ble_device, self._on_disconnect)
        else:
            self.device.ble_device = ble_device
        try:
            await self.device.connect()
        except IGrillError as err:
            raise UpdateFailed(str(err)) from err
        self._disconnected_at = None
        _LOGGER.info("Connected to %s %s", self.device.model, self.address)

    async def async_set_target(self, probe: int, value: int | None) -> None:
        if self.device is None or not self.device.is_connected:
            raise IGrillError("write", "iGrill is not connected")
        await self.device.set_target(probe, value)
        await self.async_request_refresh()

    async def async_set_low(self, probe: int, value: int | None) -> None:
        if self.device is None or not self.device.is_connected:
            raise IGrillError("write", "iGrill is not connected")
        await self.device.set_low(probe, value)
        await self.async_request_refresh()

    async def async_set_limits(self, probe: int, low: int | None, target: int) -> None:
        if self.device is None or not self.device.is_connected:
            raise IGrillError("write", "iGrill is not connected")
        await self.device.set_limits(probe, low, target)
        await self.async_request_refresh()

    async def async_acknowledge(self) -> None:
        if self.device is None or not self.device.is_connected:
            raise IGrillError("write", "iGrill is not connected")
        await self.device.acknowledge()
        for alarm in self.alarms.values():
            alarm.acknowledged = alarm.reason is not None
        self.async_update_listeners()

    async def async_shutdown(self) -> None:
        await super().async_shutdown()
        if self.device is not None:
            await self.device.disconnect()
            self.device = None
        try:
            await close_stale_connections_by_address(self.address)
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Could not close stale connection: %s", err)
