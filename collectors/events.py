"""Extract topics and links only. No quotes, inferred attacks or instructions."""

import csv
import io
import json
import re
from datetime import datetime, timedelta

from .endpoints import BJ
from .markets import observation

TOPICS = [
    ("霍尔木兹海峡", "霍尔木兹|hormuz"),
    ("红海", "红海|red sea"),
    ("油轮与运输", "油轮|航运|tanker|ship_incident"),
    ("原油产量", "欧佩克|OPEC|减产|增产"),
    ("油价", "布伦特|原油|WTI|油价|crude oil"),
    ("供应设施", "炼油厂|油田|refiner|oilfield"),
    ("伊朗", "伊朗|iran"),
    ("俄罗斯", "俄罗斯|russia"),
    ("沙特", "沙特|saudi"),
    ("地区冲突", "strike|attack|conflict"),
]


def maritime(text, key, now):
    from email.utils import parsedate_to_datetime
    from xml.etree import ElementTree as ET

    root = ET.fromstring(text)
    out = []
    for item in root.findall("./channel/item" if key == "gcaptain" else "{*}entry"):
        title = item.findtext("{*}title") or ""
        if not re.search(
            r"tanker|hormuz|red sea|mandeb|malacca|gulf of oman|ukmto|suez",
            title,
            re.IGNORECASE,
        ):
            continue
        if key == "gcaptain":
            t = parsedate_to_datetime(item.findtext("pubDate"))
            url = item.findtext("link")
            host = "gcaptain.com"
        else:
            t = datetime.fromisoformat(item.findtext("{*}updated"))
            url = item.find("{*}link").get("href")
            host = "maritime-executive.com"
        if (
            t.tzinfo
            and timedelta() <= now - t < timedelta(days=1)
            and url.startswith("https://" + host + "/")
            and len(url) < 350
        ):
            out.append(["航运待核实", t.astimezone(BJ).isoformat(), url, key])
    return out[:4]


def leads(text, key, now):
    if key in ("gcaptain", "maritime"):
        return maritime(text, key, now)
    rows = (
        json.loads(text)["data"]["items"]
        if key == "wall"
        else list(csv.DictReader(io.StringIO(text)))
    )
    out = []
    for r in rows:
        if key == "wall":
            t = datetime.fromtimestamp(r["display_time"], BJ)
            url = "https://wallstreetcn.com/livenews/" + str(int(r["id"]))
            body = r.get("content_text") or ""
        else:
            t = datetime.fromisoformat(r["occurred_at_iso"]).astimezone(BJ)
            url = r["source_url"]
            body = r["title"] + " " + r["type"]
        if not timedelta() <= now - t < timedelta(days=1):
            continue
        if not re.fullmatch(r"https://[a-zA-Z0-9.-]+/[\w.?&=/:%+~-]+", url):
            continue
        topics = [
            tag for tag, pattern in TOPICS if re.search(pattern, body, re.IGNORECASE)
        ]
        if key == "wall" and not any(tag in topics for tag, _ in TOPICS[:6]):
            continue
        if topics:
            out.append(
                ["、".join(topics[:2]), t.isoformat(timespec="seconds"), url, key]
            )
    return out


def notices(text, key, now):
    items = json.loads(text)
    base = (
        "https://ofac.treasury.gov" if key == "ofindex" else "https://home.treasury.gov"
    )
    if key == "usnews":
        items = items["items"]
    items = sorted(
        (x for x in items if x["date"] <= str(now.date())),
        key=lambda x: x["date"],
        reverse=True,
    )
    out = observation(items[0]["date"], links=[])
    for x in items:
        if x["date"] < str(now.date() - timedelta(days=7)):
            break
        if not re.fullmatch(r"/[\w/-]+", x["url"]):
            continue
        title = x["title"]
        if key == "usnews" and not re.search(
            r"sanction|designat|oil|petroleum", title, re.IGNORECASE
        ):
            continue
        tags = [
            tag
            for tag, p in [
                ("伊朗", "iran"),
                ("俄罗斯", "russia"),
                ("委内瑞拉", "venezuela"),
                ("石油贸易", "petroleum|oil|tanker"),
            ]
            if re.search(p, title, re.IGNORECASE)
        ]
        if tags:
            out["links"].append([x["date"], "、".join(tags), base + x["url"]])
    out["links"] = out["links"][:2]
    return out


def weekly_news(text, now):
    """Keep structured deltas from attributed releases. No headline-only predictions."""
    rows = []
    for item in json.loads(text)["data"]["items"]:
        t = datetime.fromtimestamp(item["display_time"], BJ)
        if not timedelta() <= now - t < timedelta(days=1):
            continue
        match = re.fullmatch(
            r"美国EIA(精炼油库存变动|原油库存变动|库欣地区原油库存变动|汽油库存变动|精炼厂设备利用率变化)\s*([+-]?\d+(?:\.\d+)?)(万桶|%)，前值\s*([+-]?\d+(?:\.\d+)?)\3。?",
            item.get("content_text") or "",
        )
        if match:
            rows.append(
                {
                    "indicator": match[1],
                    "change": float(match[2]),
                    "unit": match[3],
                    "previous_change": float(match[4]),
                    "time": t.isoformat(),
                    "provider": "华尔街见闻转述 EIA，待核对",
                    "url": "https://wallstreetcn.com/livenews/" + str(int(item["id"])),
                }
            )
    return rows


def settlements(text, now):
    """Extract only explicitly reported, dated contract closes, never rolling quotes."""
    out = []
    pattern = re.compile(
        r"(WTI|布伦特)\s*(1[0-2]|[1-9])月原油期货收(涨|跌)[^。\n]{0,65}?报(\d+(?:\.\d+)?)美元/桶"
    )
    for row in json.loads(text)["data"]["items"]:
        stamp = datetime.fromtimestamp(row["display_time"], BJ)
        if not timedelta() <= now - stamp < timedelta(days=1):
            continue
        for symbol, month, direction, price in pattern.findall(
            row.get("content_text") or ""
        ):
            if float(price) > 0:
                out.append(
                    {
                        "symbol": symbol,
                        "month": int(month),
                        "direction": direction,
                        "usd": float(price),
                        "reported": stamp.isoformat(),
                        "url": "https://wallstreetcn.com/livenews/"
                        + str(int(row["id"])),
                    }
                )
    return out
