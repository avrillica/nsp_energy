"""Unit tests for schedule + website parsing. Run: python -m unittest discover tests

The integration package imports Home Assistant, so these tests load only the
pure modules (const, schedule, parser) under a stub package.
"""
import importlib.util
import pathlib
import sys
import types
import unittest
from datetime import date, datetime

PKG = pathlib.Path(__file__).resolve().parents[1] / "custom_components" / "nsp_energy_v2"
stub = types.ModuleType("nsp"); stub.__path__ = [str(PKG)]
sys.modules["nsp"] = stub
for name in ("const", "schedule", "parser"):
    spec = importlib.util.spec_from_file_location(f"nsp.{name}", PKG / f"{name}.py")
    mod = importlib.util.module_from_spec(spec); sys.modules[f"nsp.{name}"] = mod
    spec.loader.exec_module(mod)
from nsp import parser, schedule  # noqa: E402
from nsp.const import DEFAULT_RATES, PLAN_PERIODS  # noqa: E402

TOD_HTML = """<html><script>var x='99.999 ¢/kWh';</script><h3>Winter Weekdays (December to February)</h3>
<ul><li>7:00am to 12:00pm (On-Peak): 25.188&nbsp;&cent;/kWh</li>
<li>12:00pm to 04:00pm (Mid-Peak): 20.263 ¢/kWh</li><li>04:00pm to 11:00pm (On-Peak): 25.188 ¢/kWh</li>
<li>11:00pm to 07:00am (Off-Peak): 12.436 ¢/kWh</li></ul>
<p>The standard residential energy charge is 19.128 ¢/kWh year-round.</p></html>"""
STD_HTML = "<p>Energy Charge</p><p>19.128 cents per kWh</p><p>Base charge $20.08 per month</p>"
TOU_HTML = ("<p>Peak 37.321 ¢/kWh</p><p>Off-peak 19.128 ¢/kWh</p>"
            "<p>April to October 24/7 13.213 ¢/kWh</p><p>again 19.128 ¢/kWh</p>")
CPP_HTML = "<p>Off-Peak: 16.215 ¢/kWh</p><p>Critical Peak Event: 182.871 ¢/kWh</p>"


class Holidays(unittest.TestCase):
    def test_2026(self):
        h = schedule.ns_holidays(2026)
        for d in [date(2026, 1, 1), date(2026, 2, 16), date(2026, 4, 3), date(2026, 4, 6),
                  date(2026, 5, 18), date(2026, 7, 1), date(2026, 8, 3), date(2026, 9, 7),
                  date(2026, 9, 30), date(2026, 10, 12), date(2026, 11, 11),
                  date(2026, 12, 25), date(2026, 12, 26)]:
            self.assertIn(d, h, d)
        self.assertEqual(len(h), 13)

    def test_victoria_day_when_may25_is_monday(self):
        self.assertIn(date(2026 + 1, 5, 24), schedule.ns_holidays(2027))  # May 25 2027 is Tue
        self.assertIn(date(2020, 5, 18), schedule.ns_holidays(2020))      # May 25 2020 is Mon


class Periods(unittest.TestCase):
    def p(self, plan, *args, **kw):
        return schedule.period_at(plan, datetime(*args), **kw)

    def test_tod(self):
        self.assertEqual(self.p("tod", 2026, 12, 17, 8), "peak")       # Thu winter morning
        self.assertEqual(self.p("tod", 2026, 12, 17, 13), "mid_peak")
        self.assertEqual(self.p("tod", 2026, 12, 17, 18), "peak")
        self.assertEqual(self.p("tod", 2026, 12, 17, 23), "off_peak")
        self.assertEqual(self.p("tod", 2026, 12, 19, 18), "off_peak")  # Saturday
        self.assertEqual(self.p("tod", 2026, 12, 25, 18), "off_peak")  # Christmas (Fri)
        self.assertEqual(self.p("tod", 2026, 7, 8, 12), "mid_peak")
        self.assertEqual(self.p("tod", 2026, 8, 3, 12), "off_peak")    # Natal Day

    def test_tou(self):
        self.assertEqual(self.p("tou", 2026, 12, 17, 8), "peak")
        self.assertEqual(self.p("tou", 2026, 12, 17, 12), "off_peak")
        self.assertEqual(self.p("tou", 2026, 12, 17, 20), "peak")
        self.assertEqual(self.p("tou", 2026, 12, 17, 21), "off_peak")
        self.assertEqual(self.p("tou", 2026, 3, 31, 8), "peak")
        self.assertEqual(self.p("tou", 2026, 4, 1, 8), "summer")

    def test_cpp_and_flat(self):
        self.assertEqual(self.p("cpp", 2026, 12, 17, 18, cpp_event=True), "critical_peak")
        self.assertEqual(self.p("cpp", 2026, 12, 17, 18), "off_peak")
        self.assertEqual(self.p("cpp", 2026, 7, 7, 18, cpp_event=True), "summer")
        self.assertEqual(self.p("standard", 2026, 12, 17, 18), "flat")

    def test_every_period_has_a_default_rate(self):
        for plan, periods in PLAN_PERIODS.items():
            self.assertEqual(set(periods), set(DEFAULT_RATES[plan]), plan)

    def test_next_change(self):
        t = datetime(2026, 12, 17, 13, 20)
        self.assertEqual(schedule.next_change("tod", t), datetime(2026, 12, 17, 16))
        t = datetime(2026, 12, 18, 23, 30)  # Fri night -> weekend + Mon is normal
        self.assertEqual(schedule.next_change("tod", t), datetime(2026, 12, 21, 7))
        self.assertIsNone(schedule.next_change("standard", t))
        self.assertEqual(schedule.next_change("tou", datetime(2026, 10, 31, 12)),
                         datetime(2026, 11, 1, 0))  # summer -> winter off-peak


class Parsing(unittest.TestCase):
    def t(self, raw):
        return parser.page_text(raw)

    def test_tod(self):
        self.assertEqual(parser.parse_tod(self.t(TOD_HTML)),
                         {"peak": 0.25188, "mid_peak": 0.20263, "off_peak": 0.12436})

    def test_standard(self):
        self.assertEqual(parser.parse_standard(self.t(STD_HTML)), {"flat": 0.19128})

    def test_tou(self):
        self.assertEqual(parser.parse_tou(self.t(TOU_HTML)),
                         {"peak": 0.37321, "off_peak": 0.19128, "summer": 0.13213})

    def test_cpp(self):
        self.assertEqual(parser.parse_cpp(self.t(CPP_HTML)),
                         {"critical_peak": 1.82871, "off_peak": 0.16215})

    def test_bad_pages_raise(self):
        with self.assertRaises(parser.ParseError):
            parser.parse_tod(self.t("<p>Site maintenance</p>"))
        with self.assertRaises(parser.ParseError):
            parser.parse_tou(self.t("<p>1.000 ¢/kWh 2.000 ¢/kWh</p>"))

    def test_sanity(self):
        last = {"peak": 0.25}
        parser.sanity_check({"peak": 0.26}, last, 0.4)
        with self.assertRaises(parser.ParseError):
            parser.sanity_check({"peak": 0.50}, last, 0.4)
        with self.assertRaises(parser.ParseError):
            parser.sanity_check({"peak": 25.0}, None, 0.4)


class CustomTimeOfDay(unittest.TestCase):
    def test_parse_hours(self):
        self.assertEqual(schedule.parse_hours("7-12, 16-23"),
                         frozenset(list(range(7, 12)) + list(range(16, 23))))
        self.assertEqual(schedule.parse_hours("22-6"), frozenset([22, 23, 0, 1, 2, 3, 4, 5]))
        self.assertEqual(schedule.parse_hours(""), frozenset())
        self.assertEqual(schedule.parse_hours("0-24"), frozenset(range(24)))
        for bad in ("7", "7-7", "25-3", "a-b"):
            with self.assertRaises(ValueError):
                schedule.parse_hours(bad)

    def test_overlap_rejected(self):
        with self.assertRaises(ValueError):
            schedule.custom_schedule({"winter_months": ["12"], "winter_peak": "7-13",
                                      "winter_mid": "12-16", "other_peak": "",
                                      "other_mid": "", "offdays_offpeak": True})

    def test_lunenburg_style(self):
        # Lunenburg TOD: winter 7am-1pm & 4-10pm high, 1-4pm mid, 10pm-7am low.
        c = schedule.custom_schedule({"winter_months": ["12", "1", "2"],
                                      "winter_peak": "7-13, 16-22", "winter_mid": "13-16",
                                      "other_peak": "", "other_mid": "7-22",
                                      "offdays_offpeak": True})
        p = lambda *a: schedule.period_at("custom_tod", datetime(*a), False, c)
        self.assertEqual(p(2026, 12, 17, 12), "peak")
        self.assertEqual(p(2026, 12, 17, 13), "mid_peak")
        self.assertEqual(p(2026, 12, 17, 22), "off_peak")
        self.assertEqual(p(2026, 12, 19, 12), "off_peak")   # Saturday
        self.assertEqual(p(2026, 7, 8, 12), "mid_peak")
        self.assertEqual(schedule.next_change("custom_tod", datetime(2026, 12, 17, 12, 30), False, c),
                         datetime(2026, 12, 17, 13))

    def test_matches_nsp_tod_by_default(self):
        c = schedule.custom_schedule({"winter_months": ["12", "1", "2"],
                                      "winter_peak": "7-12, 16-23", "winter_mid": "12-16",
                                      "other_peak": "", "other_mid": "7-23",
                                      "offdays_offpeak": True})
        t = datetime(2026, 1, 1)
        for h in range(24 * 365):
            when = t.replace() + __import__("datetime").timedelta(hours=h)
            self.assertEqual(schedule.period_at("custom_tod", when, False, c),
                             schedule.period_at("tod", when), when)


if __name__ == "__main__":
    unittest.main()
