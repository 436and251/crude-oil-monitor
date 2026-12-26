"""Independent feeds and failover. Network errors are per-feed, never report-wide."""

import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path

from . import context, events, fundamentals, markets
from .endpoints import BJ as BJ
from .endpoints import endpoints

LIMITS = {
    "br": 4,
    "cl": 4,
    "sc": 4,
    "fx": 5,
    "shipping": 3,
    "mandeb": 3,
    "malacca": 3,
    "notices": 10,
    "imports": 105,
    "saudi": 105,
    "production": 50,
    "consumption": 50,
    "brent": 10,
    "wti": 10,
    "stock": 14,
}


def get(url):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "body"
        timeout = (
            125 if "jodidata.org/" in url else (60 if "hub.arcgis.com" in url else 22)
        )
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
        return (
            timedelta()
            <= now - datetime.fromisoformat(obs["stamp"])
            <= timedelta(hours=18)
        )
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
    urls["stockpage"] = (
        "https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?n=PET&s=WCESTUS1&f=W"
    )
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
            errors[k] = (
                msg
                if msg.startswith(("HTTP ", "API ")) and len(msg) < 38
                else type(e).__name__
            )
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
            if key == "sc" and (not obs or not usable(key, obs, now)):
                choices.append(
                    ("sc_alt", load("sc_alt", lambda t: markets.daily(t, True)))
                )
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
        # Refresh before the morning archive even when the first pull succeeded.
        cached = {k: select(k, [], now, history) for k in ("imports", "saudi")}
        refresh = now.hour in (23, 6) or not all(cached.values())
        series = {}
        rows = (
            (load("jodicsv", lambda text: fundamentals.jodi(text, series)) or {})
            if refresh
            else {}
        )
        if (
            refresh
            and now.month <= 8
            and any(
                len(series.get(k, {})) < 6 for k in ("imports", "saudi", "cn_refining")
            )
        ):
            urls["jodi_prior"] = urls["jodicsv"].replace(
                f"{now.year}.csv", f"{now.year - 1}.csv"
            )
            prior = {}
            load("jodi_prior", lambda text: fundamentals.jodi(text, prior))
            for k, values in prior.items():
                series[k] = {**values, **series.get(k, {})}
        if series:
            d["monthly_history"] = {
                k: dict(sorted(v.items())[-6:]) for k, v in series.items()
            }
        elif history:
            d["monthly_history"] = history[-1].get("monthly_history", {})
        release = load("cn_release", fundamentals.imports_release)
        for k in ("imports", "saudi"):
            obs = rows.get(k)
            if obs:
                obs["date"] = obs["month"] + "-01"
            choices = [("jodicsv", obs)]
            if (
                k == "imports"
                and release
                and release["released"] <= str(now.date())
                and (not obs or release["month"] > obs["month"])
            ):
                choices.insert(0, ("cn_release", release))
            choose(k, choices)
            if cached[k] and cached[k]["date"] > feeds.get(k, {}).get("date", ""):
                feeds[k] = cached[k]

    def outlook():
        blob = attempt("eia3", lambda: fetch(urls["eia3"]))
        for key, fn in [
            ("production", fundamentals.production),
            ("consumption", fundamentals.consumption),
        ]:
            result = attempt(key, lambda fn=fn: fn(blob)) if blob else None
            choose(key, [("eia3", result)])

    def legacy(k, main, backup, fn):
        obs = (
            attempt(main, lambda: markets.pair(d[k], "历史观测"))
            if len(d[k]) == 2
            else None
        )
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

    def shipping():
        # A single download serves all three fallback routes.
        csv_text = None
        for key, route in (
            ("shipping", "hormuz"),
            ("mandeb", "mandeb"),
            ("malacca", "malacca"),
        ):

            def parse(body, source, route=route):
                return fundamentals.transits(body, source, route, now.date())

            obs = load(route, lambda body, route=route: parse(body, route))
            choices = [(route, obs)]
            if not obs or not usable(key, obs, now):
                if csv_text is None:
                    csv_text = load("port_csv", lambda t: t) or ""
                if csv_text:
                    choices.append(
                        (
                            "port_csv",
                            attempt(
                                "csv_" + route,
                                lambda csv_text=csv_text: parse(csv_text, "port_csv"),
                            ),
                        )
                    )
                if key == "shipping" and not any(
                    v and usable(key, v, now) for _, v in choices
                ):
                    choices.append(
                        (
                            "transits.csv",
                            load("transits.csv", lambda t: parse(t, "transits.csv")),
                        )
                    )
            choose(key, choices)

    tasks = {
        "futures": futures,
        "currency": lambda: chain("fx", ["cfets", "ecb", "fx"], markets.currency),
        "notices": lambda: chain(
            "notices", ["ofindex", "usnews"], lambda s, k: events.notices(s, k, now)
        ),
        "shipping": shipping,
        "monthly": monthly,
        "production": outlook,
        "spot_brent": lambda: legacy("brent", "brent", "oil_csv", markets.spot_csv),
        "spot_wti": lambda: legacy("wti", "wti", "wti_csv", markets.spot_csv),
        "inventory": lambda: legacy("stock", "wpsr", "stockpage", markets.stock_html),
    }

    def headlines(key):
        text = load(key, lambda s: s)
        if text:
            if key == "wall":
                d["settlements"] = (
                    attempt("settlements", lambda: events.settlements(text, now)) or []
                )
                d["weekly_news"] = (
                    attempt("weekly_news", lambda: events.weekly_news(text, now)) or []
                )
            d["leads"].extend(events.leads(text, key, now))

    for k in ["wall", "events.csv", "gcaptain", "maritime"]:
        tasks[k] = lambda k=k: headlines(k)
    d["context"] = {}
    urls.update(context.URLS)
    urls.update(context.BACKUPS)

    def supplement(key):
        d["context"][key] = context.extra(key, now, fetch)

    for k in context.URLS:
        tasks[k] = lambda k=k: supplement(k)
    with ThreadPoolExecutor(12) as pool:
        pending = [pool.submit(attempt, k, fn) for k, fn in tasks.items()]
        for job in pending:
            job.result()
    d["leads"].sort(key=lambda item: item[1], reverse=True)
    d["urls"].update(urls)
    return d
