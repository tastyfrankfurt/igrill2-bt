"""The dashboard card is served and loaded when the frontend is running."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant.core import HomeAssistant

from custom_components.igrill2_bt.frontend import CARD_URL, async_register_card


async def test_card_registered_with_frontend(hass: HomeAssistant) -> None:
    hass.config.components.add("frontend")
    hass.http = MagicMock(async_register_static_paths=AsyncMock())
    with patch("homeassistant.components.frontend.add_extra_js_url") as add_js:
        await async_register_card(hass)

    (configs,) = hass.http.async_register_static_paths.await_args.args
    assert configs[0].url_path == CARD_URL
    assert Path(configs[0].path).is_file()
    url = add_js.call_args.args[1]
    assert url.startswith(f"{CARD_URL}?v=")


async def test_card_skipped_without_frontend(hass: HomeAssistant) -> None:
    hass.http = None
    with patch("homeassistant.components.frontend.add_extra_js_url") as add_js:
        await async_register_card(hass)
    add_js.assert_not_called()
