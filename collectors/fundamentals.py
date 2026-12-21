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
        if key and r["ENERGY_PRODUCT"] == "CRUDEOIL" and re.fullmatch(r"\d+(\.\d+)?", r["OBS_VALUE"]):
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


def transits(text, key):
    if key == "hormuz":
        body = json.loads(text)
        if "error" in body:
            raise ValueError("API " + str(int(body["error"]["code"])))
        rows = [x["attributes"] for x in body["features"] if "Hormuz" in x["attributes"]["portname"]]
    else:
        rows = csv.DictReader(text.splitlines())
    valid = [
        (x["date"], int(x["n_tanker"]), int(x["n_total"]))
        for x in rows
        if str(x["n_tanker"]).isdigit()
        and str(x["n_total"]).isdigit()
        and int(x["n_tanker"]) <= int(x["n_total"])
    ]
    day, tankers, total = max(valid)
    return observation(day, tankers=tankers, total=total)
