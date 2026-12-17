"""Setup and options: pick a rate plan, then confirm or type the rates."""
from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector

from . import schedule
from .const import (
    CONF_AUTO_UPDATE, CONF_CPP_EVENT_ENTITY, CONF_CT_OFFDAYS, CONF_CT_OTHER_MID,
    CONF_CT_OTHER_PEAK, CONF_CT_WINTER_MID, CONF_CT_WINTER_MONTHS,
    CONF_CT_WINTER_PEAK, CONF_HST, CONF_INCLUDE_TAX, CONF_NOTIFY_CHANGES,
    CONF_PLAN, CONF_REBATE, CONF_UPDATE_DAYS, CT_DEFAULTS, DEFAULT_HST,
    DEFAULT_RATES, DEFAULT_REBATE, DEFAULT_UPDATE_DAYS, DOMAIN, PLAN_CPP,
    PLAN_CUSTOM_TOD, PLAN_PERIODS, PLAN_TOD, PLANS, RATE_URLS, rate_key,
)

RATE_BOX = selector.NumberSelector(selector.NumberSelectorConfig(
    min=0, max=5, step="any", mode=selector.NumberSelectorMode.BOX,
    unit_of_measurement="$/kWh"))
PCT_BOX = selector.NumberSelector(selector.NumberSelectorConfig(
    min=0, max=30, step=0.5, mode=selector.NumberSelectorMode.BOX,
    unit_of_measurement="%"))
MONTHS = selector.SelectSelector(selector.SelectSelectorConfig(
    options=[str(m) for m in range(1, 13)], multiple=True,
    translation_key="month", mode=selector.SelectSelectorMode.DROPDOWN))
HOURS_TEXT = selector.TextSelector()

# Shown on the rates page so people know what each plan means and who has it.
PLAN_HELP = {
    "tod": ("**Time-of-Day** (NSP optional tariff). Dec-Feb weekdays: on-peak "
            "7am-12pm and 4-11pm, mid-peak 12-4pm, off-peak 11pm-7am. Mar-Nov "
            "weekdays: mid-peak 7am-11pm, off-peak overnight. Weekends and "
            "holidays are off-peak all day."),
    "standard": ("**Standard Residential**: one price all day, all year. This is "
                 "the NSP plan you're on unless you signed up for another one."),
    "tou": ("**Time-of-Use pilot** (closed to new applicants). Nov-Mar weekdays: "
            "peak 7-11am and 5-9pm, off-peak the rest. Apr-Oct: one low price 24/7."),
    "cpp": ("**Critical Peak Pricing pilot** (closed to new applicants). Nov-Mar: "
            "low price except during 4-hour events NSP announces by text/email the "
            "day before. Apr-Oct: one price. Pick an on/off entity that you turn "
            "on during an event."),
    "custom": ("**Custom flat rate**: one price you type in. Use it for the town "
               "utilities (Antigonish, Berwick, Canso, Lunenburg, Mahone Bay, "
               "Riverport) or any rate not listed. Copy the energy charge from your "
               "bill (before tax). Never updated automatically."),
    "custom_tod": ("**Custom time-of-day**: your own hours and prices, e.g. a town "
                   "utility's time-of-day rate. Hours are 24-hour ranges, end hour "
                   "not included: `7-12, 16-23` = 7:00-11:59 and 16:00-22:59. "
                   "`22-6` wraps past midnight. Hours you don't list are off-peak. "
                   "Leave a box empty if that season has no such period. Starting "
                   "values are NSP's Time-of-Day schedule. Never updated automatically."),
}


def _plan_schema(cur: dict[str, Any]) -> vol.Schema:
    return vol.Schema({
        vol.Required(CONF_PLAN, default=cur.get(CONF_PLAN, PLAN_TOD)):
            selector.SelectSelector(selector.SelectSelectorConfig(
                options=PLANS, translation_key="rate_plan",
                mode=selector.SelectSelectorMode.LIST)),
        vol.Required(CONF_AUTO_UPDATE, default=cur.get(CONF_AUTO_UPDATE, True)): bool,
        vol.Required(CONF_UPDATE_DAYS, default=cur.get(CONF_UPDATE_DAYS, DEFAULT_UPDATE_DAYS)):
            selector.NumberSelector(selector.NumberSelectorConfig(
                min=1, max=30, step=1, mode=selector.NumberSelectorMode.BOX,
                unit_of_measurement="days")),
        vol.Required(CONF_NOTIFY_CHANGES, default=cur.get(CONF_NOTIFY_CHANGES, True)): bool,
        vol.Required(CONF_INCLUDE_TAX, default=cur.get(CONF_INCLUDE_TAX, True)): bool,
        vol.Required(CONF_HST, default=cur.get(CONF_HST, DEFAULT_HST)): PCT_BOX,
        vol.Required(CONF_REBATE, default=cur.get(CONF_REBATE, DEFAULT_REBATE)): PCT_BOX,
    })


def _rates_schema(plan: str, cur: dict[str, Any]) -> vol.Schema:
    fields: dict = {}
    for period in PLAN_PERIODS[plan]:
        key = rate_key(plan, period)
        fields[vol.Required(key, default=cur.get(key, DEFAULT_RATES[plan][period]))] = RATE_BOX
    if plan == PLAN_CPP:
        opt = {"suggested_value": cur.get(CONF_CPP_EVENT_ENTITY)}
        fields[vol.Optional(CONF_CPP_EVENT_ENTITY, description=opt)] = selector.EntitySelector(
            selector.EntitySelectorConfig(domain=["binary_sensor", "input_boolean", "switch"]))
    if plan == PLAN_CUSTOM_TOD:
        g = lambda k: cur.get(k, CT_DEFAULTS[k])  # noqa: E731
        fields[vol.Required(CONF_CT_WINTER_MONTHS, default=g(CONF_CT_WINTER_MONTHS))] = MONTHS
        for key in (CONF_CT_WINTER_PEAK, CONF_CT_WINTER_MID,
                    CONF_CT_OTHER_PEAK, CONF_CT_OTHER_MID):
            fields[vol.Optional(key, description={"suggested_value": g(key)})] = HOURS_TEXT
        fields[vol.Required(CONF_CT_OFFDAYS, default=g(CONF_CT_OFFDAYS))] = bool
    return vol.Schema(fields)


def _validate(plan: str, data: dict[str, Any]) -> dict[str, str]:
    """Check a custom schedule; return form errors (empty when fine)."""
    if plan != PLAN_CUSTOM_TOD:
        return {}
    try:
        schedule.custom_schedule({
            "winter_months": data.get(CONF_CT_WINTER_MONTHS, []),
            "winter_peak": data.get(CONF_CT_WINTER_PEAK, ""),
            "winter_mid": data.get(CONF_CT_WINTER_MID, ""),
            "other_peak": data.get(CONF_CT_OTHER_PEAK, ""),
            "other_mid": data.get(CONF_CT_OTHER_MID, ""),
            "offdays_offpeak": data.get(CONF_CT_OFFDAYS, True),
        })
    except (ValueError, TypeError) as err:
        return {"base": "overlap" if "both" in str(err) else "bad_hours"}
    return {}


def _normalise(plan: str, data: dict[str, Any]) -> dict[str, Any]:
    """Empty hour boxes are omitted by the form; store them as empty strings."""
    if plan == PLAN_CUSTOM_TOD:
        for key in (CONF_CT_WINTER_PEAK, CONF_CT_WINTER_MID,
                    CONF_CT_OTHER_PEAK, CONF_CT_OTHER_MID):
            data.setdefault(key, "")
    return data


class _Steps:
    """Rates step shared by the setup and options flows."""

    _cfg: dict[str, Any]

    def _placeholders(self) -> dict[str, str]:
        plan = self._cfg[CONF_PLAN]
        auto = self._cfg.get(CONF_AUTO_UPDATE) and plan in RATE_URLS
        note = ("These prices are only a fallback: with auto-update on, the prices "
                "on nspower.ca replace them." if auto else
                "These prices are used exactly as typed (before tax).")
        return {"help": PLAN_HELP[plan], "auto_note": note}

    def _rates_form(self, errors=None, data=None):
        plan = self._cfg[CONF_PLAN]
        return self.async_show_form(
            step_id="rates", data_schema=_rates_schema(plan, data or self._cfg),
            description_placeholders=self._placeholders(), errors=errors or {})


class NSPEnergyFlowHandler(_Steps, config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 2

    def __init__(self) -> None:
        self._cfg = {}

    async def async_step_user(self, user_input=None):
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        if user_input is not None:
            self._cfg.update(user_input)
            return await self.async_step_rates()
        return self.async_show_form(step_id="user", data_schema=_plan_schema({}))

    async def async_step_rates(self, user_input=None):
        if user_input is not None:
            plan = self._cfg[CONF_PLAN]
            data = _normalise(plan, dict(user_input))
            if errors := _validate(plan, data):
                return self._rates_form(errors, {**self._cfg, **data})
            self._cfg.update(data)
            return self.async_create_entry(title="NSP Energy Monitor", data={},
                                           options=self._cfg)
        return self._rates_form()

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return NSPEnergyOptionsFlow()


class NSPEnergyOptionsFlow(_Steps, config_entries.OptionsFlow):
    """Same two steps; HA provides self.config_entry (2024.11+)."""

    async def async_step_init(self, user_input=None):
        if not hasattr(self, "_cfg"):
            self._cfg = {**self.config_entry.data, **self.config_entry.options}
        if user_input is not None:
            self._cfg.update(user_input)
            return await self.async_step_rates()
        return self.async_show_form(step_id="init", data_schema=_plan_schema(self._cfg))

    async def async_step_rates(self, user_input=None):
        if user_input is not None:
            plan = self._cfg[CONF_PLAN]
            data = _normalise(plan, dict(user_input))
            if errors := _validate(plan, data):
                return self._rates_form(errors, {**self._cfg, **data})
            if plan == PLAN_CPP and CONF_CPP_EVENT_ENTITY not in data:
                self._cfg.pop(CONF_CPP_EVENT_ENTITY, None)
            self._cfg.update(data)
            return self.async_create_entry(title="", data=self._cfg)
        return self._rates_form()
