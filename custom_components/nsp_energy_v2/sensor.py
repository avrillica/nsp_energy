"""Sensors. Unique IDs of the five original sensors are unchanged, so existing
entity IDs (sensor.nsp_current_price, ...) and their history keep working."""
from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass, SensorEntity, SensorStateClass)
from homeassistant.const import EntityCategory
from homeassistant.core import callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.util import dt as dt_util

from . import schedule


async def async_setup_entry(hass, entry, async_add_entities):
    rates = entry.runtime_data
    async_add_entities([
        CurrentPrice(rates), CurrentPeriod(rates), NextPrice(rates),
        NextPeriod(rates), TaxActive(rates), NextChange(rates), RateStatus(rates),
    ])


class NSPEntity:
    """Shared plumbing: refresh whenever the rate object signals a change."""

    _attr_should_poll = False

    def __init__(self, rates, key: str, name: str) -> None:
        self.rates = rates
        self._attr_name = name
        self._attr_unique_id = f"{rates.entry.entry_id}_{key}"

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_dispatcher_connect(
            self.hass, self.rates.signal, self._refresh))

    @callback
    def _refresh(self) -> None:
        self.async_write_ha_state()

    def _next_period(self) -> str:
        nxt = self.rates.next_change()
        return self.rates.period(nxt) if nxt else self.rates.period()


class PriceBase(NSPEntity, SensorEntity):
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 4
    _attr_icon = "mdi:cash-clock"

    @property
    def native_unit_of_measurement(self) -> str:
        return f"{self.hass.config.currency}/kWh"


class CurrentPrice(PriceBase):
    def __init__(self, rates):
        super().__init__(rates, "curr_price_v219", "NSP Current Price")

    @property
    def native_value(self):
        return self.rates.price(self.rates.period())

    @property
    def extra_state_attributes(self):
        r = self.rates
        return {
            "rate_plan": r.plan,
            "period": r.period(),
            "price_before_tax": r.base_rates[r.period()],
            "all_prices": {p: r.price(p) for p in r.base_rates},
            "rate_source": r.source,
        }


class NextPrice(PriceBase):
    def __init__(self, rates):
        super().__init__(rates, "next_price_v219", "NSP Next Price")

    @property
    def native_value(self):
        return self.rates.price(self._next_period())

    @property
    def extra_state_attributes(self):
        nxt = self.rates.next_change()
        return {"starts": nxt.isoformat() if nxt else None}


class CurrentPeriod(NSPEntity, SensorEntity):
    _attr_icon = "mdi:clock-time-four-outline"

    def __init__(self, rates):
        super().__init__(rates, "curr_period_v219", "NSP Current Period")

    @property
    def native_value(self):
        return self.rates.period()

    @property
    def extra_state_attributes(self):
        return {
            "rate_plan": self.rates.plan,
            "is_holiday_or_weekend": schedule.is_off_day(dt_util.now().date()),
            "next_24h": schedule.upcoming(self.rates.plan, dt_util.now(), 24, self.rates.custom),
        }


class NextPeriod(NSPEntity, SensorEntity):
    _attr_icon = "mdi:clock-end"

    def __init__(self, rates):
        super().__init__(rates, "next_period_v219", "NSP Next Period")

    @property
    def native_value(self):
        return self._next_period()


class NextChange(NSPEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:timer-sand"

    def __init__(self, rates):
        super().__init__(rates, "next_change", "NSP Next Rate Change")

    @property
    def native_value(self):
        return self.rates.next_change()


class TaxActive(NSPEntity, SensorEntity):
    _attr_icon = "mdi:percent"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, rates):
        super().__init__(rates, "tax_active_v219", "NSP Tax Active")

    @property
    def native_value(self):
        return "Yes" if self.rates.include_tax else "No"

    @property
    def extra_state_attributes(self):
        r = self.rates
        return {"hst_percent": r.hst, "rebate_percent": r.rebate,
                "effective_tax_percent": round((r.tax_multiplier - 1) * 100, 2)}


class RateStatus(NSPEntity, SensorEntity):
    _attr_icon = "mdi:web-sync"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, rates):
        super().__init__(rates, "rate_status", "NSP Rate Source")

    @property
    def native_value(self):
        r = self.rates
        if r.auto and r.last_error:
            return "website error, using last known"
        return r.source

    @property
    def extra_state_attributes(self):
        r = self.rates
        fmt = lambda d: d.isoformat() if d else None  # noqa: E731
        return {
            "auto_update": r.auto,
            "last_check": fmt(r.last_check),
            "last_success": fmt(r.last_success),
            "last_error": r.last_error,
            "check_every_days": r.every.days,
            "next_check": fmt(r.next_refresh),
            "rates_before_tax": r.base_rates,
            "manual_rates": r.manual,
        }
