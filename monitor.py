"""Free-source verification. Python 3.11+ and curl."""

import csv
import datetime as dt
import html
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urljoin

import collectors
from briefing import render
from probe import BJ, run, sources

ROOT = Path("reports")
NOW = lambda: dt.datetime.now(BJ)


def save(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(
        obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf8"
    )


def read(p):
    return json.loads(p.read_text(encoding="utf8"))


def clean(s):
    return "".join(html.unescape(re.sub("<[^>]+>", "", s)).split())


def prices(s):
    out = {}
    for row in s.split("<tr>"):
        m = re.search(r"(\d{4} [A-Z][a-z]{2}- *\d+) to", row)
        if not m:
            continue
        d = dt.datetime.strptime(m[1].replace("- ", "-"), "%Y %b-%d").date()
        for i, num in enumerate(re.findall(r"class='B3'>(.*?)</td>", row)[:5]):
            if re.fullmatch(r"\d+\.\d+", num):
                out[str(d + dt.timedelta(days=i))] = float(num)
    return sorted(out.items())[-2:]


def collect(root):
    now = NOW()
    urls = {k: sources[k] for k in ["brent", "wti", "stats", "ndrc", "steo", "eianews"]}
    urls["wpsr"] = "https://ir.eia.gov/wpsr/psw00.csv"
    urls["iea"] = "https://www.iea.org/reports/oil-market-report-" + now.strftime("%B-%Y").lower()
    urls["oilprice"] = sources["oilprice"]
    state = {}

    def pull(batch):
        for row in run(batch, ["default"]):
            state[row["name"]] = row["http"] if not row["error"] else "000"

    def raw(k):
        if state.get(k) != "200":
            return ""
        return Path(".lab/default-" + k).read_text("utf8", "replace")

    pull(urls)
    for k, pattern in [("stats", "能源生产情况"), ("ndrc", "国内成品油价格")]:
        m = re.search(
            r'href="(\./\d{6}/t\d+_\d+\.html)"[^>]*title=.([^<>]*?' + pattern + r'[^<>]*?)[\'"]', raw(k)
        )
        if m:
            key = k + "doc"
            urls[key] = urljoin(urls[k], m[1])
            pull({key: urls[key]})
    data = {
        "http": state,
        "urls": urls,
        "run": os.getenv("GITHUB_RUN_ID"),
        "trigger": os.getenv("GITHUB_EVENT_NAME"),
    }
    for k in ["brent", "wti"]:
        data[k] = prices(raw(k))
    rows = csv.DictReader(raw("wpsr").splitlines())
    data["stock"] = sorted(
        (r["Date"], int(float(r["Value"])))
        for r in rows
        if r.get("Sourcekey") == "WCESTUS1"
        and not r.get("Suppression_Flag")
        and re.fullmatch(r"\d+(\.0+)?", r["Value"])
    )[-2:]
    cn = clean(raw("statsdoc"))
    m = re.search(
        r"(\d{4}年\d+月份)能源生产情况.*?规上工业原油产量(\d+)万吨，同比(增长|下降)([\d.]+%)", cn
    )
    n = re.search(r"规上工业原油加工量(\d+)万吨，同比(增长|下降)([\d.]+%)", cn)
    if m and n:
        data["cn"] = [*m.groups(), *n.groups()]
    m = re.search(r"\d+年\d+月\d+日国内成品油价格(?:不作调整|调整|上调|下调)", clean(raw("ndrcdoc")))
    if m:
        data["policy"] = m[0]
    m = re.search(
        r"global oil inventories are building at a rate of more than ([\d.]+) million b/d in the (\w+) quarter of (\d{4})",
        raw("steo"),
    )
    if m and m[2] == "fourth" and now.month == 12 and str(now.year) == m[3]:
        data["build"] = float(m[1]) * 100
    m = re.search(
        r"Global oil demand is set to contract by ([\d.]+) mb/d both in 4Q26 and for 2026", raw("iea")
    )
    if m:
        data["demand"] = float(m[1]) * 100
    elif state.get("iea") != "200":
        release = collectors.fundamentals.verified_iea(urls["iea"], now)
        if release:
            data["demand"] = release["value"]
            data["iea_release"] = release
    news = []
    for key in ["eianews", "oilprice"]:
        if not raw(key):
            continue
        try:
            for item in ET.fromstring(raw(key)).iter("item"):
                t = parsedate_to_datetime(item.findtext("pubDate")).astimezone(BJ)
                url = item.findtext("link") or ""
                if not re.fullmatch(r"https://(?:www\.eia\.gov|oilprice\.com)/[\w./?=&%-]+", url):
                    continue
                if dt.timedelta() <= NOW() - t < dt.timedelta(days=1):
                    news.append([key, t.isoformat(), url])
        except (ValueError, TypeError, ET.ParseError):
            pass
    data["news"] = sorted(news, key=lambda item: item[1], reverse=True)
    history = recent(root, now)
    collectors.collect(data, NOW(), history)
    # A brief outage of a monthly publication must not erase this night's valid copy.
    for field, key in [("cn", "statsdoc"), ("policy", "ndrcdoc"), ("demand", "iea"), ("build", "steo")]:
        if field not in data:
            for old in reversed(history):
                if field in old and key in old["urls"]:
                    if key == "iea" and (old["urls"][key] != urls[key] or "iea_release" in old):
                        continue
                    original = old.get("reused", {}).get(field, old["time"])
                    if now - dt.datetime.fromisoformat(original) >= dt.timedelta(hours=24):
                        continue
                    data[field] = old[field]
                    data["urls"][key] = old["urls"][key]
                    data.setdefault("reused", {})[field] = original
                    break
    finished = NOW()
    data["time"] = finished.isoformat(timespec="seconds")
    save(root / "observations" / (finished.strftime("%Y-%m-%d/%H%M%S") + ".json"), data)
    return data


def recent(root, cutoff):
    rows = []
    for day in [cutoff.date() - dt.timedelta(days=1), cutoff.date()]:
        for path in (root / "observations" / str(day)).glob("*.json"):
            d = read(path)
            if dt.timedelta() < cutoff - dt.datetime.fromisoformat(d["time"]) <= dt.timedelta(days=1):
                rows.append(d)
    return sorted(rows, key=lambda x: x["time"])


def publish(root, d, now):
    day = str(now.date())
    stem = root / "daily" / day
    if now.hour < 8 or stem.with_suffix(".md").exists():
        return False
    cutoff = now.replace(hour=8, minute=0, second=0, microsecond=0)
    if not cutoff - dt.timedelta(hours=14) <= dt.datetime.fromisoformat(d["time"]) < cutoff:
        return False
    doc = render(d, day) + "\n实际归档于 " + now.isoformat(timespec="seconds") + "\n"
    for p in [stem, root / "latest"]:
        save(p.with_suffix(".json"), dict(d, published=now.isoformat()))
        save(p.with_suffix(".md"), doc)
    return True


def archive(root, now):
    day = str(now.date())
    if now.hour < 8 or (root / "daily" / f"{day}.md").exists():
        return False
    cutoff = now.replace(hour=8, minute=0, second=0, microsecond=0)
    return publish(root, compose(root, cutoff), now)


def compose(root, cutoff):
    rows = recent(root, cutoff)
    snapshots = [
        row for row in rows if dt.datetime.fromisoformat(row["time"]) >= cutoff - dt.timedelta(hours=14)
    ]
    if not snapshots:
        raise ValueError("No evening or overnight snapshot before cutoff")
    d = snapshots[-1].copy()
    for name in ("news", "leads"):
        unique = {
            item[2]: item
            for row in rows
            for item in row.get(name, [])
            if dt.timedelta() < cutoff - dt.datetime.fromisoformat(item[1]) <= dt.timedelta(days=1)
        }
        d[name] = sorted(unique.values(), key=lambda x: x[1], reverse=True)
    d["snapshots"] = len(snapshots)
    d["settlements"] = list({
        (r["symbol"],r["month"],r["url"]):r for s in snapshots for r in s.get("settlements",[])
        if dt.timedelta()<cutoff-dt.datetime.fromisoformat(r["reported"])<dt.timedelta(days=1)
    }.values())
    # Preserve series across a transient final-slot outage; recheck age at cutoff.
    d["context"]=dict(d.get("context",{}))
    for s in reversed(snapshots[:-1]):
        for k,v in s.get("context",{}).items():
            if k not in d["context"] and k not in ("contracts","sc5"):
                d["context"][k]=dict(v,recovered_at=s["time"])
        if not d.get("monthly_history") and s.get("monthly_history"):
            d["monthly_history"]=s["monthly_history"]
            d["monthly_recovered_at"]=s["time"]
    d["weekly_news"] = list({
        item["url"]: item for s in snapshots for item in s.get("weekly_news", [])
        if dt.timedelta() < cutoff - dt.datetime.fromisoformat(item["time"]) < dt.timedelta(days=1)
    }.values())
    for key, obs in d.get("context", {}).items():
        for item in (obs.values() if key == "contracts" else [obs]):
            if "stamp" in item:
                age = cutoff - dt.datetime.fromisoformat(item["stamp"])
                item["stale"] = not dt.timedelta() <= age <= dt.timedelta(hours=12 if key == "sc5" else 6)
            else:
                age = (cutoff.date() - dt.date.fromisoformat(item["date"])).days
                item["stale"] = not 0 <= age <= (7 if key == "usd" else 14)
    d["timeline"] = [
        {"time": s["time"], "slot": s.get("scheduled_slot"),
         "quotes": {k: {field:x for field,x in v.items() if field!="trend"} for k,v in s.get("feeds",{}).items() if k in ("br","cl","sc")},
         "contracts": s.get("context",{}).get("contracts"),
         "sc5": s.get("context",{}).get("sc5"), "failures": s.get("failures",{})}
        for s in snapshots
    ]
    d["runs"] = [s.get("run") for s in snapshots]
    d["cutoff"] = cutoff.isoformat()
    d["night_moves"] = {}
    for k, v in d.get("feeds", {}).items():
        if not collectors.usable(k, v, cutoff):
            v["stale"] = True
        if k not in ("br", "cl", "sc") or v.get("stale") or v.get("cached"):
            continue
        for s in snapshots[:-1]:
            base = s.get("feeds", {}).get(k)
            if not base or base.get("cached") or base.get("stale"):
                continue
            if v["source"] != base["source"] or v.get("contract") != base.get("contract"):
                continue
            if v.get("stamp") and v["stamp"] <= base.get("stamp", ""):
                continue
            if v["date"] < base["date"]:
                continue
            d["night_moves"][k] = {
                "start": s["time"],
                "value": base["value"],
                "pct": round((v["value"] / base["value"] - 1) * 100, 3),
            }
            break
    return d


if __name__ == "__main__":
    cmd = sys.argv[1]
    root = ROOT if cmd == "cloud" else Path("local")
    if cmd == "latest":
        print(
            next(
                (
                    p.read_text(encoding="utf8")
                    for p in [ROOT / "latest.md", root / "preview.md", ROOT / "preview.md"]
                    if p.exists()
                ),
                "数据缺失",
            )
        )
    elif cmd in ["cloud", "collect", "preview"]:
        now = NOW()
        if cmd == "cloud" and 8 <= now.hour < 18:
            archive(ROOT, now)
        else:
            d = collect(root) if cmd != "preview" else read(max((root / "observations").glob("*/*.json")))
            save(root / "preview.md", render(d, "采集预览，非历史晨报"))
            if cmd == "cloud" and 6 <= NOW().hour < 8:
                draft = compose(root, NOW().replace(hour=8, minute=0, second=0, microsecond=0))
                save(root / "draft.md", render(draft, "早八点预览，尚未发布"))
    else:
        raise SystemExit("collect | preview | latest | cloud")
