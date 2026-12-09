#!/usr/bin/env python3
"""Open safety recalls for a make, model and year, from NHTSA's free public recalls API (US vehicles).

Usage:
    python3 recalls.py --make honda --model accord --year 2019 [--since YYYY-MM-DD] [--md]
    python3 recalls.py --file saved-response.json [--md]     (parse a response fetched another way)

Sends only make, model and year; never a VIN. NHTSA lists recalls by model, so a listed recall may
not cover this exact car: the owner confirms with their VIN on nhtsa.gov/recalls or with a dealer.
Prints JSON: {"count", "recalls": [{campaign, date, component, summary, consequence, remedy, parkIt,
parkOutside, ota}], "checkVin": url}. Exits 0 with {"error": ...} when the API can't be reached.
"""
import argparse
import json
import sys
import urllib.parse
import urllib.request
from datetime import date

API = "https://api.nhtsa.gov/recalls/recallsByVehicle?"
VIN_PAGE = "https://www.nhtsa.gov/recalls"


def parse_date(s):
    # NHTSA sends DD/MM/YYYY.
    try:
        dd, mm, yy = (int(x) for x in str(s).split("/"))
        return date(yy, mm, dd).isoformat()
    except (ValueError, TypeError):
        return None


def clean(text, limit=400):
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[: limit - 1].rsplit(" ", 1)[0] + "…"


def shape(raw, since=None):
    out = []
    for r in raw.get("results") or []:
        when = parse_date(r.get("ReportReceivedDate"))
        if since and when and when < since:
            continue
        out.append({"campaign": r.get("NHTSACampaignNumber"), "date": when, "component": clean(r.get("Component"), 120),
                    "summary": clean(r.get("Summary")), "consequence": clean(r.get("Consequence"), 250),
                    "remedy": clean(r.get("Remedy"), 300), "parkIt": bool(r.get("parkIt")),
                    "parkOutside": bool(r.get("parkOutSide")), "ota": bool(r.get("overTheAirUpdate"))})
    # Park-it and park-outside warnings first, then newest.
    out.sort(key=lambda x: (x["parkIt"] or x["parkOutside"], x["date"] or ""), reverse=True)
    return {"count": len(out), "recalls": out, "checkVin": VIN_PAGE}


def fetch(make, model, year):
    q = urllib.parse.urlencode({"make": make, "model": model, "modelYear": year})
    req = urllib.request.Request(API + q, headers={"User-Agent": "vehicle-manager-skill", "Accept": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=15).read().decode("utf-8"))


def markdown(rep, title):
    if "error" in rep:
        return f"Couldn't reach NHTSA ({rep['error']}). Check {VIN_PAGE} with the VIN.\n"
    if not rep["count"]:
        return f"No recalls listed for {title}. Confirm with the VIN at {VIN_PAGE}.\n"
    lines = [f"{rep['count']} recall(s) listed for {title} (by model; confirm with the VIN at {VIN_PAGE}):"]
    for r in rep["recalls"]:
        warn = " **Do not drive / park outside until fixed.**" if r["parkIt"] or r["parkOutside"] else ""
        ota = " Fixed by an over-the-air update." if r["ota"] else ""
        lines.append(f"- {r['component'].title()} ({r['campaign']}, {r['date']}): {r['summary']} Fix: {r['remedy']}{warn}{ota}")
    return "\n".join(lines) + "\n"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--make")
    p.add_argument("--model")
    p.add_argument("--year")
    p.add_argument("--file")
    p.add_argument("--since")
    p.add_argument("--md", action="store_true")
    a = p.parse_args(argv)
    title = " ".join(x for x in [a.year, a.make, a.model] if x) or "this vehicle"
    try:
        if a.file:
            with open(a.file, encoding="utf-8") as fh:
                raw = json.load(fh)
        elif a.make and a.model and a.year:
            raw = fetch(a.make, a.model, a.year)
        else:
            p.error("give --make, --model and --year, or --file")
        rep = shape(raw, a.since)
    except (OSError, ValueError) as e:
        rep = {"error": type(e).__name__, "checkVin": VIN_PAGE}
    print(markdown(rep, title) if a.md else json.dumps(rep, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
