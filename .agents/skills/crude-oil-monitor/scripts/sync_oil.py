"""Sync authenticated-by-digest public ZIPs. Never upload local files or run downloaded code."""

import hashlib
import io
import json
import os
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.request import urlopen

BJ = timezone(timedelta(hours=8))
REPO = "436and251/crude-oil-monitor"
CLOCKS = ("2343", "0017", "0217", "0417", "0617", "0717", "0743", "0800", "0817")
ROOT = Path(os.environ.get("OIL_HOME", Path.home() / ".crude-oil-monitor")).expanduser()


def read_url(url):
    with urlopen(url, timeout=20) as response:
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
    for a in listing["artifacts"]:
        clock = a["name"].removeprefix(prefix)
        if a["expired"] or a["name"] != prefix + clock or clock not in CLOCKS or clock in results:
            continue
        if a["workflow_run"]["head_branch"] != "main":
            continue
        path = root / "cache" / str(day) / (clock + ".json")
        if path.exists():
            results[clock] = "local"
            continue
        try:
            url = f"https://nightly.link/{REPO}/actions/artifacts/{int(a['id'])}.zip"
            body = unpack(read_url(url), a["digest"], day, clock)
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(f".{os.getpid()}.tmp")
            tmp.write_bytes(body)
            tmp.replace(path)
            results[clock] = "downloaded"
        except Exception as exc:
            results[clock] = type(exc).__name__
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
    for day in [args.date] if args.date else [today + timedelta(days=i) for i in (0, -1, -2, 1)]:
        print(day, sync(args.root, day))
