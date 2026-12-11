"""Pulsante per controllare subito le nuove fatture."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import ArubaConfigEntry
from .coordinator import ArubaFibraCoordinator
from .sensor import device_info


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ArubaConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Crea il pulsante."""
    async_add_entities([ArubaCheckButton(entry.runtime_data)])


class ArubaCheckButton(CoordinatorEntity[ArubaFibraCoordinator], ButtonEntity):
    """Legge subito la casella di posta."""

    _attr_has_entity_name = True
    _attr_translation_key = "controlla_fatture"
    _attr_icon = "mdi:email-search-outline"

    def __init__(self, coordinator: ArubaFibraCoordinator) -> None:
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_controlla_fatture"
        self._attr_device_info = device_info(entry_id)
        self.entity_id = "button.aruba_fibra_controlla_fatture"

    @property
    def available(self) -> bool:
        return True

    async def async_press(self) -> None:
        await self.coordinator.async_request_refresh()
