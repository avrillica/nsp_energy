"""Pure schedule logic (no Home Assistant imports, so it can be unit tested).

All datetimes passed in must already be in Nova Scotia local time.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from functools import lru_cache

# NSP plans treat these days as off-peak all day (list from nspower.ca TOD page):
# New Year's Day, Heritage Day, Good Friday, Easter Monday, Victoria Day,
# Canada Day, Natal Day, Labour Day, Truth and Reconciliation Day,
# Thanksgiving, Remembrance Day, Christmas Day, Boxing Day.


def _easter(year: int) -> date:
    """Gregorian Easter Sunday (anonymous algorithm)."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month, day = divmod(h + l - 7 * m + 114, 31)
    return date(year, month, day + 1)


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    """n-th given weekday (Mon=0) of a month."""
    first = date(year, month, 1)
    shift = (weekday - first.weekday()) % 7
    return first + timedelta(days=shift + 7 * (n - 1))


@lru_cache(maxsize=8)
def ns_holidays(year: int) -> frozenset[date]:
    easter = _easter(year)
    may25 = date(year, 5, 25)
    victoria = may25 - timedelta(days=(may25.weekday() - 0) % 7 or 7)
    return frozenset({
        date(year, 1, 1),                    # New Year's Day
        _nth_weekday(year, 2, 0, 3),         # Heritage Day (3rd Mon Feb)
        easter - timedelta(days=2),          # Good Friday
        easter + timedelta(days=1),          # Easter Monday
        victoria,                            # Victoria Day (Mon before May 25)
        date(year, 7, 1),                    # Canada Day
        _nth_weekday(year, 8, 0, 1),         # Natal Day (1st Mon Aug)
        _nth_weekday(year, 9, 0, 1),         # Labour Day (1st Mon Sep)
        date(year, 9, 30),                   # Truth and Reconciliation Day
        _nth_weekday(year, 10, 0, 2),        # Thanksgiving (2nd Mon Oct)
        date(year, 11, 11),                  # Remembrance Day
        date(year, 12, 25),                  # Christmas Day
        date(year, 12, 26),                  # Boxing Day
    })


def is_off_day(d: date) -> bool:
    """Weekend or NSP holiday."""
    return d.weekday() >= 5 or d in ns_holidays(d.year)


def parse_hours(text: str) -> frozenset[int]:
    """'7-12, 16-23' -> hours {7..11, 16..22}. '22-6' wraps past midnight.

    Raises ValueError on bad input.
    """
    hours: set[int] = set()
    for part in (text or "").replace(" ", "").split(","):
        if not part:
            continue
        start_s, sep, end_s = part.partition("-")
        if not sep:
            raise ValueError(f"'{part}' is not a range like 7-12")
        start, end = int(start_s), int(end_s)
        if not (0 <= start <= 23 and 0 <= end <= 24) or start == end:
            raise ValueError(f"'{part}' must use hours 0-24")
        if start < end:
            hours.update(range(start, end))
        else:  # wraps past midnight, e.g. 22-6
            hours.update(range(start, 24))
            hours.update(range(0, end))
    return frozenset(hours)


def custom_schedule(cfg: dict) -> dict:
    """Validate and pre-parse a custom time-of-day schedule."""
    sched = {
        "winter_months": frozenset(int(m) for m in cfg["winter_months"]),
        "winter_peak": parse_hours(cfg["winter_peak"]),
        "winter_mid": parse_hours(cfg["winter_mid"]),
        "other_peak": parse_hours(cfg["other_peak"]),
        "other_mid": parse_hours(cfg["other_mid"]),
        "offdays_offpeak": bool(cfg["offdays_offpeak"]),
    }
    for season in ("winter", "other"):
        both = sched[f"{season}_peak"] & sched[f"{season}_mid"]
        if both:
            raise ValueError(f"{season}: hours {sorted(both)} are both peak and mid-peak")
    return sched


def period_at(plan: str, t: datetime, cpp_event: bool = False,
              custom: dict | None = None) -> str:
    """Rate period for a plan at local time t."""
    h, m = t.hour, t.month
    if plan in ("standard", "custom"):
        return "flat"

    if plan == "tod":
        if is_off_day(t.date()):
            return "off_peak"
        if m in (12, 1, 2):
            if 7 <= h < 12 or 16 <= h < 23:
                return "peak"
            if 12 <= h < 16:
                return "mid_peak"
            return "off_peak"
        return "mid_peak" if 7 <= h < 23 else "off_peak"

    if plan == "tou":
        if m not in (11, 12, 1, 2, 3):
            return "summer"
        if not is_off_day(t.date()) and (7 <= h < 11 or 17 <= h < 21):
            return "peak"
        return "off_peak"

    if plan == "cpp":
        if m not in (11, 12, 1, 2, 3):
            return "summer"
        if cpp_event and t.date() not in ns_holidays(t.year):
            return "critical_peak"
        return "off_peak"

    if plan == "custom_tod":
        if custom is None:
            raise ValueError("custom_tod needs a schedule")
        if custom["offdays_offpeak"] and is_off_day(t.date()):
            return "off_peak"
        season = "winter" if m in custom["winter_months"] else "other"
        if h in custom[f"{season}_peak"]:
            return "peak"
        if h in custom[f"{season}_mid"]:
            return "mid_peak"
        return "off_peak"

    raise ValueError(f"unknown plan {plan}")


def next_change(plan: str, t: datetime, cpp_event: bool = False,
                custom: dict | None = None) -> datetime | None:
    """Start of the next different period (all boundaries are on the hour).

    CPP events are announced, not scheduled, so they are not predicted.
    Returns None for flat plans.
    """
    if plan in ("standard", "custom"):
        return None
    current = period_at(plan, t, cpp_event, custom)
    probe = t.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    for _ in range(24 * 400):  # a full year covers every seasonal change
        if period_at(plan, probe, False, custom) != current:
            return probe
        probe += timedelta(hours=1)
    return None


def upcoming(plan: str, t: datetime, hours: int = 24,
             custom: dict | None = None) -> list[dict]:
    """Hour-by-hour periods for the next N hours (for automations/charts)."""
    start = t.replace(minute=0, second=0, microsecond=0)
    return [
        {"start": (start + timedelta(hours=i)).isoformat(),
         "period": period_at(plan, start + timedelta(hours=i), False, custom)}
        for i in range(hours)
    ]
