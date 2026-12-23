"""Additional public observations, with period and source kept separate."""

import csv
import json
import re
from datetime import datetime, timedelta
from .endpoints import BJ
from .markets import number, mirror, pair

URLS = {
    "contracts": "https://raw.githubusercontent.com/jasonhjohnson/strait-of-hormuz-data/main/data/oil.csv",
    "sc5": "https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20_SC0=/InnerFuturesNewService.getFewMinLine?symbol=SC0&type=5",
    "usd": "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DTWEXBGS",
    "funds": "https://publicreporting.cftc.gov/resource/72hh-3qpy.json?$limit=2&cftc_contract_market_code=067651&$order=report_date_as_yyyy_mm_dd%20DESC",
}
WEEKLY = {
    "gasoline": ("WGTSTUS1", "Ending Stocks of Total Gasoline"),
    "distillate": ("WDISTUS1", "Ending Stocks of Distillate Fuel Oil"),
    "utilization": ("WPULEUS3", "Utilization"),
}
for key, (code, _) in WEEKLY.items():
    URLS[key] = "https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?n=PET&s=" + code + "&f=W"


def parse(key, text, now):
    if key == "contracts":
        return {name: mirror(text, now, name) for name in ("brent", "wti")}
    if key == "sc5":
        data = json.loads(text[text.index("[") : text.rindex("]") + 1])
        bars = sorted(
            (r["d"], number(r["c"]), int(r["v"]))
            for r in data
            if now - timedelta(hours=16) <= datetime.fromisoformat(r["d"]).replace(tzinfo=BJ) <= now
        )
        if not bars:
            raise ValueError("no completed bars")
        return dict(
            stamp=bars[-1][0] + "+08:00",
            value=bars[-1][1],
            unit="元/桶",
            first=bars[0][:2],
            low_close=min(b[1] for b in bars),
            high_close=max(b[1] for b in bars),
            bars=len(bars),
        )
    if key == "funds":
        rows = json.loads(text)
        if len(rows) != 2 or any(
            r["cftc_contract_market_code"] != "067651"
            or r["contract_market_name"] != "WTI-PHYSICAL"
            for r in rows
        ):
            raise ValueError("wrong contract")

        def net(r):
            return int(r["m_money_positions_long_all"]) - int(r["m_money_positions_short_all"])

        a, b = rows
        if a["report_date_as_yyyy_mm_dd"] <= b["report_date_as_yyyy_mm_dd"]:
            raise ValueError("invalid periods")
        return dict(
            date=a["report_date_as_yyyy_mm_dd"][:10],
            value=net(a),
            previous=net(b),
            prior=b["report_date_as_yyyy_mm_dd"][:10],
            unit="WTI 管理基金期货净多头（手）",
        )
    if key == "usd":
        return pair(
            [
                (r["observation_date"], r["DTWEXBGS"])
                for r in csv.DictReader(text.splitlines())
                if r["DTWEXBGS"] not in ("", ".")
            ],
            "美联储广义美元指数",
        )
    title = re.search(r"<title>(.*?)</title>", text, re.I)
    if not title or WEEKLY[key][1].lower() not in title[1].lower():
        raise ValueError("weekly series mismatch")
    rows = []
    for block in text.split("<tr>"):
        year = re.search(r"(\d{4})-[A-Z][a-z]{2}</td>", block)
        if year:
            for day, value in re.findall(
                r"B5'>(\d\d/\d\d)&nbsp;</td>\s*<td class='B3'>([\d,.]+)", block
            ):
                rows.append((year[1] + "-" + day.replace("/", "-"), value.replace(",", "")))
    return pair(rows, title[1])


def extra(key, now, fetch):
    result = parse(key, fetch(URLS[key]).decode("utf-8-sig"), now)
    for item in result.values() if key == "contracts" else [result]:
        if "stamp" in item:
            age = now - datetime.fromisoformat(item["stamp"])
            item["stale"] = not timedelta() <= age <= timedelta(hours=12 if key == "sc5" else 6)
        else:
            age = (now.date() - datetime.fromisoformat(item["date"]).date()).days
            item["stale"] = not 0 <= age <= (7 if key == "usd" else 14)
    return result
