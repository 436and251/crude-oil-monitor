"""Plain Chinese, deterministic reporting. No remote model calls."""

import re
from datetime import datetime, timedelta

NAMES = {
    "br": "布伦特",
    "cl": "WTI",
    "sc": "上海原油 SC",
    "fx": "美元兑人民币",
    "notices": "制裁公告",
    "production": "OPEC+",
    "consumption": "全球液体燃料消费",
    "shipping": "霍尔木兹海峡",
    "brent": "布伦特现货",
    "wti": "WTI 现货",
    "stock": "美国库存",
    "imports": "中国进口",
    "saudi": "沙特产量",
}
PROVIDERS = {
    "br": "新浪",
    "cl": "新浪",
    "sc": "新浪",
    "oil.csv": "straits.live",
    "cfets": "中国货币网",
    "fx": "Frankfurter",
    "ecb": "欧洲央行",
    "hormuz": "IMF PortWatch",
    "port_csv": "IMF PortWatch 全表",
    "cn_release": "新华财经转引海关总署",
    "transits.csv": "IMF / 海峡镜像",
    "ofindex": "OFAC",
    "usnews": "美国财政部",
    "eia3": "EIA 月报",
    "jodicsv": "JODI",
    "brent": "EIA",
    "wti": "EIA",
    "wpsr": "EIA",
    "stockpage": "EIA 历史表",
    "oil_csv": "EIA 镜像",
    "wti_csv": "EIA 镜像",
}


def change(row):
    if not row or "previous" not in row:
        return None
    return (row["value"] / row["previous"] - 1) * 100


def direction(rows):
    if not all(rows) or len({(r["date"], r.get("prior"), r["kind"]) for r in rows}) != 1:
        return None
    moves = [change(row) for row in rows]
    if None in moves:
        return None
    return "上行" if min(moves) > 0 else "下行" if max(moves) < 0 else "方向不一"


def render(d, label):
    time = datetime.fromisoformat(d["time"])
    feeds = d.get("feeds", {})
    valid = {k: v for k, v in feeds.items() if not v.get("stale")}
    out = [
        "# 原油晨报 · " + label,
        "北京时间 "
        + time.strftime("%Y-%m-%d %H:%M:%S")
        + f" 完成采集 · {d.get('snapshots', 1)} 轮快照 · 规则生成，未调用模型",
    ]

    def src(k):
        p = feeds[k]["source"]
        return f"[{PROVIDERS[p]}]({d['urls'][p]})"

    def missing(k):
        day = feeds.get(k, {}).get("date")
        return NAMES[k] + "数据缺失" + (f"，最近记录为 {day}，已过期。{src(k)}" if day else "。")

    global_move = direction([valid.get("br"), valid.get("cl")])
    cn_move = direction([valid.get("sc")])
    summary = []
    if d.get("cutoff") and datetime.fromisoformat(d["cutoff"]) - time > timedelta(hours=2):
        summary.append("最后一轮距八点超过两小时，较新的夜间数据缺失。")
    if global_move:
        summary += ["国际两种期货较前一条日线记录" + global_move + "。"]
    if cn_move:
        summary += [
            "上海原油同期" + cn_move + "。"
            if global_move
            and valid["br"]["date"] == valid["sc"]["date"]
            and valid["br"]["prior"] == valid["sc"]["prior"]
            else "上海原油较前一条日线记录" + cn_move + "。"
        ]
    if "build" in d and "stock" in valid and change(valid["stock"]) < 0:
        summary += [
            "美国商业原油库存下降，但 EIA 估计全球本季度库存增加。一个国家一周的变化不能说明全球缺油。"
        ]
    if "shipping" not in valid:
        summary += ["海峡近期通行数据缺失，暂时无法确认运输是否受阻。"]
    out += ["**先看结论**　" + ("".join(summary) or "有效数据不足，暂不判断。"), "## 期货与汇率"]
    table = [
        "| 期货 | 记录日期（北京时间快照另标时分） | 报价 | 比较基准 | 变化 | 来源 |",
        "|---|---|---:|---|---:|---|",
    ]
    for k in ["br", "cl", "sc"]:
        row = valid.get(k)
        if not row:
            table.append(f"| {NAMES[k]} | — | 数据缺失 | — | — | — |")
            continue
        diff = change(row)
        pct = f"{diff:+.2f}%" if diff is not None else "数据缺失"
        unit = "元/桶" if k == "sc" else "美元/桶"
        stamp = row.get("stamp", row["date"])[:16].replace("T", " ")
        table.append(
            f"| {NAMES[k]} {row.get('contract', '')} | {stamp} | {row['value']:.2f} {unit} | {row.get('prior', '—')} | {pct} | {src(k)} |"
        )
    out += [
        "\n".join(table),
        "日线可能仍在交易，换月也可能影响涨跌幅。带合约代码的是独立报价快照。上表不代表最终结算价。",
    ]
    for k, row in d.get("night_moves", {}).items():
        out.append(
            f"从 {row['start'][5:16].replace('T', ' ')} 到 {time:%m-%d %H:%M}，{NAMES[k]}同来源报价变化 {row['pct']:+.2f}%。这是两次采样的差异，不能代替交易日涨跌幅。"
        )
    if "fx" in valid:
        r = valid["fx"]
        out.append(f"{r['date']} {r['kind']}为 1 美元兑 {r['value']:.4f} 元。{src('fx')}")
    else:
        out.append(missing("fx"))
    out.append("## 全球供需")
    for k in ["brent", "wti"]:
        if k in valid:
            r = valid[k]
            out.append(f"{r['date']} {NAMES[k]} {r['value']:.2f} 美元/桶，属于历史现货。{src(k)}")
        else:
            out.append(missing(k))
    if "stock" in valid:
        r = valid["stock"]
        out.append(
            f"{r['date']} 美国商业原油库存（不含战略储备）{r['value'] / 10:,.1f} 万桶，较 {r['prior']} 变化 {(r['value'] - r['previous']) / 10:+,.1f} 万桶。{src('stock')}"
        )
    else:
        out.append(missing("stock"))
    if "build" in d:
        out.append(
            f"EIA 估计 {time.year} 年第四季度全球石油库存平均每天增加超过 {d['build']:g} 万桶。[展望]({d['urls']['steo']})"
        )
    else:
        out.append("全球库存展望数据缺失。")
    if "demand" in d:
        note = ""
        if "iea_release" in d:
            note = f"（在线读取失败，采用 {d['iea_release']['verified'][:10]} 核实的月报记录）"
        out.append(
            f"IEA 预计 2026 年第四季度石油需求同比每天减少 {d['demand']:g} 万桶{note}。[月报]({d['urls']['iea']})"
        )
    else:
        out.append("IEA 需求预测数据缺失。")
    if "consumption" in valid:
        r = valid["consumption"]
        out.append(f"EIA 表 3a（{r['date']} 测算）预计 {r['quarter']} 全球石油及其他液体燃料日均消费 "
                   f"{r['value']:,.0f} 万桶，上年同期 {r['year_ago']:,.0f} 万桶。与 IEA 口径不同。{src('consumption')}")
    if "production" in valid:
        r = valid["production"]
        out.append(
            f"EIA 在 {r['date']} 的测算中，预计 {r['quarter']} 参与 OPEC+ 协议的国家合计日产原油 {r['value']:,.0f} 万桶，上季度估计为 {r['previous']:,.0f} 万桶。不能据此确认减产执行情况。{src('production')}"
        )
    else:
        out.append(missing("production"))
    if "saudi" in valid:
        r = valid["saudi"]
        out.append(f"{r['month']} 沙特原油日产量 {r['value']:,.1f} 万桶。{src('saudi')}")
    else:
        out.append(missing("saudi"))
    out.append("## 中国大陆")
    if "cn" in d:
        month, p, z, v, q, w, u = d["cn"]
        out.append(
            f"{month}，规上工业原油产量 {p} 万吨，同比{z} {v}。加工量 {q} 万吨，同比{w} {u}。加工量反映炼厂用油，不能直接代表消费。[国家统计局]({d['urls']['statsdoc']})"
        )
    else:
        out.append("国内产量、加工量数据缺失。")
    if "imports" in valid:
        r = valid["imports"]
        out.append(
            f"{r['month']} 中国原油进口量 {r['value']:,.1f} 万吨。注意月份差异，不能直接与其他月份加工量相减。{src('imports')}"
        )
    else:
        out.append(missing("imports"))
    if "policy" in d:
        out.append(d["policy"] + f"。[发改委]({d['urls']['ndrcdoc']})")
    else:
        out.append("最近成品油调价公告数据缺失。")
    out.append("## 航运、制裁与新闻线索")
    if "shipping" in valid:
        r = valid["shipping"]
        out.append(
            f"{r['date']} 霍尔木兹海峡共记录 {r['total']} 艘次，其中油轮 {r['tankers']} 艘次。艘次无法直接换算成实际运油量。{src('shipping')}"
        )
    else:
        out.append(missing("shipping"))
    if "notices" in valid:
        r = valid["notices"]
        out.append(
            f"公告索引更新到 {r['date']}。{src('notices')}　"
            + (
                "近七日相关条目 " + "、".join(f"[{day} {topic}]({url})" for day, topic, url in r["links"])
                if r["links"]
                else "近七日未匹配到相关标题。"
            )
            + " 具体制裁对出口的影响数据缺失。"
        )
    else:
        out.append(missing("notices"))
    leads = list(d.get("leads", []))
    for key, t, url in d.get("news", []):
        for tag, pattern in [
            ("海峡与航运", "hormuz|tanker|red-sea|shipping"),
            ("供应设施", "refiner|attack|drone"),
            ("原油市场", "crude|oil-|opec"),
        ]:
            if re.search(pattern, url, re.IGNORECASE):
                leads.append([tag, t, url, key])
                break
    labels = {
        "wall": "华尔街见闻",
        "events.csv": "straits.live",
        "oilprice": "OilPrice",
        "eianews": "EIA",
    }
    links = []
    for key, provider in labels.items():
        subset = [x for x in leads if x[3] == key]
        for tag, t, url, _ in sorted(subset, key=lambda x: x[1], reverse=True)[:2]:
            links.append((t, f"- {t[5:16].replace('T', ' ')}　[{tag} · {provider}]({url})"))
    if links:
        out += [
            "以下为近 24 小时关键词匹配，可能涉及同一事件，未经核实不作为供应中断证据。",
            "\n".join(x[1] for x in sorted(links, reverse=True)),
        ]
    else:
        out.append("近期新闻数据缺失。")
    out.append("## 未来走势 · 条件判断")
    for market, move, medium in [
        (
            "全球",
            global_move,
            "若全球库存继续增加，油价可能承压。若运输中断导致实际出口减少，方向可能反转。"
            if "build" in d
            else "全球库存展望数据缺失，暂不判断。",
        ),
        (
            "中国大陆",
            cn_move,
            "若国际油价走低且人民币汇率稳定，进口成本可能下降。国内库存和下一轮汽柴油调价幅度数据缺失。"
            if "fx" in valid and "imports" in valid
            else "进口或汇率数据缺失，暂不判断。",
        ),
    ]:
        short = (
            "近期价格" + move + "，缺乏确认趋势持续的证据，暂不判断方向。"
            if move
            else "同口径价格数据缺失，暂不判断。"
        )
        out.append(f"**{market}**　1–3 天：{short} 1–3 个月：{medium}")
    notes = []
    for k, stamp in d.get("reused", {}).items():
        notes.append(
            {"cn": "国内产量", "policy": "发改委公告", "demand": "需求预测", "build": "全球库存展望"}[k]
            + "沿用 "
            + stamp[:16].replace("T", " ")
            + " 的快照"
        )
    for k, v in sorted(feeds.items()):
        if v.get("cached"):
            notes.append(NAMES[k] + "沿用 " + v["cached"][:16].replace("T", " ") + " 的快照")
        elif v.get("backup"):
            notes.append(
                NAMES[k] + "切换到 " + PROVIDERS[v["source"]] + ("（已过期）" if v.get("stale") else "")
            )
    if notes:
        out.append("**采集说明**　" + "。".join(notes) + "。")
    return "\n\n".join(out) + "\n"
