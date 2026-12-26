"""Typed observations. A daily bar is not a settlement or a live quote."""

import csv
import json
import math
import re
from datetime import date, datetime, timedelta
from xml.etree import ElementTree

from .endpoints import BJ


def number(x):
    v = float(x)
    if not math.isfinite(v) or v <= 0:
        raise ValueError("invalid price")
    return v


def observation(day, **values):
    return dict(date=date.fromisoformat(day).isoformat(), **values)


def pair(rows, kind):
    (a, x), (b, y) = rows[-2:]
    if date.fromisoformat(a) >= date.fromisoformat(b):
        raise ValueError("unordered dates")
    return observation(b, kind=kind, value=number(y), previous=number(x), prior=a)


def daily(text, domestic=False):
    # Parse the JSON array only. Never evaluate JSONP.
    rows = json.loads(text[text.index("[") : text.rindex("]") + 1])
    d, v = ("d", "c") if domestic else ("date", "close")
    out = pair([(r[d], r[v]) for r in rows[-2:]], "连续期货日线")
    # A new, partly traded bar should not drive a multi-month trend.
    bars = rows[-62:-1]
    for n in (5, 20, 60):
        if len(bars) < n + 1:
            continue
        try:
            series = [(date.fromisoformat(r[d]), number(r[v])) for r in bars[-n - 1 :]]
        except (ValueError, TypeError, KeyError):
            continue
        if any(not 0 < (b[0] - a[0]).days <= 12 for a, b in zip(series, series[1:])):
            continue
        out.setdefault("trend", {})[str(n)] = {
            "from": str(series[0][0]),
            "to": out["prior"],
            "pct": round(100 * (series[-1][1] / series[0][1] - 1), 2),
            "mean": round(sum(p for _, p in series[1:]) / n, 2),
        }
    return out


def mirror(text, now, name):
    price, symbol = name + "_usd", name + "_symbol"
    points = []
    for r in csv.DictReader(text.splitlines()):
        t = datetime.fromisoformat(r["timestamp_iso"]).astimezone(BJ)
        if t <= now and r[price] and re.fullmatch(r"[A-Z0-9.]{2,24}", r[symbol]):
            points.append((t, r[symbol], number(r[price])))
    t, contract, value = max(points)
    out = observation(
        str(t.date()),
        kind="合约快照",
        contract=contract,
        value=value,
        stamp=t.isoformat(timespec="minutes"),
    )
    prior = [p for p in points if p[1] == contract and p[0].date() == t.date() - timedelta(days=1)]
    if prior:
        a, _, x = max(prior)
        out.update(previous=x, prior=str(a.date()))
    return out


def currency(text, key):
    if key == "ecb":
        root = ElementTree.fromstring(text)
        rates = {x.get("currency"): number(x.get("rate")) for x in root.iter() if x.get("rate")}
        return observation(
            next(x.get("time") for x in root.iter() if x.get("time")),
            kind="欧洲央行参考汇率折算",
            value=rates["CNY"] / rates["USD"],
        )
    d = json.loads(text)
    if key == "cfets" and d["data"]["searchlist"] == ["USD/CNY"]:
        row = d["records"][0]
        return observation(row["date"], kind="人民币中间价", value=number(row["values"][0]))
    if key == "fx" and d["base"] == "USD":
        return observation(d["date"], kind="Frankfurter 参考汇率", value=number(d["rates"]["CNY"]))
    raise ValueError("currency mismatch")


def spot_csv(text):
    return pair(
        [(r["Date"], r["Price"]) for r in csv.DictReader(text.splitlines()) if r.get("Price")],
        "历史现货",
    )


def stock_html(text):
    rows = []
    if "excluding SPR" not in text:
        raise ValueError("stock scope")
    for block in text.split("<tr>"):
        year = re.search(r"(\d{4})-[A-Z][a-z]{2}</td>", block)
        if year:
            for day, value in re.findall(
                r"B5'>(\d\d/\d\d)&nbsp;</td>\s*<td class='B3'>([\d,]+)", block
            ):
                rows.append((year[1] + "-" + day.replace("/", "-"), int(value.replace(",", ""))))
    return pair(rows, "商业原油库存")
