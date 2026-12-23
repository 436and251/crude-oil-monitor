"""Give a host agent dated evidence from an archive. No LLM or credentials."""

import argparse
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen

BJ = timezone(timedelta(hours=8))
PUBLIC = "https://raw.githubusercontent.com/436and251/crude-oil-monitor/main/reports/"
LIMIT = 2_000_000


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
    quality["iea_verified_release"] = data.get("iea_release")
    quality["archive_delay_seconds"] = int((published - cutoff).total_seconds())
    quality["observation_dates"] = {k: v.get("date") for k, v in data["feeds"].items()}
    quality["missing"] = [
        k
        for k in ("br", "cl", "sc", "shipping", "imports", "saudi", "stock", "fx")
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
    expected = (now.astimezone(BJ) - timedelta(hours=8)).date()
    name = f"daily/{requested}.json" if requested else "latest.json"
    if source != "local":
        try:
            with urlopen(PUBLIC + name, timeout=12) as response:
                raw = response.read(LIMIT + 1)
            if len(raw) > LIMIT:
                raise ValueError("oversized archive")
            result = packet(raw, PUBLIC + name, now, requested)
            if not requested and "历史日档，不可作为今天行情" in result["warnings"]:
                try:
                    return load("public", expected, root, now)
                except (OSError, ValueError, KeyError, TypeError):
                    result["warnings"].append("当期日档数据缺失")
            return result
        except (OSError, ValueError, KeyError, TypeError) as exc:
            if source == "public":
                raise
            warning = f"公开源不可用（{type(exc).__name__}），使用本地日档"
    path = root / name
    out = packet(path.read_bytes(), str(path), now, requested)
    if source == "auto":
        out["warnings"].append(warning)
    return out


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--source", choices=["auto", "public", "local"], default="auto")
    cli.add_argument("--date", type=date.fromisoformat)
    cli.add_argument("--reports", type=Path, default=Path("reports"))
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
