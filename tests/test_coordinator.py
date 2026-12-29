"""Reconnect behaviour: only try again once the iGrill advertises after a drop."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import UpdateFailed
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.igrill2_bt.const import DOMAIN
from custom_components.igrill2_bt.coordinator import IGrillCoordinator
from custom_components.igrill2_bt.igrill_device import IGrillData, ProbeUnitConflict

ADDRESS = "70:91:8F:11:22:33"
COORD = "custom_components.igrill2_bt.coordinator"


def _coordinator(hass: HomeAssistant) -> IGrillCoordinator:
    entry = MockConfigEntry(domain=DOMAIN, data={"address": ADDRESS, "name": "Smoker"})
    entry.add_to_hass(hass)
    return IGrillCoordinator(hass, entry)


async def test_no_connect_until_advert_after_drop(hass: HomeAssistant) -> None:
    coordinator = _coordinator(hass)
    device = MagicMock(is_connected=False, connect=AsyncMock(), model="iGrill 2")
    coordinator.device = device
    coordinator._disconnected_at = 100.0

    with patch(
        f"{COORD}.bluetooth.async_last_service_info",
        return_value=MagicMock(time=99.0, device=MagicMock()),
    ):
        with pytest.raises(UpdateFailed, match="Waiting for it"):
            await coordinator._connect()
    device.connect.assert_not_awaited()

    with patch(
        f"{COORD}.bluetooth.async_last_service_info",
        return_value=MagicMock(time=101.0, device=MagicMock()),
    ):
        await coordinator._connect()
    device.connect.assert_awaited_once()
    assert coordinator._disconnected_at is None


async def test_advert_after_drop_triggers_refresh(hass: HomeAssistant) -> None:
    coordinator = _coordinator(hass)
    coordinator.device = MagicMock(is_connected=False)
    with patch.object(coordinator, "async_request_refresh_soon") as refresh:
        coordinator._on_advertisement(MagicMock(), MagicMock())
        refresh.assert_not_called()  # never dropped: normal polling handles it
        coordinator._disconnected_at = 5.0
        coordinator._on_advertisement(MagicMock(), MagicMock())
        refresh.assert_called_once()


async def test_conflicting_units_retry_without_disconnect(hass: HomeAssistant) -> None:
    coordinator = _coordinator(hass)
    data = IGrillData("iGrill 2 (v202)", None, True, 80, [21], [74])
    device = MagicMock(
        is_connected=True,
        read=AsyncMock(side_effect=[ProbeUnitConflict("read", "mixed units"), data]),
        disconnect=AsyncMock(),
    )
    coordinator.device = device

    with pytest.raises(UpdateFailed, match="mixed units"):
        await coordinator._async_update_data()
    device.disconnect.assert_not_awaited()
    assert await coordinator._async_update_data() is data
