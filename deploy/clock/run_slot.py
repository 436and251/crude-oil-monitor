"""Optional daily dispatcher. Do not replay the dated one-night workflow."""

import datetime as dt
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from monitor import BJ, NOW, ROOT, archive, collect, compose, read, render, save


def run(day, slot, now, root=ROOT):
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
        raise ValueError("unknown time")
    stamp = dt.datetime.combine(
        dt.date.fromisoformat(day), dt.time.fromisoformat(slot), BJ
    )
    if not dt.timedelta() <= now - stamp < dt.timedelta(minutes=15):
        raise ValueError("late or early slot")
    if stamp.hour == 8:
        archive(root, now)
        path = root / "daily" / day
        for suffix in (".md", ".json"):
            if (
                path.with_suffix(suffix).read_bytes()
                != (root / ("latest" + suffix)).read_bytes()
            ):
                raise ValueError("archive mismatch")
        return
    for p in (root / "observations" / day).glob("*.json"):
        if read(p).get("scheduled_slot") == stamp.isoformat():
            return
    data = collect(root)
    finish = dt.datetime.fromisoformat(data["time"])
    data["scheduled_slot"] = stamp.isoformat()
    save(root / "observations" / finish.strftime("%Y-%m-%d/%H%M%S.json"), data)
    save(root / "preview.md", render(data, "采集预览"))
    if 6 <= finish.hour < 8:
        draft = compose(root, finish.replace(hour=8, minute=0, second=0, microsecond=0))
        save(root / "draft.md", render(draft, "八点前预览"))


if __name__ == "__main__":
    run(os.environ["DAY"], os.environ["SLOT"], NOW())
