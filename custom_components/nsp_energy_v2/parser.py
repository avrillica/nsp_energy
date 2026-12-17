"""Read NSP rates from nspower.ca page HTML (pure functions, unit tested).

Every parser returns {period: $/kWh} or raises ParseError. Nothing here guesses:
if the page doesn't look like expected, the integration keeps the last good rates.
"""
from __future__ import annotations

import html as _html
import re

from .const import PLAN_CPP, PLAN_STANDARD, PLAN_TOD, PLAN_TOU


class ParseError(Exception):
    """Page content did not match the expected rate layout."""


_NUM = r"(\d{1,3}\.\d{2,4})"
_CENTS = r"\s*(?:¢|cents?)\s*(?:/|per)?\s*(?:kwh|kw\.h|kilowatt[- ]hours?)"
_PRICE_RE = re.compile(_NUM + _CENTS, re.I)


def page_text(raw_html: str) -> str:
    """Strip scripts/styles/tags, decode entities, collapse whitespace."""
    txt = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", raw_html)
    txt = re.sub(r"(?s)<[^>]+>", " ", txt)
    txt = _html.unescape(txt).replace("\xa0", " ")
    return re.sub(r"\s+", " ", txt).strip()


def _prices(text: str) -> list[float]:
    """Distinct cent prices in page order, converted to $/kWh."""
    seen: list[float] = []
    for m in _PRICE_RE.finditer(text):
        v = round(float(m.group(1)) / 100, 5)
        if v not in seen:
            seen.append(v)
    return seen


def _labelled(text: str, label: str) -> float | None:
    m = re.search(re.escape(label) + r"\)?\s*:?\s*" + _NUM + _CENTS, text, re.I)
    return round(float(m.group(1)) / 100, 5) if m else None


def parse_tod(text: str) -> dict[str, float]:
    rates = {
        "peak": _labelled(text, "On-Peak"),
        "mid_peak": _labelled(text, "Mid-Peak"),
        "off_peak": _labelled(text, "Off-Peak"),
    }
    if None in rates.values():
        raise ParseError(f"TOD labels not all found: {rates}")
    if not rates["peak"] > rates["mid_peak"] > rates["off_peak"]:
        raise ParseError(f"TOD rates out of order: {rates}")
    return rates


def parse_standard(text: str) -> dict[str, float]:
    m = re.search(r"energy (?:charge|rate)[^¢]{0,120}?" + _NUM + _CENTS, text, re.I)
    if m:
        return {"flat": round(float(m.group(1)) / 100, 5)}
    prices = _prices(text)
    if len(prices) == 1:
        return {"flat": prices[0]}
    raise ParseError(f"standard rate not found (prices seen: {prices})")


def parse_tou(text: str) -> dict[str, float]:
    prices = _prices(text)
    if len(prices) != 3:
        raise ParseError(f"TOU expected 3 prices, got {prices}")
    hi, mid, lo = sorted(prices, reverse=True)
    return {"peak": hi, "off_peak": mid, "summer": lo}


def parse_cpp(text: str) -> dict[str, float]:
    prices = _prices(text)
    if len(prices) != 2:
        raise ParseError(f"CPP expected 2 prices, got {prices}")
    hi, lo = sorted(prices, reverse=True)
    if hi < lo * 3:
        raise ParseError(f"CPP event price not clearly higher: {prices}")
    return {"critical_peak": hi, "off_peak": lo}  # summer stays manual


PARSERS = {
    PLAN_TOD: parse_tod,
    PLAN_STANDARD: parse_standard,
    PLAN_TOU: parse_tou,
    PLAN_CPP: parse_cpp,
}


def sanity_check(new: dict[str, float], last: dict[str, float] | None,
                 max_change: float) -> None:
    """Reject absurd values or big jumps versus the last known rates."""
    for period, value in new.items():
        if not 0.02 <= value <= 5.0:
            raise ParseError(f"{period} rate {value} $/kWh is outside 0.02-5.00")
        if last and period in last and last[period]:
            change = abs(value - last[period]) / last[period]
            if change > max_change:
                raise ParseError(
                    f"{period} moved {change:.0%} ({last[period]} -> {value}); "
                    "ignored to be safe, set it manually if it is real")
