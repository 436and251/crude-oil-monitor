import json
import unittest
from datetime import date, datetime, timedelta
from collectors import context, markets, events, fundamentals, BJ
from test_agent import reader


class Trends(unittest.TestCase):
    def test_windows(self):
        rows = [(str(date(2026, 1, 2) + timedelta(weeks=i)), i + 1) for i in range(14)]
        d = context.weekly_stats("us_output", rows, "test")
        self.assertEqual(
            (d["change_13w"], d["rises_4w"], d["last4_mean"], d["prior4_mean"]), (13, 4, 12.5, 8.5)
        )
        bad = context.weekly_stats("us_output", rows[:-2] + rows[-1:], "test")
        self.assertTrue({"change_4w", "prior4_mean", "previous"}.isdisjoint(bad))

    def test_price_ignores_live_bar(self):
        rows = [
            dict(date=str(date(2026, 1, 1) + timedelta(days=i)), close=i + 100) for i in range(62)
        ]
        rows[-1]["close"] = 900
        t = markets.daily(json.dumps(rows))["trend"]
        self.assertEqual(t["60"]["pct"], 60)
        self.assertEqual(t["20"]["to"], rows[-2]["date"])
        rows[25]["close"] = "NaN"
        self.assertNotIn("60", markets.daily(json.dumps(rows))["trend"])

    def test_outlook_rollover(self):
        header = "Q1 Q2 Q3 Q4 " * 3 + "2025 2026 2027\nWorld Petroleum and Other Liquid Fuels\n"
        body = "Production (million barrels per day)\nWorld total ... " + "101 " * 15
        body += "\nConsumption (million barrels per day)\nWorld total ... " + "100 " * 15
        body += "\nChina ... " + "10 " * 15 + "\nanalysis for this report on December 3, 2026"
        results = fundamentals.consumption_table(header + body)["outlook"]
        self.assertEqual(results[1]["quarter"], "2027 Q1")
        self.assertEqual(results[0]["balance"], 100)
        self.assertNotIn(
            "outlook", fundamentals.consumption_table(header + body.replace("China", "Other"))
        )

    def test_same_week_and_calendar_days(self):
        ctx = {
            k: dict(date="2026-12-18", last4_mean=x, prior4_mean=x)
            for k, x in zip(("us_output", "us_imports", "us_exports"), (12, 7, 4))
        }
        monthly = {f"2026-{i:02}": 310 for i in range(5, 11)}
        d = dict(
            context=ctx,
            feeds=dict(stock=dict(date="2026-12-18")),
            monthly_history=dict(imports=monthly),
        )
        cutoff = datetime(2026, 12, 26, 8, tzinfo=BJ)
        result = reader.trends(d, cutoff)
        self.assertEqual(result["us_available_千桶每日"]["last4_mean"], 15)
        self.assertEqual(result["imports"]["last3"], round(930 / 92, 2))
        ctx["us_output"]["date"] = "2026-12-11"
        monthly["2026-04"] = monthly.pop("2026-08")
        self.assertEqual(reader.trends(d, cutoff), {})

    def test_closes(self):
        now = datetime(2026, 12, 26, 8, tzinfo=BJ)
        row = dict(
            id=1,
            display_time=now.timestamp() - 10,
            content_text="WTI 2月原油期货收跌1美元，报80.93美元/桶。布伦特2月原油期货收涨0.15美元，报90.80美元/桶。",
        )
        future = dict(row, display_time=now.timestamp() + 100)
        results = events.settlements(json.dumps({"data": {"items": [row, future]}}), now)
        self.assertEqual([r["usd"] for r in results], [80.93, 90.8])
