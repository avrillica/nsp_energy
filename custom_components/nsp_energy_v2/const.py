"""Constants for the NSP Energy Monitor integration."""

DOMAIN = "nsp_energy_v2"
PLATFORMS = ["sensor", "binary_sensor", "button"]

# ---- Rate plans -----------------------------------------------------------
PLAN_TOD = "tod"            # Domestic Service Time-of-Day (optional tariff)
PLAN_STANDARD = "standard"  # Standard Residential (flat, all day, all year)
PLAN_TOU = "tou"            # Time-of-Use rate pilot
PLAN_CPP = "cpp"            # Critical Peak Pricing rate pilot
PLAN_CUSTOM = "custom"      # Any other flat rate typed in by the user

PLANS = [PLAN_TOD, PLAN_STANDARD, PLAN_TOU, PLAN_CPP, PLAN_CUSTOM]

# Periods each plan uses (order = most to least expensive, used for checks).
PLAN_PERIODS = {
    PLAN_TOD: ["peak", "mid_peak", "off_peak"],
    PLAN_STANDARD: ["flat"],
    PLAN_TOU: ["peak", "off_peak", "summer"],
    PLAN_CPP: ["critical_peak", "off_peak", "summer"],
    PLAN_CUSTOM: ["flat"],
}

# Rates in $/kWh before tax. Source: nspower.ca, "Rates updated as of May 1, 2026".
# CPP summer (Apr-Oct) is not published on the CPP page; the TOU summer rate is
# used as a starting value and should be checked against your bill.
DEFAULT_RATES = {
    PLAN_TOD: {"peak": 0.25188, "mid_peak": 0.20263, "off_peak": 0.12436},
    PLAN_STANDARD: {"flat": 0.19128},
    PLAN_TOU: {"peak": 0.37321, "off_peak": 0.19128, "summer": 0.13213},
    PLAN_CPP: {"critical_peak": 1.82871, "off_peak": 0.16215, "summer": 0.13213},
    PLAN_CUSTOM: {"flat": 0.19128},
}
DEFAULT_RATES_DATE = "2026-05-01"

# Pages the auto-update reads. Only the page for the chosen plan is fetched.
RATE_URLS = {
    PLAN_TOD: "https://www.nspower.ca/your-home/residential-rates/time-of-day",
    PLAN_STANDARD: "https://www.nspower.ca/your-home/residential-rates/standard-residential",
    PLAN_TOU: "https://www.nspower.ca/your-home/residential-rates/time-of-use",
    PLAN_CPP: "https://www.nspower.ca/your-home/residential-rates/critical-peak",
}

# ---- Config / option keys ---------------------------------------------------
CONF_PLAN = "rate_plan"
CONF_AUTO_UPDATE = "auto_update"
CONF_INCLUDE_TAX = "include_tax"
CONF_HST = "hst_percent"
CONF_REBATE = "rebate_percent"
CONF_CPP_EVENT_ENTITY = "cpp_event_entity"
CONF_NOTIFY_CHANGES = "notify_rate_changes"
CONF_UPDATE_DAYS = "update_interval_days"

# Manual rates are stored as "<plan>__<period>", e.g. "tod__peak".
def rate_key(plan: str, period: str) -> str:
    return f"{plan}__{period}"

# Nova Scotia: HST 14% since April 1, 2025. Residential electricity gets the
# Your Energy Rebate (9%, the provincial part of HST) on the bill, so the
# effective tax on a domestic-rate bill is 5%.
DEFAULT_HST = 14.0
DEFAULT_REBATE = 9.0

# Safety limits for values read from the website.
MAX_AUTO_CHANGE = 0.40      # reject auto rates that move >40% from the last known
DEFAULT_UPDATE_DAYS = 7     # NSP changes rates a few times a year
CHECK_EVERY_HOURS = 6       # how often we look whether a refresh is due

# Legacy (v2.x) keys, used only for migration.
LEGACY_PEAK = "peak_price"
LEGACY_MID = "mid_price"
LEGACY_OFF = "offpeak_price"
LEGACY_DEFAULTS = {LEGACY_PEAK: 0.23821, LEGACY_MID: 0.19243, LEGACY_OFF: 0.11966}

SIGNAL_UPDATE = f"{DOMAIN}_update_{{}}"
