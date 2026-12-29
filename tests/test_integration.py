"""Set up the integration with a fake iGrill and check the entities."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.igrill2_bt.const import DOMAIN
from custom_components.igrill2_bt.igrill_device import IGrillData

ADDRESS = "70:91:8F:11:22:33"
COORD = "custom_components.igrill2_bt.coordinator"


@pytest.mark.parametrize(
    ("celsius", "reading", "target", "written"),
    [(True, 23, 74, 63), (False, 77, 158, 145)],
)
async def test_setup_creates_entities(
    hass: HomeAssistant, celsius: bool, reading: int, target: int, written: int
) -> None:
    hass.config.components.add("bluetooth")
    entry = MockConfigEntry(domain=DOMAIN, data={"address": ADDRESS, "name": "Smoker"})
    entry.add_to_hass(hass)

    data = IGrillData(
        model="iGrill 2",
        firmware="1.6.2",
        celsius=celsius,
        battery=87,
        probes=[reading, None, 90, None],
        targets=[target, None, None, None],
    )
    device = MagicMock(
        is_connected=False,
        connect=AsyncMock(),
        read=AsyncMock(return_value=data),
        set_target=AsyncMock(),
        disconnect=AsyncMock(),
        model="iGrill 2",
    )
    with (
        patch(
            f"{COORD}.bluetooth.async_last_service_info",
            return_value=MagicMock(time=1.0, device=MagicMock()),
        ),
        patch(f"{COORD}.bluetooth.async_register_callback", return_value=lambda: None),
        patch(f"{COORD}.IGrillDevice", return_value=device),
        patch(f"{COORD}.close_stale_connections_by_address", AsyncMock()),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        probe1 = hass.states.get("sensor.smoker_probe_1")
        assert float(probe1.state) == (23 if celsius else 25)
        assert probe1.attributes["unit_of_measurement"] == "°C"
        assert hass.states.get("sensor.smoker_probe_2").state == "unavailable"
        assert hass.states.get("sensor.smoker_battery").state == "87"
        target1 = hass.states.get("number.smoker_probe_1_target")
        assert target1.attributes["unit_of_measurement"] == "°C"
        assert float(target1.state) == (74 if celsius else 70)

        device.is_connected = True
        await hass.services.async_call(
            "number",
            "set_value",
            {"entity_id": "number.smoker_probe_3_target", "value": 63},
            blocking=True,
        )
        device.set_target.assert_awaited_once_with(3, written)

        assert await hass.config_entries.async_unload(entry.entry_id)
        device.disconnect.assert_awaited()
