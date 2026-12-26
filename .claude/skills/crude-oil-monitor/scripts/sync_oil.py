"""Sync authenticated-by-digest public ZIPs. Never upload local files or run downloaded code."""

import hashlib
import io
import json
import os
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen

BJ = timezone(timedelta(hours=8))
REPO = "436and251/crude-oil-monitor"
CLOCKS = ("2343", "0017", "0217", "0417", "0617", "0717", "0743", "0800", "0817")
ROOT = Path(os.environ.get("OIL_HOME", Path.home() / ".crude-oil-monitor")).expanduser()


def read_url(url):
    with urlopen(
        Request(url, headers={"User-Agent": "CrudeOilMonitor/1.0 (public evidence sync)"}),
        timeout=12,
    ) as response:
        b = response.read(4_000_001)
    if len(b) > 4_000_000:
        raise ValueError("oversized")
    return b


def unpack(blob, digest, day, clock):
    if digest != "sha256:" + hashlib.sha256(blob).hexdigest():
        raise ValueError("artifact digest mismatch")
    filename = "evidence.json" if clock.startswith("08") else "snapshot.json"
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        if z.namelist() != [filename] or z.getinfo(filename).file_size > 2_000_000:
            raise ValueError("unexpected file")
        body = z.read(filename)
    d = json.loads(body)
    cutoff = datetime.combine(day, datetime.min.time(), BJ).replace(hour=8)
    ts = datetime.fromisoformat(d["time"])
    if not cutoff - timedelta(hours=14) <= ts < cutoff:
        raise ValueError("wrong window")
    if filename == "snapshot.json":
        slot = (cutoff - timedelta(days=int(clock == "2343"))).replace(
            hour=int(clock[:2]), minute=int(clock[2:])
        )
        if datetime.fromisoformat(d["scheduled_slot"]) != slot or ts < slot:
            raise ValueError("wrong slot")
    elif datetime.fromisoformat(d["cutoff"]) != cutoff:
        raise ValueError("wrong cutoff")
    return body


def sync(root, day):
    prefix = f"oil-{day}-"
    listing = json.loads(
        read_url(f"https://api.github.com/repos/{REPO}/actions/artifacts?per_page=100")
    )
    results = {}
    for a in sorted(listing["artifacts"], key=lambda a: not a["name"].endswith(("-0800", "-0817"))):
        clock = a["name"].removeprefix(prefix)
        if a["expired"] or a["name"] != prefix + clock or clock not in CLOCKS or clock in results:
            continue
        if a["workflow_run"]["head_branch"] != "main":
            continue
        path = root / "cache" / str(day) / (clock + ".json")
        if path.exists():
            results[clock] = "local"
            continue
        errors = []
        for provider, url in (
            ("worker", f"https://oil-monitor-clock.npc0718.workers.dev/oil/{day}/{clock}.zip"),
            ("nightly", f"https://nightly.link/{REPO}/actions/artifacts/{int(a['id'])}.zip"),
        ):
            try:
                body = unpack(read_url(url), a["digest"], day, clock)
            except Exception as exc:
                errors.append(provider + ":" + type(exc).__name__)
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(f".{os.getpid()}.tmp")
            tmp.write_bytes(body)
            tmp.replace(path)
            results[clock] = provider
            break
        else:
            results[clock] = ",".join(errors)
    for clock in ("0800", "0817"):
        src = root / "cache" / str(day) / (clock + ".json")
        dest = root / "daily" / f"{day}.json"
        if src.exists() and not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_suffix(f".{os.getpid()}.tmp")
            tmp.write_bytes(src.read_bytes())
            tmp.replace(dest)
    return results


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser()
    cli.add_argument("--date", type=date.fromisoformat)
    cli.add_argument("--root", type=Path, default=ROOT)
    args = cli.parse_args()
    today = datetime.now(BJ).date()
    failed = False
    for day in [args.date] if args.date else [today + timedelta(days=i) for i in (0, -1, -2, 1)]:
        results = sync(args.root, day)
        print(day, results)
        if any(":" in v for v in results.values()) or (args.date and not results):
            failed = True
    raise SystemExit(int(failed))
