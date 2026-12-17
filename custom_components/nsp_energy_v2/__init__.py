"""NSP Energy Monitor: Nova Scotia Power rate plans for Home Assistant."""
from __future__ import annotations

import logging

import aiohttp
from datetime import datetime, timedelta

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_time_change,
    async_track_time_interval,
)
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import schedule
from .const import (
    CONF_AUTO_UPDATE, CONF_CPP_EVENT_ENTITY, CONF_HST, CONF_INCLUDE_TAX,
    CHECK_EVERY_HOURS, CONF_NOTIFY_CHANGES, CONF_PLAN, CONF_REBATE,
    CONF_UPDATE_DAYS, DEFAULT_HST, DEFAULT_RATES, DEFAULT_REBATE, DEFAULT_UPDATE_DAYS, DOMAIN, LEGACY_DEFAULTS, LEGACY_MID, LEGACY_OFF,
    LEGACY_PEAK, MAX_AUTO_CHANGE, PLAN_PERIODS, PLAN_TOD,
    PLAN_CUSTOM_TOD, PLATFORMS, RATE_URLS, SIGNAL_UPDATE, rate_key,
    CT_DEFAULTS, CONF_CT_WINTER_MONTHS, CONF_CT_WINTER_PEAK, CONF_CT_WINTER_MID,
    CONF_CT_OTHER_PEAK, CONF_CT_OTHER_MID, CONF_CT_OFFDAYS,
)
from .parser import PARSERS, ParseError, page_text, sanity_check

_LOGGER = logging.getLogger(__name__)
STORE_VERSION = 1


def merged(entry: ConfigEntry) -> dict:
    return {**entry.data, **entry.options}


class NSPRates:
    """Holds the active rates and tells entities when anything changes."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        cfg = merged(entry)
        self.plan: str = cfg.get(CONF_PLAN, PLAN_TOD)
        self.auto: bool = cfg.get(CONF_AUTO_UPDATE, True) and self.plan in RATE_URLS
        self.include_tax: bool = cfg.get(CONF_INCLUDE_TAX, True)
        self.hst: float = float(cfg.get(CONF_HST, DEFAULT_HST))
        self.rebate: float = float(cfg.get(CONF_REBATE, DEFAULT_REBATE))
        self.notify: bool = cfg.get(CONF_NOTIFY_CHANGES, True)
        self.every = timedelta(days=float(cfg.get(CONF_UPDATE_DAYS, DEFAULT_UPDATE_DAYS)))
        self.cpp_entity: str | None = cfg.get(CONF_CPP_EVENT_ENTITY) or None
        self.manual = {
            p: float(cfg.get(rate_key(self.plan, p), DEFAULT_RATES[self.plan][p]))
            for p in PLAN_PERIODS[self.plan]
        }
        self.custom = None
        if self.plan == PLAN_CUSTOM_TOD:
            g = lambda k: cfg.get(k, CT_DEFAULTS[k])  # noqa: E731
            self.custom = schedule.custom_schedule({
                "winter_months": g(CONF_CT_WINTER_MONTHS),
                "winter_peak": g(CONF_CT_WINTER_PEAK), "winter_mid": g(CONF_CT_WINTER_MID),
                "other_peak": g(CONF_CT_OTHER_PEAK), "other_mid": g(CONF_CT_OTHER_MID),
                "offdays_offpeak": g(CONF_CT_OFFDAYS)})
        self.fetched: dict[str, float] = {}
        self.last_check: datetime | None = None
        self.last_success: datetime | None = None
        self.last_error: str | None = None
        self._store = Store(hass, STORE_VERSION, f"{DOMAIN}.{entry.entry_id}")
        self._unsubs: list = []

    # ---- rates ----------------------------------------------------------
    @property
    def signal(self) -> str:
        return SIGNAL_UPDATE.format(self.entry.entry_id)

    @property
    def tax_multiplier(self) -> float:
        if not self.include_tax:
            return 1.0
        return 1 + max(self.hst - self.rebate, 0) / 100

    @property
    def base_rates(self) -> dict[str, float]:
        """Pre-tax $/kWh per period: website values over manual ones."""
        rates = dict(self.manual)
        if self.auto:
            rates.update(self.fetched)
        return rates

    @property
    def source(self) -> str:
        if not self.auto:
            return "manual"
        return "nspower.ca" if self.fetched else "manual (website not read yet)"

    def cpp_event(self) -> bool:
        if not self.cpp_entity:
            return False
        st = self.hass.states.get(self.cpp_entity)
        return st is not None and st.state == "on"

    def period(self, when: datetime | None = None) -> str:
        """Period now (honours a live CPP event) or at a future time."""
        if when is None:
            return schedule.period_at(self.plan, dt_util.now(), self.cpp_event(), self.custom)
        return schedule.period_at(self.plan, when, False, self.custom)

    def price(self, period: str) -> float:
        return round(self.base_rates[period] * self.tax_multiplier, 5)

    def next_change(self) -> datetime | None:
        return schedule.next_change(self.plan, dt_util.now(), self.cpp_event(), self.custom)

    # ---- lifecycle ------------------------------------------------------
    async def async_start(self) -> None:
        saved = await self._store.async_load() or {}
        if saved.get("plan") == self.plan:
            self.fetched = saved.get("rates", {})
            if saved.get("last_success"):
                self.last_success = dt_util.parse_datetime(saved["last_success"])
                self.last_check = self.last_success

        self._unsubs.append(async_track_time_change(
            self.hass, self._tick, minute=0, second=1))
        if self.cpp_entity:
            self._unsubs.append(async_track_state_change_event(
                self.hass, [self.cpp_entity], self._cpp_changed))
        if self.auto:
            # Look every few hours whether a refresh is due. Survives restarts,
            # because "due" is based on the saved time of the last check.
            self._unsubs.append(async_track_time_interval(
                self.hass, self._maybe_refresh, timedelta(hours=CHECK_EVERY_HOURS)))
            self.hass.async_create_task(self._maybe_refresh(dt_util.now()))

    @callback
    def async_stop(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()

    @callback
    def _tick(self, _now: datetime) -> None:
        async_dispatcher_send(self.hass, self.signal)

    @callback
    def _cpp_changed(self, _event: Event) -> None:
        async_dispatcher_send(self.hass, self.signal)

    @property
    def next_refresh(self) -> datetime | None:
        if not self.auto:
            return None
        if self.last_check is None:
            return dt_util.now()
        # After a failed read, retry in 6 hours instead of waiting a full interval.
        wait = timedelta(hours=CHECK_EVERY_HOURS) if self.last_error else self.every
        return self.last_check + wait

    async def _maybe_refresh(self, _now: datetime) -> None:
        due = self.next_refresh
        if due is not None and dt_util.now() >= due - timedelta(minutes=5):
            await self.async_refresh()

    async def async_refresh(self) -> None:
        """Read the plan's page on nspower.ca and adopt valid rates."""
        if self.plan not in RATE_URLS:
            return
        self.last_check = dt_util.now()
        try:
            session = async_get_clientsession(self.hass)
            async with session.get(RATE_URLS[self.plan], timeout=aiohttp.ClientTimeout(total=30),
                                   headers={"User-Agent": "HomeAssistant-NSPEnergy"}) as resp:
                resp.raise_for_status()
                raw = await resp.text()
            new = PARSERS[self.plan](page_text(raw))
            sanity_check(new, self.fetched or self.manual, MAX_AUTO_CHANGE)
        except ParseError as err:
            self.last_error = f"Could not read rates: {err}"
            _LOGGER.warning("NSP rates: %s", self.last_error)
        except Exception as err:  # network, HTTP, timeouts
            self.last_error = f"Website not reachable: {err}"
            _LOGGER.warning("NSP rates: %s", self.last_error)
        else:
            old = self.base_rates
            self.fetched = new
            self.last_success = dt_util.now()
            self.last_error = None
            await self._store.async_save({
                "plan": self.plan, "rates": new,
                "last_success": self.last_success.isoformat()})
            changed = {p: (old.get(p), v) for p, v in new.items()
                       if old.get(p) is not None and abs(old[p] - v) > 1e-6}
            if changed and self.notify:
                lines = "\n".join(f"- {p}: {a*100:.3f} → {b*100:.3f} ¢/kWh"
                                  for p, (a, b) in changed.items())
                persistent_notification.async_create(
                    self.hass,
                    f"Nova Scotia Power changed the {self.plan.upper()} rates "
                    f"(before tax):\n{lines}",
                    title="NSP rates updated",
                    notification_id=f"{DOMAIN}_rates_changed")
        async_dispatcher_send(self.hass, self.signal)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    rates = NSPRates(hass, entry)
    await rates.async_start()
    entry.runtime_data = rates
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_update_listener))
    return True


async def _update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        entry.runtime_data.async_stop()
    return ok


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """v1 (2.x releases: TOD only, 15% tax) -> v2."""
    if entry.version == 1:
        old = merged(entry)
        new = {
            CONF_PLAN: PLAN_TOD,
            CONF_AUTO_UPDATE: True,
            CONF_INCLUDE_TAX: old.get(CONF_INCLUDE_TAX, True),
            CONF_HST: DEFAULT_HST,
            CONF_REBATE: DEFAULT_REBATE,
            CONF_NOTIFY_CHANGES: True,
        }
        # Keep rates the user typed in themselves; replace the old shipped defaults.
        for legacy, period in ((LEGACY_PEAK, "peak"), (LEGACY_MID, "mid_peak"),
                               (LEGACY_OFF, "off_peak")):
            value = old.get(legacy)
            if value is not None and abs(float(value) - LEGACY_DEFAULTS[legacy]) > 1e-6:
                new[rate_key(PLAN_TOD, period)] = float(value)
            else:
                new[rate_key(PLAN_TOD, period)] = DEFAULT_RATES[PLAN_TOD][period]
        hass.config_entries.async_update_entry(entry, data={}, options=new, version=2)
        _LOGGER.info("NSP Energy migrated to config version 2 (rate plans)")
    return True

