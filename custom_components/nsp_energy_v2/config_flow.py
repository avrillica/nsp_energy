"""Setup and options: pick a rate plan, then confirm or type the rates."""
from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_AUTO_UPDATE, CONF_CPP_EVENT_ENTITY, CONF_HST, CONF_INCLUDE_TAX,
    CONF_NOTIFY_CHANGES, CONF_PLAN, CONF_REBATE, CONF_UPDATE_DAYS, DEFAULT_HST,
    DEFAULT_RATES, DEFAULT_REBATE, DEFAULT_UPDATE_DAYS, DOMAIN, PLAN_CPP, PLAN_PERIODS, PLAN_TOD, PLANS, RATE_URLS,
    rate_key,
)

RATE_BOX = selector.NumberSelector(selector.NumberSelectorConfig(
    min=0, max=5, step=0.00001, mode=selector.NumberSelectorMode.BOX,
    unit_of_measurement="$/kWh"))
PCT_BOX = selector.NumberSelector(selector.NumberSelectorConfig(
    min=0, max=30, step=0.5, mode=selector.NumberSelectorMode.BOX,
    unit_of_measurement="%"))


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
    return vol.Schema(fields)


class _Steps:
    """Two steps shared by the setup and options flows."""

    _cfg: dict[str, Any]

    def _placeholders(self) -> dict[str, str]:
        plan = self._cfg[CONF_PLAN]
        auto = self._cfg.get(CONF_AUTO_UPDATE) and plan in RATE_URLS
        return {
            "plan": plan.upper(),
            "auto_note": ("These are a fallback: when auto-update is on, rates read "
                          "from nspower.ca replace them." if auto else
                          "These rates are used as typed. Prices are before tax."),
        }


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
            self._cfg.update(user_input)
            return self.async_create_entry(title="NSP Energy Monitor", data={},
                                           options=self._cfg)
        return self.async_show_form(
            step_id="rates", data_schema=_rates_schema(self._cfg[CONF_PLAN], self._cfg),
            description_placeholders=self._placeholders())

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
            if self._cfg.get(CONF_PLAN) == PLAN_CPP and CONF_CPP_EVENT_ENTITY not in user_input:
                self._cfg.pop(CONF_CPP_EVENT_ENTITY, None)
            self._cfg.update(user_input)
            return self.async_create_entry(title="", data=self._cfg)
        return self.async_show_form(
            step_id="rates", data_schema=_rates_schema(self._cfg[CONF_PLAN], self._cfg),
            description_placeholders=self._placeholders())
