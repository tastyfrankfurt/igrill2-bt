"""Weber iGrill Bluetooth integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.core import Event, HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN
from .coordinator import IGrillCoordinator, entry_store
from .frontend import async_register_card

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]

type IGrillConfigEntry = ConfigEntry[IGrillCoordinator]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the iGrill dashboard card and load it on every dashboard."""
    await async_register_card(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: IGrillConfigEntry) -> bool:
    """Set up an iGrill from a config entry."""
    coordinator = IGrillCoordinator(hass, entry)
    # Raises ConfigEntryNotReady (and HA retries) if the iGrill is off or out of range.
    await coordinator.async_load()
    if coordinator.cached:
        # Known iGrill: set up even if it is off or released to the app.
        coordinator.data = coordinator.empty_data()
        await coordinator.async_refresh()
    else:
        await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    entry.async_on_unload(coordinator.async_start())

    # The iGrill accepts one connection and stops advertising while connected,
    # so let it go cleanly when Home Assistant stops.
    async def _on_stop(_event: Event) -> None:
        await coordinator.async_shutdown()

    entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, _on_stop))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: IGrillConfigEntry) -> bool:
    """Unload a config entry."""
    if unload_ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        await entry.runtime_data.async_shutdown()
    return unload_ok


async def async_remove_entry(hass: HomeAssistant, entry: IGrillConfigEntry) -> None:
    """Delete what was remembered about a removed iGrill."""
    await entry_store(hass, entry.entry_id).async_remove()


async def _async_reload(hass: HomeAssistant, entry: IGrillConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
