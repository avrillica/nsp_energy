"""Button to re-read the rates from nspower.ca right away."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory

from .sensor import NSPEntity


async def async_setup_entry(hass, entry, async_add_entities):
    rates = entry.runtime_data
    if rates.auto:
        async_add_entities([RefreshRates(rates)])


class RefreshRates(NSPEntity, ButtonEntity):
    _attr_icon = "mdi:refresh"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, rates):
        super().__init__(rates, "refresh_rates", "NSP Refresh Rates")

    async def async_press(self) -> None:
        await self.rates.async_refresh()
