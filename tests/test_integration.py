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
        assert hass.states.get("number.smoker_probe_1_lower_limit").state == "unknown"

        device.is_connected = True
        await hass.services.async_call(
            "number",
            "set_value",
            {"entity_id": "number.smoker_probe_3_target", "value": 63},
            blocking=True,
        )
        device.set_target.assert_awaited_once_with(3, written)

        device.set_target.reset_mock()
        await hass.services.async_call(
            "button",
            "press",
            {"entity_id": "button.smoker_probe_1_clear_target"},
            blocking=True,
        )
        device.set_target.assert_awaited_once_with(1, None)

        color = "select.smoker_probe_1_color"
        assert hass.states.get(color).state == "red"
        await hass.services.async_call(
            "select", "select_option", {"entity_id": color, "option": "yellow"}, blocking=True
        )

        switch = "switch.smoker_bluetooth_connection"
        device.disconnect.reset_mock()
        await hass.services.async_call("switch", "turn_off", {"entity_id": switch}, blocking=True)
        device.disconnect.assert_awaited()
        assert hass.states.get(switch).state == "off"
        assert hass.states.get("sensor.smoker_probe_1").state == "unavailable"

        # Still released after a reload, and nothing connects.
        device.connect.reset_mock()
        device.read.reset_mock()
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        assert hass.states.get(switch).state == "off"
        device.connect.assert_not_awaited()
        device.read.assert_not_awaited()
        # The colour survives the reload and needs no connection.
        assert hass.states.get(color).state == "yellow"

        await hass.services.async_call("switch", "turn_on", {"entity_id": switch}, blocking=True)
        await hass.async_block_till_done()
        assert float(hass.states.get("sensor.smoker_probe_1").state) == (23 if celsius else 25)

        assert await hass.config_entries.async_unload(entry.entry_id)
        device.disconnect.assert_awaited()
