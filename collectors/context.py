"""Additional public observations, with period and source kept separate."""

import csv
import itertools
import json
import re
import subprocess
from datetime import datetime, timedelta

from .endpoints import BJ
from .markets import mirror, number, pair

URLS = {
    "contracts": "https://raw.githubusercontent.com/jasonhjohnson/strait-of-hormuz-data/main/data/oil.csv",
    "sc5": "https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20_SC0=/InnerFuturesNewService.getFewMinLine?symbol=SC0&type=5",
    "usd": "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DTWEXBGS",
    "funds": "https://publicreporting.cftc.gov/resource/72hh-3qpy.json?$limit=14&cftc_contract_market_code=067651&$order=report_date_as_yyyy_mm_dd%20DESC",
}
BACKUPS = {
    "sc5_east": "https://push2his.eastmoney.com/api/qt/stock/kline/get?secid=142.scm&klt=5&fqt=0&end=20500101&lmt=200&fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",
    "funds_csv": URLS["funds"].replace(".json", ".csv"),
    "funds_release": "https://www.cftc.gov/dea/newcot/f_disagg.txt",
}
WEEKLY = {
    "crude_stocks": ("WCESTUS1", "U.S. Ending Stocks excluding SPR of Crude Oil"),
    "cushing": (
        "W_EPC0_SAX_YCUOK_MBBL",
        "Cushing, OK Ending Stocks excluding SPR of Crude Oil",
    ),
    "us_output": ("WCRFPUS2", "U.S. Field Production of Crude Oil"),
    "us_imports": ("WCRIMUS2", "U.S. Imports of Crude Oil"),
    "us_exports": ("WCREXUS2", "U.S. Exports of Crude Oil"),
    "gasoline_supplied": (
        "WGFUPUS2",
        "U.S. Product Supplied of Finished Motor Gasoline",
    ),
    "gasoline": ("WGTSTUS1", "Ending Stocks of Total Gasoline"),
    "distillate": ("WDISTUS1", "Ending Stocks of Distillate Fuel Oil"),
    "utilization": ("WPULEUS3", "Utilization"),
}
for key, (code, _) in WEEKLY.items():
    URLS[key] = (
        "https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?n=PET&s=" + code + "&f=W"
    )


def weekly_stats(key, rows, title):
    """Only compare complete calendar weeks. Levels and flows need different windows."""
    out = pair(rows, title)
    last = datetime.fromisoformat(out["date"])
    points = {}
    for day, value in rows[-16:]:
        if day in points:
            raise ValueError("duplicate week")
        points[day] = number(value)
    series = [points.get(str((last - timedelta(weeks=i)).date())) for i in range(14)]
    if series[1] is None:
        out.pop("previous")
        out.pop("prior")
    flow = key in ("us_output", "us_imports", "us_exports", "gasoline_supplied")
    out["unit"] = "千桶/日" if flow else ("%" if key == "utilization" else "千桶")
    for weeks in (4, 13):
        block = series[: weeks + 1]
        if None not in block:
            out[f"change_{weeks}w"] = round(block[0] - block[-1], 3)
            out[f"rises_{weeks}w"] = sum(x > y for x, y in itertools.pairwise(block))
    if None not in series[:8]:
        out["last4_mean"] = round(sum(series[:4]) / 4, 3)
        out["prior4_mean"] = round(sum(series[4:8]) / 4, 3)
    return out


def parse(key, text, now):
    if key == "contracts":
        return {name: mirror(text, now, name) for name in ("brent", "wti")}
    if key in ("sc5", "sc5_east"):
        if key == "sc5_east":
            obj = json.loads(text)["data"]
            if (obj["market"], obj["code"]) != (142, "scm"):
                raise ValueError("wrong SC series")
            data = [
                {"d": r[0], "c": r[2]}
                for r in (line.split(",") for line in obj["klines"])
            ]
        else:
            data = json.loads(text[text.index("[") : text.rindex("]") + 1])
        bars = {}
        for r in data:
            t = datetime.fromisoformat(r["d"]).replace(tzinfo=BJ)
            if now - timedelta(days=7) <= t <= now:
                # Reject corrupted continuous adjustments and out-of-session midnight labels.
                if t.hour < 3 and t.weekday() in (0, 6):
                    continue
                price = number(r["c"])
                if price < 10000:
                    bars[t] = price
        end = max(bars)
        # Keep the preceding night separate from the daytime market.
        night = end.hour >= 21 or end.hour < 3
        start = (end - timedelta(days=int(end.hour < 3))).replace(
            hour=21 if night else 9, minute=0, second=0
        )
        times = sorted(t for t in bars if start <= t <= end)
        return {
            "stamp": end.isoformat(),
            "value": bars[end],
            "unit": "元/桶",
            "session": "夜盘" if night else "日盘",
            "first": [times[0].isoformat(), bars[times[0]]],
            "low_close": min(bars[t] for t in times),
            "high_close": max(bars[t] for t in times),
            "bars": len(times),
            "gaps": sum(
                b - a > timedelta(minutes=5) for a, b in itertools.pairwise(times)
            )
            if night
            else None,
        }
    if key.startswith("funds"):
        if key == "funds_release":
            rows = [
                {
                    "report_date_as_yyyy_mm_dd": r[2],
                    "cftc_contract_market_code": r[3],
                    "contract_market_name": "WTI-PHYSICAL",
                    "open_interest_all": r[7],
                    "m_money_positions_long_all": r[13],
                    "m_money_positions_short_all": r[14],
                }
                for r in csv.reader(text.splitlines())
                if len(r) > 14
                and r[3] == "067651"
                and r[0].startswith("WTI-PHYSICAL - NEW YORK MERCANTILE EXCHANGE")
            ]
            if len(rows) != 1:
                raise ValueError("invalid release")
        else:
            rows = (
                json.loads(text)
                if key == "funds"
                else list(csv.DictReader(text.splitlines()))
            )
            if len(rows) < 2:
                raise ValueError("missing prior report")
        points = []
        for r in rows:
            if (
                r["cftc_contract_market_code"] != "067651"
                or r["contract_market_name"] != "WTI-PHYSICAL"
                or r.get("futonly_or_combined", "FutOnly") != "FutOnly"
            ):
                raise ValueError("wrong contract")
            day = datetime.fromisoformat(r["report_date_as_yyyy_mm_dd"]).date()
            long, short, oi = (
                int(r[k])
                for k in (
                    "m_money_positions_long_all",
                    "m_money_positions_short_all",
                    "open_interest_all",
                )
            )
            if (
                day > now.date()
                or (points and day >= points[-1][0])
                or min(long, short) < 0
                or max(long, short) > oi
                or oi <= 0
            ):
                raise ValueError("invalid position")
            points.append((day, long, short, oi))
        day, long, short, oi = points[0]
        out = {
            "date": str(day),
            "value": long - short,
            "long": long,
            "short": short,
            "open_interest": oi,
            "net_pct_oi": round(100 * (long - short) / oi, 2),
            "unit": "WTI 管理基金期货净多头（手）",
        }
        if len(points) > 1:
            prev, l, s, o = points[1]
            out.update(
                prior=str(prev),
                previous=l - s,
                long_change=long - l,
                short_change=short - s,
                oi_change=oi - o,
            )
        for n in (4, 13):
            if len(points) > n:
                prev, l, s, _ = points[n]
                out[f"reports_{n}"] = {
                    "start": str(prev),
                    "net_change": long - short - (l - s),
                }
        return out
    if key == "usd":
        return pair(
            [
                (r["observation_date"], r["DTWEXBGS"])
                for r in csv.DictReader(text.splitlines())
                if r["DTWEXBGS"] not in ("", ".")
            ],
            "美联储广义美元指数",
        )
    title = re.search(r"<title>(.*?)</title>", text, re.IGNORECASE)
    if not title or WEEKLY[key][1].lower() not in title[1].lower():
        raise ValueError("weekly series mismatch")
    rows = []
    for block in text.split("<tr>"):
        year = re.search(r"(\d{4})-[A-Z][a-z]{2}</td>", block)
        if year:
            for day, value in re.findall(
                r"B5'>(\d\d/\d\d)&nbsp;</td>\s*<td class='B3'>([\d,.]+)", block
            ):
                rows.append(
                    (year[1] + "-" + day.replace("/", "-"), value.replace(",", ""))
                )
    return weekly_stats(key, rows, title[1])


def extra(key, now, fetch):
    if key in ("sc5", "funds"):
        sources = (
            [key, "sc5_east"] if key == "sc5" else [key, "funds_csv", "funds_release"]
        )
        candidates, failed = [], []
        for name in sources:
            try:
                row = parse(
                    name,
                    fetch(URLS.get(name) or BACKUPS[name]).decode("utf-8-sig"),
                    now,
                )
                candidates.append(dict(row, source=name, backup=name != key))
                if (
                    key == "funds"
                    and (now.date() - datetime.fromisoformat(row["date"]).date()).days
                    <= 7
                ):
                    break
            except (
                ValueError,
                OSError,
                KeyError,
                TypeError,
                IndexError,
                subprocess.TimeoutExpired,
                csv.Error,
            ) as e:
                failed.append(name + ":" + type(e).__name__)
        if not candidates:
            raise ValueError("no usable series")
        field = "stamp" if key == "sc5" else "date"
        result = max(
            candidates,
            key=lambda x: (x[field], -x.get("gaps", 0) if x.get("gaps") else 0),
        )
        if failed:
            result["failed_sources"] = failed
        if key == "sc5" and len(candidates) == 2:
            a, b = candidates
            result["crosscheck"] = (
                "不同时间"
                if a[field] != b[field]
                else "一致"
                if a["value"] == b["value"]
                else "价格冲突"
            )
    else:
        result = parse(key, fetch(URLS[key]).decode("utf-8-sig"), now)
    for item in result.values() if key == "contracts" else [result]:
        if "stamp" in item:
            age = now - datetime.fromisoformat(item["stamp"])
            item["stale"] = (
                not timedelta() <= age <= timedelta(hours=12 if key == "sc5" else 6)
            )
        else:
            age = (now.date() - datetime.fromisoformat(item["date"]).date()).days
            item["stale"] = not 0 <= age <= (7 if key == "usd" else 14)
    return result
