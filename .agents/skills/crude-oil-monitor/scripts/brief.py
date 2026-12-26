"""Give a host agent dated evidence from an archive. No LLM or credentials."""

import argparse
import calendar
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit


BJ = timezone(timedelta(hours=8))

LIMIT = 2_000_000
WEEKLY = (
    "gasoline",
    "distillate",
    "utilization",
    "crude_stocks",
    "cushing",
    "us_output",
    "us_imports",
    "us_exports",
    "gasoline_supplied",
)


def trends(data, cutoff):
    """Use only the requested archive, never backfill a past forecast with later data."""
    ctx = data.get("context", {})
    feeds = data["feeds"]
    result = {}
    stock = feeds.get("stock", {})
    flows = [ctx.get(k, {}) for k in ("us_output", "us_imports", "us_exports")]
    if (
        stock.get("date")
        and not stock.get("stale")
        and all(
            r.get("date") == stock["date"] and not r.get("stale") and "prior4_mean" in r
            for r in flows
        )
    ):
        output, imports, exports = flows
        result["us_available_千桶每日"] = {
            k: round(output[k] + imports[k] - exports[k], 2) for k in ("last4_mean", "prior4_mean")
        }
    for key, series in data.get("monthly_history", {}).items():
        months = sorted(series)[-6:]
        if len(months) != 6:
            continue
        dates = [date.fromisoformat(m + "-01") for m in months]
        days = [calendar.monthrange(d.year, d.month)[1] for d in dates]
        if not all(a + timedelta(days=n) == b for a, b, n in zip(dates, dates[1:], days)):
            continue
        if not days[-1] <= (cutoff.date() - dates[-1]).days <= 105:
            continue

        def rate(start):
            total = sum(
                series[months[j]] * (days[j] if key == "saudi" else 1)
                for j in range(start, start + 3)
            )
            return total / sum(days[start : start + 3])

        old, new = rate(0), rate(3)
        if old > 0:
            result[key] = {
                "months": months,
                "unit": "万桶/日" if key == "saudi" else "万吨/日",
                "prior3": round(old, 2),
                "last3": round(new, 2),
                "pct": round(100 * (new / old - 1), 2),
            }
    return result


def packet(raw, origin, now, requested=None):
    data = json.loads(raw)
    times = [datetime.fromisoformat(data[k]) for k in ("time", "cutoff", "published")]
    if any(t.tzinfo is None for t in times):
        raise ValueError("missing timezone")
    start, cutoff, published = [t.astimezone(BJ) for t in times]
    if cutoff.time().isoformat() != "08:00:00" or published.date() != cutoff.date():
        raise ValueError("unexpected daily cutoff")
    if not start < cutoff <= published <= now:
        raise ValueError("invalid archive times")
    if requested and requested != cutoff.date():
        raise ValueError("archive date mismatch")
    if not isinstance(data["feeds"], dict):
        raise TypeError("missing feeds")
    flags = []
    if cutoff.date() < (now.astimezone(BJ) - timedelta(hours=8)).date():
        flags.append("历史日档，不可作为今天行情")
    if cutoff - start > timedelta(hours=2):
        flags.append("最后一次采集距截止超过两小时")
    quality = {
        k: [name for name, obs in data["feeds"].items() if obs.get(k)]
        for k in ("backup", "cached", "stale")
    }
    quality["iea_http"] = data.get("http", {}).get("iea")
    context = data.get("context", {})
    quality["context_backup"] = [k for k,v in context.items() if v.get("backup")]
    quality["context_failures"] = {k:v["failed_sources"] for k,v in context.items() if v.get("failed_sources")}
    stock_day = data["feeds"].get("stock", {}).get("date")
    quality["recovered"] = {
        k: r["recovered_at"] for k, r in context.items() if r.get("recovered_at")
    }
    quality["weekly_lag"] = [
        k for k in WEEKLY if stock_day and k in context and context[k]["date"] < stock_day
    ]
    quality["context_missing"] = [
        k for k in ("sc5", *WEEKLY, "funds", "usd") if k not in context or context[k].get("stale")
    ]
    for k in ("brent", "wti"):
        if context.get("contracts", {}).get(k, {}).get("stale", True):
            quality["context_missing"].append(k + "_contract")
    quality["iea_verified_release"] = data.get("iea_release")
    quality["archive_delay_seconds"] = int((published - cutoff).total_seconds())
    quality["unchanged_dates"] = [
        k
        for k in ("br", "cl", "sc")
        if data["feeds"].get(k, {}).get("date", "9999") < str(cutoff.date() - timedelta(days=1))
    ]
    quality["earlier_failures"] = [
        r.get("slot") or r["time"] for r in data.get("timeline", []) if r.get("failures")
    ]
    quality["observation_dates"] = {k: v.get("date") for k, v in data["feeds"].items()}
    quality["missing"] = [
        k
        for k in ("br", "cl", "sc", "shipping", "mandeb", "malacca", "imports", "saudi", "stock", "fx")
        if k not in data["feeds"] or k in quality["stale"]
    ]
    if "demand" not in data:
        quality["missing"].append("IEA")
    if "consumption" not in data["feeds"] or "consumption" in quality["stale"]:
        quality["missing"].append("EIA_consumption")
    # Do not send all headlines or external page bodies into a model context.
    links = {}
    for row in data.get("leads", []) + data.get("news", []):
        tag, stamp, url = row[:3]
        when = datetime.fromisoformat(stamp)
        if (
            cutoff - timedelta(days=1) <= when <= start
            and url.startswith("https://")
            and urlsplit(url).hostname
            in {
                "www.eia.gov",
                "oilprice.com",
                "www.oilprice.com",
                "wallstreetcn.com",
                "news.google.com",
                "www.ukmto.org",
                "straits.live",
                "gcaptain.com",
                "maritime-executive.com",
            }
        ):
            links.setdefault(url, [stamp, tag, row[3] if len(row) == 4 else tag, url])
    counts, chosen = {}, []
    for row in sorted(links.values(), reverse=True):
        provider = row[2]
        if counts.get(provider, 0) < 3:
            chosen.append(row)
            counts[provider] = counts.get(provider, 0) + 1
        if len(chosen) == 12:
            break
    keys = (
        "time",
        "cutoff",
        "published",
        "snapshots",
        "feeds",
        "context",
        "timeline",
        "monthly_recovered_at",
        "settlements",
        "weekly_news",
        "night_moves",
        "policy",
        "cn",
        "build",
        "demand",
        "iea_release",
        "failures",
        "reused",
        "urls",
    )
    return {
        "archive": origin,
        "quality": quality,
        "trends": trends(data, cutoff),
        "warnings": flags,
        "evidence": {k: data[k] for k in keys if k in data},
        "leads": chosen,
        "available_links": len(links),
        "units": {
            "br,cl,brent,wti": "美元/桶",
            "sc": "人民币元/桶",
            "fx": "人民币元/美元",
            "stock": "千桶，不含战略储备",
            "saudi,production,build,demand,consumption": "万桶/日",
            "consumption": "EIA 全球石油及其他液体燃料日均消费，year_ago 为上年同季度，万桶/日",
            "imports": "万吨",
            "night_moves.pct": "百分比",
            "cn": "月份、产量万吨、同比方向及幅度、加工量万吨、同比方向及幅度",
        },
    }


def load(source, requested, root, now):
    day = requested or (now.astimezone(BJ) - timedelta(hours=8)).date()
    path = root / "daily" / f"{day}.json"
    if source == "auto" and not path.exists():
        from sync_oil import sync

        sync(root, day)
    if path.stat().st_size > LIMIT:
        raise ValueError("oversized archive")
    out = packet(path.read_bytes(), str(path), now, day)
    evidence = out["evidence"]
    saved = root / "iea_release.json"
    if saved.exists() and "demand" not in evidence:
        r = json.loads(saved.read_text(encoding="utf8"))
        if (
            r["issue"] == day.strftime("%Y-%m")
            and r["source"] == evidence.get("urls", {}).get("iea")
            and r["metric"] == "global_oil_demand_yoy_decline_10k_bpd"
            and r["quarter"] == "2026 Q4"
            and datetime.fromisoformat(r["published"])
            <= datetime.fromisoformat(r["verified"])
            <= datetime.fromisoformat(evidence["cutoff"])
        ):
            evidence.update(demand=r["value"], iea_release=r)
            out["quality"]["iea_verified_release"] = r
            out["quality"]["missing"].remove("IEA")
    return out


if __name__ == "__main__":
    from sync_oil import ROOT

    project = Path(__file__).resolve().parent.parent.parent.parent.parent
    default_root = project / "local" if (project / "cloud_collect.py").exists() else ROOT
    cli = argparse.ArgumentParser()
    cli.add_argument("--source", choices=["auto", "local"], default="auto")
    cli.add_argument("--date", type=date.fromisoformat)
    cli.add_argument("--reports", type=Path, default=default_root)
    args = cli.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        print(
            json.dumps(
                load(args.source, args.date, args.reports, datetime.now(BJ)),
                ensure_ascii=False,
            )
        )
    except (OSError, ValueError, TypeError, KeyError) as error:
        sys.exit(f"数据缺失，未取得有效日档 ({type(error).__name__})")
