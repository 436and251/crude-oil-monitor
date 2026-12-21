"""Independent feeds and failover. Network errors are per-feed, never report-wide."""

import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path

from . import events, fundamentals, markets
from .endpoints import BJ as BJ
from .endpoints import endpoints

LIMITS = {
    "br": 4,
    "cl": 4,
    "sc": 4,
    "fx": 5,
    "shipping": 3,
    "notices": 10,
    "imports": 105,
    "saudi": 105,
    "production": 50,
    "brent": 10,
    "wti": 10,
    "stock": 14,
}


def get(url):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "body"
        timeout = 125 if "jodidata.org/" in url else 22
        p = subprocess.run(
            [
                "curl",
                "--proto",
                "=https",
                "-LsS",
                "--connect-timeout",
                "7",
                "--max-time",
                str(timeout),
                "--max-filesize",
                "30000000",
                "--compressed",
                "-o",
                str(path),
                "-w",
                "%{http_code}",
                url,
            ],
            check=False,
            capture_output=True,
            timeout=timeout + 5,
        )
        if p.returncode or p.stdout != b"200":
            raise ValueError(f"HTTP {p.stdout.decode()} curl {p.returncode}")
        return path.read_bytes()


def usable(key, obs, now):
    age = (now.date() - date.fromisoformat(obs["date"])).days
    if "stamp" in obs:
        return timedelta() <= now - datetime.fromisoformat(obs["stamp"]) <= timedelta(hours=18)
    return 0 <= age <= LIMITS[key]


def select(key, choices, now, history=()):
    # No comparison of absolute levels between different contracts or between FX conventions.
    candidates = []
    for name, obs in choices:
        if obs and obs["date"] <= str(now.date()):
            item = dict(obs, source=name, backup=name != choices[0][0])
            if usable(key, item, now):
                return item
            candidates.append(item)
    for old in sorted(history, key=lambda x: x["time"], reverse=True):
        obs = old.get("feeds", {}).get(key)
        if obs and usable(key, obs, now) and not obs.get("stale"):
            saved = obs.get("cached", old["time"])
            if timedelta() <= now - datetime.fromisoformat(saved) < timedelta(hours=24):
                return dict(obs, cached=saved)
    if candidates:
        return dict(max(candidates, key=lambda x: x["date"]), stale=True)
    return None


def collect(d, now, history, fetch=get):
    urls = endpoints(now)
    urls["stockpage"] = "https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?n=PET&s=WCESTUS1&f=W"
    # wti here is the CSV mirror, distinct from the main EIA URL.
    urls["wti_csv"] = urls.pop("wti")
    urls["oil_csv"] = urls.pop("oil")
    errors = {}
    feeds = {}
    d.update(feeds=feeds, failures=errors, leads=[])

    def attempt(k, fn):
        try:
            return fn()
        except Exception as e:  # noqa: BLE001 - isolate third-party parsers per source
            msg = str(e)
            errors[k] = msg if msg.startswith(("HTTP ", "API ")) and len(msg) < 38 else type(e).__name__
            return None

    def load(k, fn):
        def parse():
            blob = fetch(urls[k])
            return fn(blob if k == "eia3" else blob.decode("utf-8-sig"))

        return attempt(k, parse)

    def choose(key, choices):
        item = select(key, choices, now, history)
        if item:
            feeds[key] = item

    def chain(key, keys, parser):
        choices = []
        for k in keys:
            obs = load(k, lambda body, k=k: parser(body, k))
            choices.append((k, obs))
            if obs and usable(key, obs, now):
                break
        choose(key, choices)

    def futures():
        other = None
        for key in ["br", "cl", "sc"]:
            obs = load(key, lambda t, key=key: markets.daily(t, key == "sc"))
            choices = [(key, obs)]
            if key != "sc" and (not obs or not usable(key, obs, now)):
                if other is None:
                    other = load("oil.csv", lambda t: t) or ""
                backup = attempt(
                    key + "_mirror",
                    lambda other=other, key=key: markets.mirror(
                        other, now, "brent" if key == "br" else "wti"
                    ),
                )
                choices.append(("oil.csv", backup))
            choose(key, choices)

    def monthly():
        # JODI monthly files are large. Reuse a successful load within this night.
        if history and all(history[-1].get("feeds", {}).get(k) for k in ("imports", "saudi")):
            for k in ("imports", "saudi"):
                choose(k, [])
            if "imports" in feeds and "saudi" in feeds:
                return
        rows = load("jodicsv", fundamentals.jodi) or {}
        for k in ("imports", "saudi"):
            obs = rows.get(k)
            if obs:
                obs["date"] = obs["month"] + "-01"
            choose(k, [("jodicsv", obs)])

    def legacy(k, main, backup, fn):
        obs = attempt(main, lambda: markets.pair(d[k], "历史观测")) if len(d[k]) == 2 else None
        choices = [(main, obs)]
        if not obs or not usable(k, obs, now):
            choices.append((backup, load(backup, fn)))
        choose(k, choices)
        best = feeds.get(k)
        if best and not best.get("stale"):
            d[k] = [[best["prior"], best["previous"]], [best["date"], best["value"]]]
            d["urls"][main] = urls.get(best["source"], d["urls"][main])
        else:
            d[k] = []

    tasks = {
        "futures": futures,
        "currency": lambda: chain("fx", ["cfets", "ecb", "fx"], markets.currency),
        "notices": lambda: chain(
            "notices", ["ofindex", "usnews"], lambda s, k: events.notices(s, k, now)
        ),
        "shipping": lambda: chain("shipping", ["hormuz", "transits.csv"], fundamentals.transits),
        "monthly": monthly,
        "production": lambda: choose("production", [("eia3", load("eia3", fundamentals.production))]),
        "spot_brent": lambda: legacy("brent", "brent", "oil_csv", markets.spot_csv),
        "spot_wti": lambda: legacy("wti", "wti", "wti_csv", markets.spot_csv),
        "inventory": lambda: legacy("stock", "wpsr", "stockpage", markets.stock_html),
    }
    for k in ["wall", "events.csv"]:
        tasks[k] = lambda k=k: d["leads"].extend(load(k, lambda s: events.leads(s, k, now)) or [])
    with ThreadPoolExecutor(8) as pool:
        pending = [pool.submit(attempt, k, fn) for k, fn in tasks.items()]
        for job in pending:
            job.result()
    d["leads"].sort(key=lambda item: item[1], reverse=True)
    d["urls"].update(urls)
    return d
