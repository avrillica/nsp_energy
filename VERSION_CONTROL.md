# Project Version Control: NSP Energy Rates

| Version | Status | Release Date | Key Changes |
| :--- | :--- | :--- | :--- |
| **1.0.0** | Obsolete | 2025 | Initial proof of concept. Hard-coded 2025 rates and basic seasonal logic. |
| **2.0.0** | Obsolete | 2026-02-22 | **Major Architecture Shift:** Domain changed to `nsp_energy_v2` to fix HA cache bugs. Added `translations/en.json`. |
| **2.1.1** | Stable | 2026-02-23 | **Bug Fix:** Resolved 500 Internal Server Error by merging `entry.data` and `entry.options` in config flow. |
| **2.1.2** | Stable | 2026-02-25 | **UX Update:** Added comprehensive user instructions and load-shifting automation strategies. |
| **2.1.3** | Obsolete | 2026-02-27 | GitHub Launch and initial HACS support. |
| **2.1.4** | Obsolete | 2026-02-27 | **Documentation Update:** Enhanced prerequisites for energy monitoring hardware and corrected Riemann sum setup instructions. |
| **2.1.5** | Obsolete | 2026-02-27 | Added Refoss EM16 support and automation examples. |
| **2.1.6** | Obsolete | 2026-02-27 | **Correction:** Updated documentation to reflect that TOD/TOU rates are available to all residential customers, not just those with heat pumps/ETS. |
| **3.0.0** | **Current** | 2026-12-17 | **Rate plans + auto-update:** Time-of-Day, Standard, Time-of-Use pilot, Critical Peak pilot, Custom flat, Custom time-of-day (own hours/prices for town utilities). In-app plan guide. May 1 2026 rates. Automatic rate check on nspower.ca (weekly by default, configurable 1-30 days, retry after 6 h on failure) with safety checks, change notification and manual fallback. NS holidays off-peak. Tax = 14% HST - 9% Your Energy Rebate. HA time zone fix, options-flow fix for HA 2024.11+, new Next Rate Change / Cheapest Rate Now / Rate Source / Refresh entities. Automatic migration from 2.x. |
