"""Serve the iGrill Lovelace card that ships with the integration.

The card is a single JavaScript file. Registering it with add_extra_js_url
loads it on every dashboard, so users don't have to add a dashboard resource
by hand and it works in both storage and YAML dashboard modes.
"""

from __future__ import annotations

import logging
from pathlib import Path

from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from ..const import DOMAIN

_LOGGER = logging.getLogger(__name__)

CARD_FILE = "igrill-card.js"
CARD_URL = f"/{DOMAIN}/{CARD_FILE}"


async def async_register_card(hass: HomeAssistant) -> None:
    """Serve the card and ask the frontend to load it."""
    # Neither is loaded in a minimal install or in tests; the sensors still work.
    if hass.http is None or "frontend" not in hass.config.components:
        _LOGGER.debug("Frontend not loaded, not registering the iGrill card")
        return

    from homeassistant.components.frontend import add_extra_js_url  # noqa: PLC0415
    from homeassistant.components.http import StaticPathConfig  # noqa: PLC0415

    path = Path(__file__).parent / CARD_FILE
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD_URL, str(path), cache_headers=False)]
    )
    # The version in the URL makes browsers fetch the new card after an update.
    integration = await async_get_integration(hass, DOMAIN)
    add_extra_js_url(hass, f"{CARD_URL}?v={integration.version}")
