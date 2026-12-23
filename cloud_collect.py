"""Cloud job only stores public evidence in short-lived workflow artifacts."""

import os
import datetime as dt
from pathlib import Path
from monitor import BJ, NOW, collect, compose, save


def run():
    slot = os.environ["SLOT"]
    day = dt.date.fromisoformat(os.environ["DAY"])
    if slot not in (
        "23:43",
        "00:17",
        "02:17",
        "04:17",
        "06:17",
        "07:17",
        "07:43",
        "08:00",
        "08:17",
    ):
        raise ValueError("unknown slot")
    stamp = dt.datetime.combine(day, dt.time.fromisoformat(slot), BJ)
    if not dt.timedelta() <= NOW() - stamp < dt.timedelta(minutes=15):
        raise ValueError("outside time window")
    root = Path("temporary")
    if stamp.hour == 8:
        cutoff = stamp.replace(minute=0)
        data = compose(root, cutoff)
        data["published"] = NOW().isoformat()
        save(Path("packet") / "evidence.json", data)
    else:
        data = collect(root)
        data["scheduled_slot"] = stamp.isoformat()
        save(Path("packet") / "snapshot.json", data)


if __name__ == "__main__":
    run()
