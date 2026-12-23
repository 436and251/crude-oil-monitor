import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from collectors import BJ, collect, fundamentals, markets, select
from monitor import archive, compose, read, render, save

NOW = datetime(2026, 12, 22, 7, 30, tzinfo=BJ)


def fake(url):
    if "GlobalFutures" in url:
        return b"<html>challenge</html>"
    if url.endswith("/oil.csv"):
        return b"timestamp_iso,brent_usd,wti_usd,brent_symbol,wti_symbol\n2026-12-21T23:00:00Z,60,55,B1,W1"
    if "arcgis" in url:
        return b'{"error":{"code":429}}'
    if "transits.csv" in url:
        return b"date,n_total,n_tanker\n2026-12-13,9,1"
    if "eurofxref" in url:
        return b'<root time="2026-12-21"><r currency="USD" rate="2"/><r currency="CNY" rate="14"/></root>'
    if "wti-daily" in url:
        return b"Date,Price\n2026-12-17,45\n2026-12-18,44"
    if "home.treasury" in url:
        return b'{"items":[{"date":"2026-12-18","title":"Iran sanctions","url":"/x/"}]}'
    raise ValueError("HTTP 403")


def empty():
    return {"news": [], "urls": {}, "stock": [], "brent": [], "wti": [], "time": NOW.isoformat()}


class Failover(unittest.TestCase):
    def test_independent(self):
        d = collect(empty(), NOW, [], fake)
        r = d["feeds"]
        self.assertEqual(r["br"]["value"], 60)
        self.assertEqual(r["cl"]["contract"], "W1")
        self.assertEqual(r["wti"]["value"], 44)
        self.assertNotIn("sc", r)
        self.assertNotIn("brent", r)
        self.assertEqual(r["fx"]["value"], 7)
        self.assertEqual(r["notices"]["source"], "usnews")
        self.assertEqual(d["failures"]["hormuz"], "API 429")
        self.assertTrue(r["shipping"]["stale"])
        report = render(d, "test")
        self.assertIn("已过期", report)
        self.assertNotIn("共记录 9", report)
        self.assertIn("数据缺失", report)

    def test_stale_future_primary(self):
        for day in ["2026-12-01", "2026-12-23"]:
            result = select("fx", [("cfets", {"date": day}), ("ecb", {"date": "2026-12-21"})], NOW)
            self.assertTrue(result["backup"])
            self.assertEqual(result["source"], "ecb")

    def test_cache_expiry(self):
        item = {"date": "2026-12-19", "source": "sc"}
        old = [{"time": NOW.isoformat(), "feeds": {"sc": item}}]
        self.assertIn("cached", select("sc", [], NOW, old))
        self.assertIsNone(select("sc", [], NOW + timedelta(days=3), old))

    def test_missing_is_not_zero(self):
        self.assertFalse(
            fundamentals.jodi(
                "REF_AREA,TIME_PERIOD,ENERGY_PRODUCT,FLOW_BREAKDOWN,UNIT_MEASURE,OBS_VALUE,ASSESSMENT_CODE\nCN,2026-10,CRUDEOIL,TOTIMPSB,KTONS,-,3"
            )
        )
        for v in ["NaN", "inf", "0", "-2"]:
            with self.assertRaises(ValueError):
                markets.number(v)

    def test_prior_evening_can_rescue(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            d = collect(empty(), NOW, [], fake)
            d["time"] = "2026-12-21T23:45:00+08:00"
            d["leads"] = [["原油", "2026-12-22T08:01:00+08:00", "https://test.invalid", "wall"]]
            save(root / "observations/2026-12-21/234500.json", d)
            self.assertTrue(archive(root, NOW + timedelta(minutes=30)))
            self.assertEqual(read(root / "latest.json")["leads"], [])
            self.assertEqual(read(root / "latest.json")["time"], d["time"])

    def test_no_false_source_changes(self):
        calls = []

        def source(url):
            calls.append(url)
            if "CcprHisNew" in url:
                return b'{"data":{"searchlist":["USD/CNY"]},"records":[{"date":"2026-12-21","values":["7"]}]}'
            if "eurofxref" in url or "frankfurter" in url:
                self.fail("unnecessary backup")
            return fake(url)

        result = collect(empty(), NOW, [], source)
        self.assertEqual(result["feeds"]["fx"]["source"], "cfets")
        self.assertFalse(result["feeds"]["fx"]["backup"])
        self.assertFalse(any("frankfurter" in s or "eurofxref" in s for s in calls))

    def test_overnight_comparison(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "observations/2026-12-22"
            data = collect(empty(), NOW, [], fake)
            data["time"] = "2026-12-22T07:30:00+08:00"
            save(folder / "last.json", data)
            data["time"] = "2026-12-22T02:00:00+08:00"
            data["feeds"]["cl"]["contract"] = "W0"
            for k in ["cl", "br"]:
                data["feeds"][k].update(stamp="2026-12-22T01:00:00+08:00", value=50)
            save(folder / "first.json", data)
            report = compose(root, NOW + timedelta(minutes=30))
            self.assertEqual(report["night_moves"]["br"]["pct"], 20)
            self.assertNotIn("cl", report["night_moves"])

    def test_missing_currency_and_stale_traffic(self):
        data = collect(empty(), NOW, [], lambda url: b"<html>unavailable</html>")
        self.assertEqual(data["feeds"], {})
        self.assertIn("数据缺失", render(data, "test"))

    def test_wrong_fx_pair(self):
        with self.assertRaises(ValueError):
            markets.currency('{"base":"EUR","date":"2026-12-21","rates":{"CNY":7}}', "fx")


class Recovery(unittest.TestCase):
    def test_portwatch(self):
        from collectors.endpoints import endpoints

        self.assertIn("n_tanker,n_total", endpoints(NOW)["hormuz"])
        row = '{"features":[{"attributes":{"portname":"Strait of Hormuz","date":"2026-12-20","n_tanker":0,"n_total":3}}]}'
        self.assertEqual(fundamentals.transits(row, "hormuz")["total"], 3)
        csv = "date,portname,n_tanker,n_total\n2026/12/22,Suez Canal,1,2\n2026/12/20,Strait of Hormuz,0,3"

        def fetch(url):
            return csv.encode() if "hub.arcgis" in url else fake(url)

        s = collect(empty(), NOW, [], fetch)["feeds"]["shipping"]
        self.assertEqual((s["source"], s["date"], s["tankers"]), ("port_csv", "2026-12-20", 0))
        self.assertTrue(s["backup"])

    def test_imports(self):
        body = "2026年12月08日 新华财经 海关总署数据显示，中国11月原油进口5030.6万吨"
        self.assertEqual(fundamentals.imports_release(body)["month"], "2026-11")
        with self.assertRaises(ValueError):
            fundamentals.imports_release(body.replace("11月", "1-11月"))

        def fetch(url):
            if "eastmoney" in url:
                return body.encode()
            if "jodidata" in url:
                return b"REF_AREA,TIME_PERIOD,ENERGY_PRODUCT,FLOW_BREAKDOWN,UNIT_MEASURE,OBS_VALUE,ASSESSMENT_CODE\nCN,2026-12,CRUDEOIL,TOTIMPSB,KTONS,50000,1"
            return fake(url)

        self.assertEqual(collect(empty(), NOW, [], fetch)["feeds"]["imports"]["source"], "jodicsv")

    def test_consumption(self):
        text = (
            "Q1 Q2 Q3 Q4 " * 3
            + "2025 2026 2027\nWorld Petroleum and Other Liquid Fuels\nConsumption (million barrels per day) (c)\nWorld total ... 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15\nanalysis for this report on December 3, 2026"
        )
        r = fundamentals.consumption_table(text)
        self.assertEqual((r["quarter"], r["value"], r["year_ago"]), ("2026 Q4", 800, 400))
        with self.assertRaises(ValueError):
            fundamentals.consumption_table(text.replace(" 14 15", " 14"))

    def test_issue_boundary(self):
        url = "https://www.iea.org/reports/oil-market-report-december-2026"
        day = datetime(2026, 12, 24, 7, tzinfo=BJ)
        from unittest.mock import patch
        import json

        record = dict(
            issue="2026-12",
            source=url,
            quarter="2026 Q4",
            value=10,
            published="2026-12-12T08:00:00+08:00",
            verified="2026-12-23T23:00:00+08:00",
            metric="global_oil_demand_yoy_decline_10k_bpd",
        )
        with patch.object(Path, "read_text", return_value=json.dumps(record)):
            self.assertEqual(fundamentals.verified_iea(url, day)["value"], 10)
            self.assertIsNone(fundamentals.verified_iea(url, NOW))
            self.assertIsNone(fundamentals.verified_iea(url, day + timedelta(days=10)))
            self.assertIsNone(fundamentals.verified_iea(url + "x", day))
