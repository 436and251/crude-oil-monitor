import json
import unittest
from datetime import datetime, timedelta

from collectors import BJ, context, events, fundamentals

NOW = datetime(2026, 12, 26, 8, tzinfo=BJ)


class Overnight(unittest.TestCase):
    def test_sc_fallback_and_weekend(self):
        def fetch(url):
            if "sina" in url:
                return b"null"
            return json.dumps(
                {
                    "data": {
                        "code": "scm",
                        "market": 142,
                        "klines": [
                            "2026-12-25 15:00,1,550",
                            "2026-12-25 23:55,1,570",
                            "2026-12-26 00:00,1,11418042",
                            "2026-12-26 00:05,1,573",
                            "2026-12-28 00:00,1,500",
                        ],
                    }
                }
            ).encode()

        result = context.extra("sc5", NOW, fetch)
        self.assertEqual((result["bars"], result["value"], result["gaps"]), (2, 573, 1))
        self.assertTrue(result["backup"])
        self.assertFalse(result["stale"])
        self.assertTrue(context.extra("sc5", NOW + timedelta(days=1), fetch)["stale"])

    def test_cot_release_columns(self):
        row = "WTI-PHYSICAL - NEW YORK MERCANTILE EXCHANGE,261221,2026-12-21,067651,NYME,01,067,100,1,2,3,4,5,35,20,8"
        result = context.extra(
            "funds", NOW, lambda url: row.encode() if "f_disagg" in url else b"[]"
        )
        self.assertEqual(result["value"], 15)
        self.assertNotIn("previous", result)
        self.assertEqual(result["source"], "funds_release")

    def test_funds_periods(self):
        rows = [
            {
                "contract_market_name": "WTI-PHYSICAL",
                "cftc_contract_market_code": "067651",
                "open_interest_all": 100 + i,
                "m_money_positions_long_all": 40 - i,
                "m_money_positions_short_all": 20 + i,
                "report_date_as_yyyy_mm_dd": str(
                    NOW.date() - timedelta(days=5 + i * 7)
                ),
            }
            for i in range(14)
        ]
        result = context.parse("funds", json.dumps(rows), NOW)
        self.assertEqual(result["reports_13"]["net_change"], 26)
        self.assertEqual(result["long_change"] - result["short_change"], 2)
        rows[0]["futonly_or_combined"] = "Combined"
        with self.assertRaises(ValueError):
            context.parse("funds", json.dumps(rows), NOW)

    def test_strait_gaps(self):
        header = "date,portname,n_tanker,n_total"
        rows = [f"2026-12-{i:02},Malacca Strait,2,3" for i in range(1, 15)]

        def parse(lines):
            return fundamentals.transits(
                chr(10).join(
                    [
                        header,
                        *lines,
                        "2026-12-27,Malacca Strait,5,6",
                        "2026-12-15,Suez Canal,2,3",
                    ]
                ),
                "port_csv",
                "malacca",
                NOW.date(),
            )

        self.assertEqual(parse(rows)["tankers_7d"], 14)
        self.assertNotIn("prior_7d", parse(rows[1:]))

    def test_shipping_link_window(self):
        xml = "<rss><channel><item><title>Tanker</title><pubDate>Fri, 25 Dec 2026 18:00:00 +0000</pubDate><link>https://gcaptain.com/a/</link></item></channel></rss>"
        self.assertEqual(len(events.leads(xml, "gcaptain", NOW)), 1)
        self.assertFalse(events.leads(xml, "gcaptain", NOW + timedelta(days=1)))
        self.assertFalse(
            events.leads(xml.replace(".com/", ".com.example/"), "gcaptain", NOW)
        )
