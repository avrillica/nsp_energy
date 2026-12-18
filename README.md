# NSP Energy Monitor (v3.0.0)

A Home Assistant integration for **Nova Scotia Power (NSP)** customers. It knows every residential rate plan, keeps the prices current from nspower.ca, and gives you sensors for the Energy dashboard and for automations ("run the dryer when power is cheapest").

*Community project, not affiliated with or endorsed by Nova Scotia Power.*

## Rate plans

| Plan | How the price works |
| :--- | :--- |
| **Time-of-Day** (optional tariff) | Winter weekdays (Dec–Feb): on-peak 7am–12pm and 4–11pm, mid-peak 12–4pm, off-peak 11pm–7am. Mar–Nov weekdays: mid-peak 7am–11pm, off-peak overnight. Weekends and holidays off-peak all day. |
| **Standard Residential** | One flat rate, all day, all year. |
| **Time-of-Use pilot** | Nov–Mar weekdays: peak 7–11am and 5–9pm, off-peak otherwise. Apr–Oct: one lower rate 24/7. |
| **Critical Peak Pricing pilot** | Nov–Mar: low off-peak rate, very high rate during 4-hour critical peak events. Apr–Oct: one rate. |
| **Custom flat rate** | One price you type in, e.g. a town utility's rate. |
| **Custom time-of-day** | Your own hours and prices (peak / mid-peak / off-peak, winter months, weekends). For town utilities that bill by time of day, or if NSP changes its hours. |

## Which plan am I on?

Look at the rate name on your power bill.

* **Most NSP customers** are on **Standard Residential** (one price all day).
* Signed up with NSP for peak/off-peak pricing → **Time-of-Day**.
* Joined NSP's 2025–26 pilots (now closed to new applicants) → **Time-of-Use** or **Critical Peak Pricing**.
* Power from a **town utility** instead of NSP: Antigonish, Berwick, Canso (Guysborough), Lunenburg, Mahone Bay or Riverport. These towns set their own prices, approved by the Nova Scotia Energy Board. Use **Custom flat rate**, or **Custom time-of-day** if your bill has time-of-day pricing, and copy the prices from your bill.

**Why not by postal code?** The plan belongs to your account, not your address: two neighbours can be on different NSP plans. Town utilities also share postal codes with the NSP-served areas around them, so a postal code can't reliably say who supplies you.

Default rates (before tax) are NSP's published rates **as of May 1, 2026**:

| Plan | Rates (¢/kWh) |
| :--- | :--- |
| Time-of-Day | on-peak 25.188 · mid-peak 20.263 · off-peak 12.436 |
| Standard | 19.128 |
| Time-of-Use | winter peak 37.321 · winter off-peak 19.128 · summer 13.213 |
| Critical Peak | event 182.871 · winter off-peak 16.215 · summer 13.213 *(summer not published, check your bill)* |

Base charge ($20.08/month on NSP plans) is not part of the per-kWh price.

## Custom time-of-day

Set the winter months, then weekday peak and mid-peak hours for winter and for the rest of the year. Hours are 24-hour ranges, end hour not included: `7-12, 16-23` means 7:00–11:59 and 16:00–22:59; `22-6` wraps past midnight. Any hour not listed is off-peak. You can choose whether weekends and holidays are off-peak all day. The form starts with NSP's Time-of-Day schedule, so you only change what differs.

Example, a town rate with winter peaks 7am–1pm and 4–10pm, mid-peak 1–4pm: winter peak `7-13, 16-22`, winter mid-peak `13-16`, rest of year mid-peak `7-22`.

Custom plans are never updated automatically: update the prices when your bill shows a change.

## Automatic rate updates

With **Update rates automatically** on, the integration checks your plan's page on nspower.ca **by itself**: right after setup, then every **7 days** (you can set 1–30 days). If the site can't be read, it tries again 6 hours later. Restarts don't reset the timer. You never have to press anything; **NSP Refresh Rates** is only there if you want an instant check, e.g. the day NSP announces new rates.

* A new rate is only accepted if the page looks right and the rate moved less than 40%. Otherwise the last good rate stays and **NSP Rate Source** shows the error.
* When NSP changes a rate you get a Home Assistant notification (can be turned off).
* Turn auto-update off to use exactly the rates you type in. The typed rates are also the fallback when the website can't be read.

## Tax

Nova Scotia HST is 14% (since April 1, 2025). Residential power bills get the **Your Energy Rebate** (9%, the provincial part of HST) credited automatically, so the effective tax is **5%**. Both numbers are editable in case the province changes them; untick *Include tax* to see pre-tax prices.

## Entities

| Entity | What it shows |
| :--- | :--- |
| `sensor.nsp_current_price` | Price now in CAD/kWh (with tax if enabled). Use this in the Energy dashboard. |
| `sensor.nsp_current_period` | `peak`, `mid_peak`, `off_peak`, `summer`, `critical_peak` or `flat`. Attribute `next_24h` lists the coming hours. |
| `sensor.nsp_next_price` / `sensor.nsp_next_period` | Price and period that start at the next change. |
| `sensor.nsp_next_rate_change` | When the price changes next (timestamp). |
| `binary_sensor.nsp_cheapest_rate_now` | On while you're in the plan's cheapest period. Handy for automations. |
| `sensor.nsp_rate_source` | Where the rates came from, last check, last error. |
| `sensor.nsp_tax_active` | Yes/No, plus HST/rebate/effective tax. |
| `button.nsp_refresh_rates` | Optional: check nspower.ca right now (auto-update only). |

Holidays treated as off-peak: New Year's Day, Heritage Day, Good Friday, Easter Monday, Victoria Day, Canada Day, Natal Day, Labour Day, Truth and Reconciliation Day, Thanksgiving, Remembrance Day, Christmas Day, Boxing Day.

### Critical Peak events

NSP announces events by text/email the day before. Make a helper (e.g. `input_boolean.nsp_critical_peak`), turn it on for the event, and pick it as **Critical peak event entity**. The price jumps to the event rate while it's on.

## Install

**HACS / Marketplace:** add `https://github.com/avrillica/nsp_energy` as a custom repository (Integration), download, restart.
**Manual:** download `nsp_energy_v2.zip` from the [latest release](https://github.com/avrillica/nsp_energy/releases/latest), unzip it into `custom_components/nsp_energy_v2` and restart.

Then **Settings → Devices & Services → Add Integration → NSP Energy Monitor**. To change plan, rates or tax later, press **Configure** on the integration card.

## Upgrading from 2.x

Your existing entry is migrated automatically to the Time-of-Day plan with auto-update on. Rates you had typed yourself are kept; the old built-in defaults are replaced with the May 2026 rates. Entity IDs stay the same.

Changes to know about:
* Tax is now 14% HST − 9% rebate = 5% (was a fixed 15%).
* Holidays are now off-peak.
* Times use your Home Assistant time zone (2.x used the system clock, which is often UTC in Docker).
* Price unit is now your HA currency per kWh (e.g. `CAD/kWh`) so the Energy dashboard accepts it. If HA asks to fix statistics for `sensor.nsp_current_price`, choose *update the unit*.
* `nsp_next_price` / `nsp_next_period` now mean "after the next change" instead of "one hour from now".

## Example automation

```yaml
automation:
  - alias: "Start dishwasher when power is cheapest"
    triggers:
      - trigger: state
        entity_id: binary_sensor.nsp_cheapest_rate_now
        to: "on"
    actions:
      - action: switch.turn_on
        target:
          entity_id: switch.dishwasher
```

## Tests

`python -m unittest discover tests` checks the schedules, holidays and website parsing.
