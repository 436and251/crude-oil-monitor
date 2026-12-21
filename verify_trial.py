"""Verify the real run separately from unit-test replays."""

from monitor import BJ, NOW, ROOT, dt, read, save

now = NOW()
day = now.date()
target = dt.datetime.combine(day, dt.time(8), BJ)
path = ROOT / "daily" / str(day)
lines = ["# 归档核验 · " + str(day), "检查时间 " + now.isoformat(timespec="seconds")]
snapshots = [read(p) for p in sorted((ROOT / "observations").glob("*/*.json"))]
lines.extend(
    ["## 真实采集记录"]
    + [
        f"- {s['time']} · [{s['trigger']}](https://github.com/436and251/crude-oil-monitor/actions/runs/{s['run']})"
        for s in snapshots
    ]
)
ok = False
if path.with_suffix(".json").exists() and path.with_suffix(".md").exists():
    item = read(path.with_suffix(".json"))
    stamp = dt.datetime.fromisoformat(item["published"])
    cutoff = dt.datetime.fromisoformat(item["time"])
    ok = (
        cutoff < target <= stamp
        and item == read(ROOT / "latest.json")
        and path.with_suffix(".md").read_bytes() == (ROOT / "latest.md").read_bytes()
        and item["time"]
        == max(
            (
                s["time"]
                for s in snapshots
                if target - dt.timedelta(hours=14) <= dt.datetime.fromisoformat(s["time"]) < target
            ),
            default=None,
        )
    )
    from briefing import NAMES, PROVIDERS

    feeds = item.get("feeds", {})
    lines += [
        "## 采集质量",
        f"汇总 {item.get('snapshots', 0)} 轮。有效指标 {sum(not v.get('stale') for v in feeds.values())} 项。定时采集 {sum(s.get('trigger') == 'schedule' for s in snapshots)} 轮。",
    ]
    table = ["|指标|实际来源|数据日期|状态|", "|---|---|---|---|"]
    for k, row in sorted(feeds.items()):
        status = (
            "过期未采用"
            if row.get("stale")
            else "缓存"
            if row.get("cached")
            else "备用"
            if row["backup"]
            else "首选"
        )
        table.append(f"|{NAMES[k]}|{PROVIDERS[row['source']]}|{row.get('month', row['date'])}|{status}|")
    for k in sorted(set(NAMES) - set(feeds)):
        table.append(f"|{NAMES[k]}|—|—|数据缺失|")
    lines.append("\n".join(table))
    if not any(s.get("trigger") == "schedule" for s in snapshots):
        lines.append("没有定时采集快照，使用前夜留存数据。")
    lines += [
        "## 检查结果",
        f"数据截至 {item['time']}，脚本写入时间 {item['published']}，距 08:00 共 {(stamp - target).total_seconds():.1f} 秒。Git 推送和公开缓存可能进一步延迟。",
        "日档与 latest 一致，采用八点前最后快照。" if ok else "发布边界或内容一致性检查失败。",
    ]
else:
    lines.append("未找到完整的当日日档。")
save(ROOT / "verification.md", "\n\n".join(lines) + "\n")
raise SystemExit(0 if ok else 1)
