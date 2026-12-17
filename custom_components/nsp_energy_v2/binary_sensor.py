"""'Cheapest rate now' helper for automations."""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity

from .sensor import NSPEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([CheapestNow(entry.runtime_data)])


class CheapestNow(NSPEntity, BinarySensorEntity):
    _attr_icon = "mdi:piggy-bank-outline"

    def __init__(self, rates):
        super().__init__(rates, "cheapest_now", "NSP Cheapest Rate Now")

    @property
    def is_on(self) -> bool:
        r = self.rates
        return r.price(r.period()) <= min(r.price(p) for p in r.base_rates) + 1e-9
