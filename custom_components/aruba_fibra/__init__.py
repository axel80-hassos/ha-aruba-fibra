"""Aruba Fibra: archivio delle fatture Aruba.it letto dalle mail."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
import homeassistant.helpers.config_validation as cv
from homeassistant.loader import async_get_integration

from .const import CARD_FILE, DOMAIN, STATIC_URL
from .coordinator import ArubaFibraCoordinator
from .http import ArubaPdfView

PLATFORMS = [Platform.SENSOR, Platform.BUTTON]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type ArubaConfigEntry = ConfigEntry[ArubaFibraCoordinator]


async def _async_setup_frontend(hass: HomeAssistant) -> None:
    """Serve la card e il download dei PDF (una sola volta)."""
    if hass.data.get(f"{DOMAIN}_frontend"):
        return
    hass.data[f"{DOMAIN}_frontend"] = True
    www = Path(__file__).parent / "www"
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(www), False)]
    )
    version = (await async_get_integration(hass, DOMAIN)).version or "0"
    add_extra_js_url(hass, f"{STATIC_URL}/{CARD_FILE}?v={version}")
    hass.http.register_view(ArubaPdfView(hass))


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Servizio per riscaricare tutte le fatture."""

    async def rescan(call: ServiceCall) -> None:
        for entry in hass.config_entries.async_entries(DOMAIN):
            if entry.state is ConfigEntryState.LOADED:
                await entry.runtime_data.async_rescan()

    hass.services.async_register(DOMAIN, "rescan", rescan)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ArubaConfigEntry) -> bool:
    """Avvia l'integrazione."""
    coordinator = ArubaFibraCoordinator(hass, entry)
    await coordinator.async_load()
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    await _async_setup_frontend(hass)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: ArubaConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ArubaConfigEntry) -> bool:
    """Ferma l'integrazione."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
