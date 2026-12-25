"""Clowder: one device per cat, fed by litter robot visit events."""

from __future__ import annotations

import json
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url, remove_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from . import hot_reload
from .const import DOMAIN
from .hub import ClowderHub

PLATFORMS: list[Platform] = [Platform.BUTTON, Platform.EVENT, Platform.NUMBER, Platform.SENSOR]

CARD_URL = "/clowder/clowder-card.js"

type ClowderConfigEntry = ConfigEntry[ClowderHub]


async def _async_register_cards(hass: HomeAssistant) -> None:
    """Serve the dashboard cards and have every dashboard load them. Once per run."""
    if hass.data.setdefault(DOMAIN, {}).get("cards"):
        return
    hass.data[DOMAIN]["cards"] = True
    path = Path(__file__).parent / "clowder-card.js"
    await hass.http.async_register_static_paths([StaticPathConfig(CARD_URL, str(path), False)])
    # The version in the address makes browsers fetch the new file after an update.
    version = (await async_get_integration(hass, DOMAIN)).version
    hass.data[DOMAIN]["card_url"] = f"{CARD_URL}?v={version}"
    add_extra_js_url(hass, hass.data[DOMAIN]["card_url"])


def _manifest_version() -> str:
    return json.loads((Path(__file__).parent / "manifest.json").read_text())["version"]


async def _async_refresh_card_url(hass: HomeAssistant) -> None:
    """Point dashboards at the card on disk: its ?v= was built when the card was first loaded."""
    data = hass.data.get(DOMAIN, {})
    new = f"{CARD_URL}?v={await hass.async_add_executor_job(_manifest_version)}"
    if (old := data.get("card_url")) and old != new:
        remove_extra_js_url(hass, old)
        add_extra_js_url(hass, new)
        data["card_url"] = new


async def async_setup_entry(hass: HomeAssistant, entry: ClowderConfigEntry) -> bool:
    hot_reload.async_register(hass)
    await _async_register_cards(hass)
    hub = ClowderHub(hass, entry)
    await hub.async_start()
    try:
        entry.runtime_data = hub
        entry.async_on_unload(entry.add_update_listener(_async_reload))
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        await hot_reload.async_setup_entry_done(hass, on_same_code=_async_refresh_card_url)
    except BaseException:
        await hub.async_stop()  # HA does not call the unload hook for a failed setup
        raise
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ClowderConfigEntry) -> bool:
    if unloaded := await hass.config_entries.async_unload_platforms(  # pragma: no branch
        entry, PLATFORMS
    ):
        await entry.runtime_data.async_stop()
        hot_reload.unload_entry_done(hass, entry)
    return unloaded


async def _async_reload(hass: HomeAssistant, entry: ClowderConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
