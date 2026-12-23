import csv
import io
import json
import re
from datetime import datetime

from .markets import number, observation


def jodi(text):
    # KTONS -> 万吨. KBD -> 万桶/日. Missing sentinels never become zeros.
    wanted = {("CN", "TOTIMPSB", "KTONS"): "imports", ("SA", "INDPROD", "KBD"): "saudi"}
    values = {}
    for r in csv.DictReader(io.StringIO(text)):
        key = wanted.get((r["REF_AREA"], r["FLOW_BREAKDOWN"], r["UNIT_MEASURE"]))
        if (
            key
            and r["ENERGY_PRODUCT"] == "CRUDEOIL"
            and re.fullmatch(r"\d+(\.\d+)?", r["OBS_VALUE"])
        ):
            month = r["TIME_PERIOD"]
            if month > values.get(key, {}).get("month", ""):
                values[key] = {
                    "month": month,
                    "value": number(r["OBS_VALUE"]) / 10,
                    "quality": r["ASSESSMENT_CODE"],
                }
    return values


def production(blob):
    from pypdf import PdfReader

    for page in PdfReader(io.BytesIO(blob)).pages[:10]:
        t = page.extract_text()
        if "Table 3d." not in t or "World Crude Oil Production (million barrels per day)" not in t:
            continue
        header = re.search(r"(?:Q1 Q2 Q3 Q4 ){3}(\d{4}) (\d{4}) (\d{4})", t)
        model = re.search(r"analysis for this report on ([A-Za-z]+ \d+, \d{4})", t)
        stamp = datetime.strptime(model[1], "%B %d, %Y")
        if tuple(map(int, header.groups())) != (stamp.year - 1, stamp.year, stamp.year + 1):
            raise ValueError("unknown table layout")
        row = next(x for x in t.splitlines() if x.startswith("OPEC+ total"))
        cols = re.findall(r"\d+\.\d+", row)
        if len(cols) != 15:
            raise ValueError("incomplete row")
        i = 4 + (stamp.month - 1) // 3
        return observation(
            str(stamp.date()),
            quarter=f"{stamp.year} Q{i - 3}",
            value=number(cols[i]) * 100,
            previous=number(cols[i - 1]) * 100,
        )
    raise ValueError("no Table 3d")


def imports_release(text):
    # This is a dated release. Never infer the reporting month from the run date.
    text = re.sub(r"\s+", "", re.sub("<[^>]+>", "", text))
    published = re.search(r"(\d{4})年(\d{1,2})月(\d{1,2})日", text)
    row = re.search(r"海关总署数据显示，中国(\d{1,2})月原油进口(\d+(?:\.\d+)?)万吨", text)
    if not published or not row or "新华财经" not in text:
        raise ValueError("unverified release")
    day = datetime(*map(int, published.groups())).date()
    if int(row[1]) != (day.month - 2) % 12 + 1:
        raise ValueError("unexpected month")
    month = f"{day.year - int(day.month == 1)}-{int(row[1]):02}"
    return observation(month + "-01", month=month, value=number(row[2]), released=str(day))


def verified_iea(url, now):
    """Use a checked monthly release only for the same issue during a transport outage."""
    from pathlib import Path

    path = Path(__file__).with_name("iea_release.json")
    try:
        r = json.loads(path.read_text(encoding="utf8"))
        if (
            r["source"] == url
            and r["issue"] == now.strftime("%Y-%m")
            and datetime.fromisoformat(r["published"])
            <= datetime.fromisoformat(r["verified"])
            <= now
            and r["metric"] == "global_oil_demand_yoy_decline_10k_bpd"
            and r["quarter"] == "2026 Q4"
            and number(r["value"])
        ):
            return r
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def consumption(blob):
    from pypdf import PdfReader

    for page in PdfReader(io.BytesIO(blob)).pages[:10]:
        text = page.extract_text()
        if "Table 3a." in text:
            return consumption_table(text)
    raise ValueError("no Table 3a")


def consumption_table(text):
    header = re.search(r"(?:Q1 Q2 Q3 Q4 ){3}(\d{4}) (\d{4}) (\d{4})", text)
    model = re.search(r"analysis for this report on ([A-Za-z]+ \d+, \d{4})", text)
    row = re.search(
        r"Consumption \(million barrels per day\)[^\n]*\nWorld total[ .]+([^\n]+)", text
    )
    if not header or not model or not row or "World Petroleum and Other Liquid Fuels" not in text:
        raise ValueError("unknown consumption layout")
    stamp = datetime.strptime(model[1], "%B %d, %Y")
    cols = row[1].split()
    if len(cols) != 15 or tuple(map(int, header.groups())) != (
        stamp.year - 1,
        stamp.year,
        stamp.year + 1,
    ):
        raise ValueError("invalid consumption columns")
    i = 4 + (stamp.month - 1) // 3
    return observation(
        str(stamp.date()),
        quarter=f"{stamp.year} Q{i - 3}",
        value=round(number(cols[i]) * 100, 2),
        year_ago=round(number(cols[i - 4]) * 100, 2),
    )


def transits(text, key):
    if key == "hormuz":
        body = json.loads(text)
        if "error" in body:
            raise ValueError("API " + str(int(body["error"]["code"])))
        rows = [
            x["attributes"] for x in body["features"] if "Hormuz" in x["attributes"]["portname"]
        ]
    elif key == "port_csv":
        rows = (
            r for r in csv.DictReader(text.splitlines()) if r.get("portname") == "Strait of Hormuz"
        )
    else:
        rows = csv.DictReader(text.splitlines())
    valid = [
        (x["date"].replace("/", "-"), int(x["n_tanker"]), int(x["n_total"]))
        for x in rows
        if str(x["n_tanker"]).isdigit()
        and str(x["n_total"]).isdigit()
        and int(x["n_tanker"]) <= int(x["n_total"])
    ]
    day, tankers, total = max(valid)
    return observation(day, tankers=tankers, total=total)
