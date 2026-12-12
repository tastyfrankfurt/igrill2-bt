"""Config flow tests."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.igrill2_bt.const import DOMAIN
from custom_components.igrill2_bt.igrill_device import IGrillError

ADDRESS = "70:91:8F:11:22:33"
FLOW = "custom_components.igrill2_bt.config_flow"


def _info(address: str, name: str) -> MagicMock:
    info = MagicMock(address=address)
    info.name = name  # MagicMock(name=...) names the mock instead
    return info


async def test_user_picks_discovered_igrill(hass: HomeAssistant) -> None:
    hass.config.components.add("bluetooth")
    found = [_info(ADDRESS, "iGrill_V2"), _info("11:22:33:44:55:66", "Some speaker")]
    device = MagicMock(connect=AsyncMock(), disconnect=AsyncMock())
    with (
        patch(f"{FLOW}.bluetooth.async_discovered_service_info", return_value=found),
        patch(f"{FLOW}.bluetooth.async_ble_device_from_address", return_value=MagicMock()),
        patch(f"{FLOW}.IGrillDevice", return_value=device),
        patch("custom_components.igrill2_bt.async_setup_entry", return_value=True),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        assert result["step_id"] == "user"
        choices = result["data_schema"].schema["address"].container
        assert list(choices) == [ADDRESS]
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"address": ADDRESS}
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "iGrill_V2"
    assert result["data"] == {"address": ADDRESS, "name": "iGrill_V2"}
    device.connect.assert_awaited_once()
    device.disconnect.assert_awaited_once()


async def test_user_cannot_connect(hass: HomeAssistant) -> None:
    hass.config.components.add("bluetooth")
    device = MagicMock(
        connect=AsyncMock(side_effect=IGrillError("connect", "nope")), disconnect=AsyncMock()
    )
    with (
        patch(f"{FLOW}.bluetooth.async_discovered_service_info", return_value=[]),
        patch(f"{FLOW}.bluetooth.async_ble_device_from_address", return_value=MagicMock()),
        patch(f"{FLOW}.IGrillDevice", return_value=device),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"address": ADDRESS.lower(), "name": "Smoker"}
        )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}
    assert result["description_placeholders"]["error"] == "nope"


async def test_user_not_in_range(hass: HomeAssistant) -> None:
    hass.config.components.add("bluetooth")
    with (
        patch(f"{FLOW}.bluetooth.async_discovered_service_info", return_value=[]),
        patch(f"{FLOW}.bluetooth.async_ble_device_from_address", return_value=None),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"address": ADDRESS}
        )
    assert result["errors"] == {"base": "not_found"}
