"""reload_code comes from the shared hot_reload.py; check it is wired in."""

from __future__ import annotations

from unittest.mock import patch

from homeassistant.config_entries import ConfigEntries, ConfigEntryState

from custom_components import clowder
from custom_components.clowder.const import DOMAIN


async def test_reload_code_leaves_the_entry_loaded(hass, entry):
    assert hass.services.has_service(DOMAIN, "reload_code")
    await hass.services.async_call(DOMAIN, "reload_code", {}, blocking=True)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED


async def test_same_code_moves_the_card_url_to_the_new_version(hass, entry, monkeypatch):
    monkeypatch.setattr(clowder, "_manifest_version", lambda: "9.9.9")
    with (
        patch.object(clowder, "remove_extra_js_url") as remove,
        patch.object(clowder, "add_extra_js_url") as add,
    ):
        old = hass.data[DOMAIN]["card_url"]
        await clowder._async_refresh_card_url(hass)
        remove.assert_called_once_with(hass, old)
        add.assert_called_once_with(hass, f"{clowder.CARD_URL}?v=9.9.9")
        await clowder._async_refresh_card_url(hass)  # unchanged URL: nothing more
        remove.assert_called_once()


async def test_a_setup_that_fails_after_the_hub_started_stops_the_hub(hass, entry):
    hub = entry.runtime_data

    def listeners():
        return hass.bus.async_listeners().get("esphome.clowder_visit", 0)

    with patch.object(ConfigEntries, "async_forward_entry_setups", side_effect=RuntimeError):
        assert not await hass.config_entries.async_reload(entry.entry_id)
    assert hub._unsubs == [] and listeners() == 0
