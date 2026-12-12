"""Config flow for the iGrill: pick a discovered iGrill, check it answers, done."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_ADDRESS, CONF_NAME
from homeassistant.core import callback

from .const import (
    CONF_SCAN_INTERVAL,
    DEFAULT_NAME,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    LOCAL_NAME_PREFIXES,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
)
from .igrill_device import IGrillDevice, IGrillError

_LOGGER = logging.getLogger(__name__)


def is_igrill(info: BluetoothServiceInfoBleak) -> bool:
    return (info.name or "").lower().startswith(LOCAL_NAME_PREFIXES)


class IGrillConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add an iGrill."""

    VERSION = 1

    def __init__(self) -> None:
        self._discovered: dict[str, str] = {}
        self._address: str | None = None
        self._name = DEFAULT_NAME
        self._error_detail = ""

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return IGrillOptionsFlow()

    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        """Home Assistant saw an iGrill advertising."""
        await self.async_set_unique_id(discovery_info.address)
        self._abort_if_unique_id_configured()
        self._address = discovery_info.address
        self._name = discovery_info.name or DEFAULT_NAME
        self.context["title_placeholders"] = {"name": self._name}
        return await self.async_step_confirm()

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            self._name = user_input.get(CONF_NAME) or self._name
            if (error := await self._async_validate()) is None:
                return self._create_entry()
            errors["base"] = error
        return self.async_show_form(
            step_id="confirm",
            data_schema=vol.Schema({vol.Optional(CONF_NAME, default=self._name): str}),
            description_placeholders={"name": self._name, "error": self._error_detail},
            errors=errors,
        )

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The user added the integration by hand."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._address = user_input[CONF_ADDRESS].upper()
            await self.async_set_unique_id(self._address, raise_on_progress=False)
            self._abort_if_unique_id_configured()
            self._name = user_input.get(CONF_NAME) or self._discovered.get(
                self._address, DEFAULT_NAME
            )
            if (error := await self._async_validate()) is None:
                return self._create_entry()
            errors["base"] = error

        current = self._async_current_ids(include_ignore=False)
        self._discovered = {
            info.address: info.name or info.address
            for info in bluetooth.async_discovered_service_info(self.hass, connectable=True)
            if is_igrill(info) and info.address not in current
        }
        if self._discovered:
            address_field: Any = vol.In(
                {addr: f"{name} ({addr})" for addr, name in self._discovered.items()}
            )
        else:
            address_field = str
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_ADDRESS): address_field,
                    vol.Optional(CONF_NAME): str,
                }
            ),
            description_placeholders={"error": self._error_detail},
            errors=errors,
        )

    async def _async_validate(self) -> str | None:
        """Connect and log in once, so a wrong device or a busy iGrill shows up now."""
        assert self._address is not None
        ble_device = bluetooth.async_ble_device_from_address(
            self.hass, self._address, connectable=True
        )
        if ble_device is None:
            return "not_found"
        device = IGrillDevice(ble_device)
        try:
            await device.connect()
        except IGrillError as err:
            _LOGGER.warning(
                "Could not set up iGrill %s at step %s: %s", self._address, err.step, err
            )
            self._error_detail = str(err)
            return "not_igrill" if err.step == "model" else "cannot_connect"
        except Exception as err:  # noqa: BLE001
            _LOGGER.exception("Unexpected error setting up iGrill %s", self._address)
            self._error_detail = f"{type(err).__name__}: {err}"
            return "cannot_connect"
        finally:
            await device.disconnect()
        return None

    def _create_entry(self) -> ConfigFlowResult:
        assert self._address is not None
        return self.async_create_entry(
            title=self._name,
            data={CONF_ADDRESS: self._address, CONF_NAME: self._name},
        )


class IGrillOptionsFlow(OptionsFlow):
    """Change how often the iGrill is read."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        current = self.config_entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Optional(CONF_SCAN_INTERVAL, default=current): vol.All(
                        vol.Coerce(int), vol.Range(min=MIN_SCAN_INTERVAL, max=MAX_SCAN_INTERVAL)
                    )
                }
            ),
        )
