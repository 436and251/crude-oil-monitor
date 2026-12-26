"""Read-only live probe. Keep temporary observations out of the published archive."""

import os
import tempfile
from pathlib import Path

from monitor import collect, render

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        data = collect(Path(tmp))
        render(data, "源站检查")
    lines = ["### 采集源实测", "", "|项目|来源|统计期|过期|", "|---|---|---|---|"]
    for key in ("shipping", "mandeb", "malacca", "imports", "saudi", "production", "consumption"):
        obs = data["feeds"].get(key, {})
        lines.append(
            f"|{key}|{obs.get('source', '数据缺失')}|{obs.get('month') or obs.get('quarter') or obs.get('date', '—')}|{obs.get('stale', False)}|"
        )
    lines.extend(
        [
            "",
            f"IEA HTTP {data['http'].get('iea')} · 有需求数据 {'demand' in data} · 使用核实副本 {'iea_release' in data}",
            "",
            f"异常 {data['failures']}",
        ]
    )
    for key in ("sc5","funds"):
        obs = data["context"].get(key,{})
        lines.append(f"- {key} · {obs.get('source')} · {obs.get('stamp') or obs.get('date')} · stale={obs.get('stale')} · {obs.get('crosscheck')} · 13期={'reports_13' in obs}")
    for name in ("crude_stocks","cushing","us_output","us_exports","us_imports","gasoline_supplied"):
        obs = data["context"].get(name,{})
        lines.append(f"- {name} · {obs.get('date','缺失')} · 13 周窗口 {'change_13w' in obs}")
    lines.append(f"- 下季度供需表可用 {bool(data['feeds'].get('consumption',{}).get('outlook'))}")
    lines.append(f"- 六个月序列 {len([k for k,v in data.get('monthly_history',{}).items() if len(v)==6])}")
    print(*lines, sep="\n")
    if "GITHUB_STEP_SUMMARY" in os.environ:
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf8") as stream:
            print(*lines, sep="\n", file=stream)
    if not all(k in data["feeds"] for k in ("shipping", "imports", "saudi", "consumption")):
        raise SystemExit("Missing source observations")
