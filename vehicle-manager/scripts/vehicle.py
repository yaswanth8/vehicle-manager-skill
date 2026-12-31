#!/usr/bin/env python3
"""Vehicle manager: service due by miles or months, renewals, fuel economy and running costs.

Usage:
    python3 vehicle.py garage.json [--today YYYY-MM-DD] [--md]
    python3 vehicle.py garage.json --ics garage.ics [--today YYYY-MM-DD]
    python3 vehicle.py --schedule gas|diesel|hybrid|ev [--unit mi|km]
    python3 vehicle.py garage.json --trip 1200 [--trip-days 10] [--vehicle accord] [--md]
        Road-trip check: services that fall due during the trip's miles or days, paperwork that
        expires before you're back, and fuel cost at the latest price and average economy.
    python3 vehicle.py garage.json --year 2026 [--md]
        Cost of ownership for a calendar year per vehicle: fuel, service, repairs, other, cost per mile.
    python3 vehicle.py garage.json --history accord [--md]
        Clean service and repair history for one vehicle (for a buyer, a warranty claim or a new shop).
    python3 vehicle.py garage.json --quote quote.json --vehicle accord [--md]
        A shop's quote against the log and schedule, line by line: due, not due yet, no record, or
        not on the schedule. quote.json is [{"item": "oil", "name": "Oil change", "price": 89}],
        "item" being a schedule id when the line matches one. It never says a repair isn't needed.

    python3 vehicle.py garage.json --plan [MONTHS] [--vehicle accord] [--md]
        The next 12 months of services grouped into as few shop visits as possible, with past prices.

garage.json is {"vehicles": [...], "log": [...], "settings": {...}} (the same records the dashboard keeps).

Report (JSON, or Markdown with --md):
  vehicles   each vehicle with its odometer brought up to date from the log (save these back)
  status     per vehicle: estimated odometer now, miles per day, every service item with its due
             mileage, due date and state (overdue / soon / ok / unknown), every renewal, fuel economy,
             cost per mile and spend by month
  remind     what needs saying: overdue or soon services, renewals in their lead window, a fuel
             economy drop, items with no service record, entries that look like typos (odometer
             going down or jumping, the same entry twice)

Rules (the dashboard uses the same ones):
  * A service is due at whichever comes first: last miles + everyMiles, or last date + everyMonths.
    The last time comes from the newest service log entry naming the item, else the item's own
    lastMiles / lastDate.
  * Today's odometer is the newest reading plus the average daily distance since then. The average
    comes from readings in the last 365 days spanning at least 14 days; else the vehicle's
    milesPerYear; else 12,000 mi (20,000 km) a year. It is labelled an estimate.
  * Fuel economy uses full-tank to full-tank: distance between two full fills over everything
    pumped after the first one. Partial fills (full: false) roll into the next full fill.
Only the Python standard library; reads only the file it is given.
"""
import argparse
import calendar
import json
import sys
from datetime import date, datetime, timedelta, timezone

LEAD = {"registration": 30, "insurance": 30, "inspection": 30, "emissions": 30, "warranty": 60,
        "lease": 90, "loan": 30, "parking-permit": 14, "toll-tag": 14, "other": 30}
RENEWAL_LABEL = {"registration": "Registration", "insurance": "Insurance", "inspection": "Safety inspection",
                 "emissions": "Emissions test", "warranty": "Warranty", "lease": "Lease end", "loan": "Loan payoff",
                 "parking-permit": "Parking permit", "toll-tag": "Toll tag", "other": "Renewal"}

# Conservative defaults for a modern car; the owner's manual always wins. Miles, months.
SCHEDULES = {
    "gas": [("oil", "Oil and filter change", 7500, 12), ("rotate", "Tire rotation", 7500, 12),
            ("air-filter", "Engine air filter", 30000, 36), ("cabin-filter", "Cabin air filter", 20000, 24),
            ("brake-fluid", "Brake fluid", None, 36), ("coolant", "Coolant", 100000, 120),
            ("spark-plugs", "Spark plugs", 100000, None), ("trans-fluid", "Transmission fluid", 60000, None),
            ("wipers", "Wiper blades", None, 12), ("battery", "12V battery test", None, 36),
            ("brakes", "Brake inspection", 15000, 12)],
    "diesel": [("oil", "Oil and filter change", 7500, 12), ("fuel-filter", "Fuel filter", 15000, 24),
               ("rotate", "Tire rotation", 7500, 12), ("air-filter", "Engine air filter", 30000, 36),
               ("cabin-filter", "Cabin air filter", 20000, 24), ("def", "DEF top-up check", 5000, 6),
               ("brake-fluid", "Brake fluid", None, 36), ("coolant", "Coolant", 100000, 120),
               ("trans-fluid", "Transmission fluid", 60000, None), ("wipers", "Wiper blades", None, 12),
               ("battery", "12V battery test", None, 36), ("brakes", "Brake inspection", 15000, 12)],
    "hybrid": [("oil", "Oil and filter change", 10000, 12), ("rotate", "Tire rotation", 7500, 12),
               ("air-filter", "Engine air filter", 30000, 36), ("cabin-filter", "Cabin air filter", 20000, 24),
               ("brake-fluid", "Brake fluid", None, 36), ("coolant", "Coolant (engine and inverter)", 100000, 120),
               ("spark-plugs", "Spark plugs", 120000, None), ("hv-filter", "Hybrid battery fan filter", 30000, 24),
               ("wipers", "Wiper blades", None, 12), ("battery", "12V battery test", None, 36),
               ("brakes", "Brake inspection", 15000, 12)],
    "ev": [("rotate", "Tire rotation", 7500, 12), ("cabin-filter", "Cabin air filter", 20000, 24),
           ("brake-fluid", "Brake fluid check", None, 24), ("brakes", "Brake clean and lube", 12500, 12),
           ("coolant", "Battery coolant check", None, 48), ("wipers", "Wiper blades", None, 12),
           ("battery", "12V battery test", None, 36), ("ac-desiccant", "A/C desiccant", None, 72)],
}
KM = 1.609344


def d(s):
    if not s:
        return None
    try:
        return date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


def add_months(x, n):
    m = x.month - 1 + n
    y, m = x.year + m // 12, m % 12 + 1
    return date(y, m, min(x.day, calendar.monthrange(y, m)[1]))


def num(v):
    try:
        f = float(v)
        return f if f == f else None
    except (TypeError, ValueError):
        return None


def unit_of(v, settings):
    return (v.get("unit") or settings.get("unit") or "mi").lower()


def schedule(kind, unit="mi"):
    out = []
    for sid, name, miles, months in SCHEDULES.get(kind, SCHEDULES["gas"]):
        if miles and unit == "km":
            miles = int(round(miles * KM / 1000.0) * 1000)
        out.append({"id": sid, "name": name, "everyMiles": miles, "everyMonths": months, "lastMiles": None, "lastDate": None})
    return out


def readings(v, log):
    r = []
    if num(v.get("odometer")) is not None and d(v.get("odometerDate")):
        r.append((d(v["odometerDate"]), num(v["odometer"])))
    for e in log:
        if num(e.get("odometer")) is not None and d(e.get("date")):
            r.append((d(e["date"]), num(e["odometer"])))
    r.sort()
    # skip typos (going down, or an impossible jump) so one bad entry can't move every due date; oddities() names them
    top, kept = (1600 if (v.get("unit") or "mi").lower() == "km" else 1000), r[:1]
    for x in r[1:]:
        if 0 <= x[1] - kept[-1][1] <= top * max(1, (x[0] - kept[-1][0]).days):
            kept.append(x)
    return kept


def rate(v, r, today, unit):
    recent = [x for x in r if (today - x[0]).days <= 365]
    if len(recent) >= 2:
        span = (recent[-1][0] - recent[0][0]).days
        dist = max(x[1] for x in recent) - min(x[1] for x in recent)
        if span >= 14 and dist >= 0:
            return dist / span, "readings"
    per_year = num(v.get("milesPerYear")) or (20000 if unit == "km" else 12000)
    return per_year / 365.0, "milesPerYear" if num(v.get("milesPerYear")) else "default"


def odometer_on(r, day):
    """Odometer on a date, between or just past the readings we have, or None."""
    before, after = [x for x in r if x[0] <= day], [x for x in r if x[0] >= day]
    if not before or not after:
        return None
    (d0, m0), (d1, m1) = before[-1], after[0]
    return m0 if d0 == d1 else round(m0 + (m1 - m0) * (day - d0).days / (d1 - d0).days)


def oddities(v, log, unit):
    """Entries that look like typos: they would throw off every due date and the fuel economy."""
    out = []
    rows = sorted(((d(e.get("date")), num(e.get("odometer")), e) for e in log if d(e.get("date")) and num(e.get("odometer")) is not None), key=lambda x: (x[0], x[1]))
    if num(v.get("odometer")) is not None and d(v.get("odometerDate")):
        rows = sorted(rows + [(d(v["odometerDate"]), num(v["odometer"]), {})], key=lambda x: (x[0], x[1]))
    top = 1600 if unit == "km" else 1000
    for (d0, m0, _), (d1, m1, _) in zip(rows, rows[1:]):
        if m1 < m0:
            out.append(f"odometer goes down: {m0:,.0f} on {d0} then {m1:,.0f} on {d1}")
        elif m1 - m0 > top * max(1, (d1 - d0).days):
            out.append(f"odometer jumps {m1 - m0:,.0f} {unit} in {max(1, (d1 - d0).days)} day(s): {m0:,.0f} on {d0} then {m1:,.0f} on {d1}")
    seen = set()
    for e in log:
        key = (e.get("date"), e.get("kind"), num(e.get("odometer")), num(e.get("cost")), num(e.get("qty")), str(e.get("items")))
        if key in seen and (num(e.get("cost")) or num(e.get("qty"))):
            out.append(f"same {e.get('kind')} entry twice on {e.get('date')}")
        seen.add(key)
    return out


def service_status(v, log, now_miles, per_day, today, settings):
    rm, rd = num(settings.get("remindMiles")), num(settings.get("remindDays"))
    rm = rm if rm is not None else (800 if unit_of(v, settings) == "km" else 500)
    rd = int(rd if rd is not None else 30)
    out = []
    for it in v.get("schedule") or []:
        if it.get("status") == "archived":
            continue
        last_m, last_d = num(it.get("lastMiles")), d(it.get("lastDate"))
        for e in log:
            if e.get("kind") in ("service", "repair") and it.get("id") in (e.get("items") or []):
                ed = d(e.get("date"))
                if ed and (last_d is None or ed >= last_d):
                    last_d = ed
                    last_m = num(e.get("odometer"))
                    if last_m is None:  # logged without mileage: read it off the readings around that day
                        last_m = odometer_on(readings(v, log), ed)
        every_m, every_mo = num(it.get("everyMiles")), int(num(it.get("everyMonths")) or 0) or None
        s = {"id": it.get("id"), "name": it.get("name"), "lastMiles": last_m, "lastDate": last_d.isoformat() if last_d else None,
             "dueMiles": None, "dueDate": None, "milesLeft": None, "daysLeft": None, "projected": None, "state": "unknown"}
        if last_m is not None and every_m:
            s["dueMiles"] = round(last_m + every_m)
            s["milesLeft"] = round(s["dueMiles"] - now_miles)
            s["projected"] = (today + timedelta(days=max(0, s["milesLeft"]) / per_day if per_day > 0 else 3650)).isoformat()
        if last_d and every_mo:
            due = add_months(last_d, every_mo)
            s["dueDate"], s["daysLeft"] = due.isoformat(), (due - today).days
        known = [x for x in (s["milesLeft"], s["daysLeft"]) if x is not None]
        if known:
            if (s["milesLeft"] is not None and s["milesLeft"] <= 0) or (s["daysLeft"] is not None and s["daysLeft"] < 0):
                s["state"] = "overdue"
            elif (s["milesLeft"] is not None and s["milesLeft"] <= rm) or (s["daysLeft"] is not None and s["daysLeft"] <= rd):
                s["state"] = "soon"
            else:
                s["state"] = "ok"
        dates = [x for x in (s["dueDate"], s["projected"]) if x]
        s["dueBy"] = min(dates) if dates else None
        out.append(s)
    order = {"overdue": 0, "soon": 1, "unknown": 3, "ok": 2}
    out.sort(key=lambda s: (order[s["state"]], s["dueBy"] or "9999"))
    return out


def renewal_status(v, now_miles, today):
    out = []
    for r in v.get("renewals") or []:
        if r.get("status") in ("done", "archived"):
            continue
        exp = d(r.get("due"))
        lead = int(num(r.get("leadDays")) or LEAD.get(r.get("type"), 30))
        s = {"id": r.get("id"), "type": r.get("type"), "name": r.get("name") or RENEWAL_LABEL.get(r.get("type"), "Renewal"),
             "due": exp.isoformat() if exp else None, "leadDays": lead, "startBy": None, "daysLeft": None,
             "dueMiles": num(r.get("dueMiles")), "milesLeft": None, "state": "ok", "status": r.get("status") or "active"}
        if exp:
            start = exp - timedelta(days=lead)
            s["startBy"], s["daysLeft"] = start.isoformat(), (exp - today).days
            if s["daysLeft"] < 0:
                s["state"] = "expired"
            elif today >= start:
                s["state"] = "act"
            elif (start - today).days <= 30:
                s["state"] = "plan"
        if s["dueMiles"] is not None:
            s["milesLeft"] = round(s["dueMiles"] - now_miles)
            if s["milesLeft"] <= 0:
                s["state"] = "expired"
            elif s["milesLeft"] <= 1000 and s["state"] in ("ok", "plan"):
                s["state"] = "act"
        if s["status"] == "renewing" and s["state"] != "expired":
            s["state"] = "renewing"
        out.append(s)
    order = {"expired": 0, "act": 1, "renewing": 2, "plan": 3, "ok": 4}
    out.sort(key=lambda s: (order[s["state"]], s["due"] or "9999"))
    return out


def fuel_stats(v, log, today, settings):
    unit = unit_of(v, settings)
    vol = (v.get("volume") or ("kWh" if v.get("fuel") == "ev" else settings.get("volume") or ("L" if unit == "km" else "gal")))
    fills = sorted([e for e in log if e.get("kind") == "fuel" and num(e.get("qty"))], key=lambda e: (e.get("date") or "", num(e.get("odometer")) or 0))
    segs, prev, pumped, cost = [], None, 0.0, 0.0
    for e in fills:
        odo = num(e.get("odometer"))
        if prev is not None:
            pumped += num(e["qty"])
            cost += num(e.get("cost")) or 0.0
        full = e.get("full", True) is not False
        if full and odo is not None:
            if prev is not None and odo > prev[0] and pumped > 0:
                segs.append({"date": e.get("date"), "dist": odo - prev[0], "qty": pumped, "cost": cost})
            prev, pumped, cost = (odo, e.get("date")), 0.0, 0.0
    lower_better = vol == "L" or (vol == "kWh" and unit == "km")

    def econ(dist, qty):
        if lower_better:
            return round(qty / dist * 100, 1)  # L/100 km or kWh/100 km
        return round(dist / qty, 2 if vol == "kWh" else 1)

    label = {("mi", "gal"): "mpg", ("km", "L"): "L/100 km", ("mi", "kWh"): "mi/kWh", ("km", "kWh"): "kWh/100 km",
             ("km", "gal"): "km/gal", ("mi", "L"): "mi/L"}.get((unit, vol), f"{unit}/{vol}")
    out = {"unit": label, "lowerIsBetter": lower_better, "fills": len(fills), "segments": [], "last": None, "average": None,
           "trendPct": None, "drop": False, "costPerDistance": None, "pricePerUnit": None, "spend30": 0.0}
    for s in segs:
        out["segments"].append({"date": s["date"], "economy": econ(s["dist"], s["qty"]), "dist": round(s["dist"])})
    if segs:
        out["last"] = out["segments"][-1]["economy"]
        out["average"] = econ(sum(s["dist"] for s in segs), sum(s["qty"] for s in segs))
        costed = [s for s in segs if s["cost"] > 0]
        if costed:
            out["costPerDistance"] = round(sum(s["cost"] for s in costed) / sum(s["dist"] for s in costed), 3)
        if len(segs) >= 4:
            recent, before = segs[-3:], segs[:-3]
            r_e = econ(sum(s["dist"] for s in recent), sum(s["qty"] for s in recent))
            b_e = econ(sum(s["dist"] for s in before), sum(s["qty"] for s in before))
            pct = round((r_e - b_e) / b_e * 100, 1)
            out["trendPct"] = pct
            out["drop"] = (pct >= 15) if lower_better else (pct <= -15)
    priced = [e for e in fills if num(e.get("cost"))]
    if priced:
        out["pricePerUnit"] = round(num(priced[-1]["cost"]) / num(priced[-1]["qty"]), 3)
    for e in fills:
        ed, c = d(e.get("date")), num(e.get("cost")) or 0.0
        if ed and 0 <= (today - ed).days < 30:
            out["spend30"] += c
    out["spend30"] = round(out["spend30"], 2)
    return out


def costs(log, today):
    by_month, by_kind, year = {}, {}, 0.0
    for e in log:
        ed, c = d(e.get("date")), num(e.get("cost"))
        if not ed or not c:
            continue
        if (today - ed).days < 365 and ed <= today:
            year += c
            k = e.get("kind") or "other"
            by_kind[k] = round(by_kind.get(k, 0) + c, 2)
        if (today.year - ed.year) * 12 + today.month - ed.month < 6 and ed <= today:
            key = ed.strftime("%Y-%m")
            by_month[key] = round(by_month.get(key, 0) + c, 2)
    return {"last12": round(year, 2), "byKind": by_kind, "byMonth": dict(sorted(by_month.items()))}


def report(data, today):
    settings = data.get("settings") or {}
    log_all = data.get("log") or []
    vehicles, status, remind = [], [], []
    for v in data.get("vehicles") or []:
        v = dict(v)
        if v.get("status") in ("sold", "archived"):
            vehicles.append(v)
            continue
        vid = v.get("id") or v.get("name")
        log = [e for e in log_all if e.get("vehicle") == vid]
        unit = unit_of(v, settings)
        r = readings(v, log)
        per_day, source = rate(v, r, today, unit)
        if r:
            last_d, last_m = r[-1][0], max(x[1] for x in r)
            v["odometer"], v["odometerDate"] = round(last_m), last_d.isoformat()
            now = last_m + per_day * max(0, (today - last_d).days)
        else:
            last_d, now = None, None
        st = {"id": vid, "name": v.get("name"), "unit": unit, "odometer": v.get("odometer"), "odometerDate": v.get("odometerDate"),
              "estimatedNow": round(now) if now is not None else None, "estimated": bool(last_d and last_d < today),
              "perDay": round(per_day, 1), "rateFrom": source, "currency": v.get("currency") or settings.get("currency") or "USD"}
        st["service"] = service_status(v, log, now, per_day, today, settings) if now is not None else []
        st["renewals"] = renewal_status(v, now if now is not None else 0, today)
        st["fuel"] = fuel_stats(v, log, today, settings)
        st["costs"] = costs(log, today)
        st["oddities"] = oddities(v, log, unit)
        remind += [{"vehicle": v.get("name"), "what": x, "why": "looks like a typo"} for x in st["oddities"]]
        if now is None:
            remind.append({"vehicle": v.get("name"), "what": "odometer", "why": "no odometer reading yet"})
        if last_d and (today - last_d).days > 60:
            remind.append({"vehicle": v.get("name"), "what": "odometer", "why": f"last reading {(today - last_d).days} days ago; ask for a fresh one"})
        for s in st["service"]:
            if s["state"] in ("overdue", "soon"):
                remind.append({"vehicle": v.get("name"), "what": s["name"], "why": s["state"], "dueMiles": s["dueMiles"], "dueDate": s["dueDate"],
                               "milesLeft": s["milesLeft"], "daysLeft": s["daysLeft"]})
        unknown = [s["name"] for s in st["service"] if s["state"] == "unknown"]
        if unknown:
            remind.append({"vehicle": v.get("name"), "what": ", ".join(unknown), "why": "no service record"})
        for s in st["renewals"]:
            if s["state"] in ("expired", "act"):
                remind.append({"vehicle": v.get("name"), "what": s["name"], "why": s["state"], "due": s["due"], "daysLeft": s["daysLeft"], "milesLeft": s["milesLeft"]})
        if st["fuel"]["drop"]:
            remind.append({"vehicle": v.get("name"), "what": "fuel economy", "why": f"down {abs(st['fuel']['trendPct'])}% over the last 3 fills"})
        vehicles.append(v)
        status.append(st)
    order = {"looks like a typo": -1, "expired": 0, "overdue": 0, "act": 1, "soon": 1}
    remind.sort(key=lambda x: order.get(x["why"], 2))
    return {"today": today.isoformat(), "vehicles": vehicles, "status": status, "remind": remind}


def pick(rep, vid):
    st = rep["status"]
    if vid:
        st = [s for s in st if s["id"] == vid or (s.get("name") or "").lower() == vid.lower()]
    return st


def trip(rep, miles, days, vid=None):
    out = []
    today = d(rep["today"])
    for st in pick(rep, vid):
        now = st["estimatedNow"] or 0
        back = today + timedelta(days=days)
        svc = [{"name": s["name"], "state": s["state"], "dueMiles": s["dueMiles"], "dueDate": s["dueDate"],
                "when": "overdue now" if s["state"] == "overdue" else
                        (f"at about mile {round(s['milesLeft'])} of the trip" if s["milesLeft"] is not None and s["milesLeft"] <= miles
                         else f"on {s['dueDate']}, during the trip")}
               for s in st["service"] if s["state"] == "overdue"
               or (s["milesLeft"] is not None and s["milesLeft"] <= miles)
               or (s["dueDate"] and d(s["dueDate"]) <= back)]
        papers = [{"name": r["name"], "due": r["due"], "state": r["state"]} for r in st["renewals"]
                  if r["state"] == "expired" or (r["due"] and d(r["due"]) <= back)
                  or (r["milesLeft"] is not None and r["milesLeft"] <= miles)]
        f = st["fuel"]
        fuel_cost = None
        if f["average"] and f["pricePerUnit"]:
            qty = miles * f["average"] / 100 if f["lowerIsBetter"] else miles / f["average"]
            fuel_cost = round(qty * f["pricePerUnit"], 2)
        out.append({"vehicle": st["name"], "currency": st["currency"], "unit": st["unit"], "miles": miles, "days": days,
                    "service": svc, "paperwork": papers, "fuelCost": fuel_cost, "noRecord": [s["name"] for s in st["service"] if s["state"] == "unknown" and s["id"] in ("oil", "brakes", "rotate", "coolant", "battery")],
                    "ready": not svc and not papers})
    return out


def trip_md(rows):
    lines = []
    for t in rows:
        lines.append(f"**{t['vehicle']}**, {t['miles']:,} {t['unit']} over {t['days']} days: "
                     + (("nothing else comes due." if t["noRecord"] else "ready to go.") if t["ready"] else "sort these out first."))
        lines += [f"- {s['name']}: {s['when']}" for s in t["service"]]
        lines += [f"- {r['name']}: {'expired' if r['state'] == 'expired' else 'expires ' + human(r['due'])} before you're back" for r in t["paperwork"]]
        if t["noRecord"]:
            lines.append(f"No record, so check before you go: {', '.join(t['noRecord'])}.")
        if t["fuelCost"] is not None:
            lines.append(f"Fuel: about {money(t['fuelCost'], t['currency'])} at your latest price and average economy.")
        lines.append("Before any long drive: tire pressure (and spare), tread, lights, wipers and washer fluid.")
    return "\n".join(lines)


def plan(data, rep, months=12, vid=None):
    """The next year of services grouped into as few shop visits as possible, with what each cost last time."""
    today, out = d(rep["today"]), []
    end = add_months(today, months)
    for st in pick(rep, vid):
        v = next(x for x in rep["vehicles"] if (x.get("id") or x.get("name")) == st["id"])
        every = {i.get("id"): i for i in v.get("schedule") or []}
        log = [e for e in data.get("log") or [] if e.get("vehicle") == st["id"]]
        due = []
        for s in st["service"]:
            if not s["dueBy"]:
                continue
            solo = [e for e in log if e.get("items") == [s["id"]] and num(e.get("cost")) and d(e.get("date"))]
            past = num(max(solo, key=lambda e: d(e["date"]))["cost"]) if solo else None
            i = every.get(s["id"], {})
            gaps = [x for x in ((num(i.get("everyMiles")) or 0) / st["perDay"] if st["perDay"] else 0, (num(i.get("everyMonths")) or 0) * 30.4) if x]
            when = max(d(s["dueBy"]), today)
            while when <= end:
                due.append((when, s["name"], past))
                if not gaps or min(gaps) < 14:
                    break
                when += timedelta(days=round(min(gaps)))
        due.sort(key=lambda x: x[0])
        visits = []
        for when, name, past in due:  # anything due within 6 weeks of a visit is done at that visit, never later than due
            if visits and (when - d(visits[-1]["date"])).days <= 42:
                if name not in [w["name"] for w in visits[-1]["work"]]:
                    visits[-1]["work"].append({"name": name, "lastCost": past})
            else:
                visits.append({"date": when.isoformat(), "work": [{"name": name, "lastCost": past}]})
        known = [w["lastCost"] for x in visits for w in x["work"] if w["lastCost"]]
        out.append({"vehicle": st["name"], "currency": st["currency"], "months": months, "visits": visits, "knownCost": round(sum(known), 2),
                    "unpriced": sum(1 for x in visits for w in x["work"] if not w["lastCost"]), "noRecord": [s["name"] for s in st["service"] if s["state"] == "unknown"]})
    return out


def plan_md(rows):
    out = []
    for p in rows:
        out.append(f"**{p['vehicle']}**, next {p['months']} months: {len(p['visits'])} visit{'s' if len(p['visits']) != 1 else ''}")
        for x in p["visits"]:
            out.append(f"- By {human(x['date'])}: " + ", ".join(w["name"] + (f" ({money(w['lastCost'], p['currency'])} last time)" if w["lastCost"] else "") for w in x["work"]))
        if p["knownCost"]:
            out.append(f"About {money(p['knownCost'], p['currency'])} at your past prices" + (f", plus {p['unpriced']} item(s) with no past price." if p["unpriced"] else "."))
        if p["noRecord"]:
            out.append(f"Not planned, no record: {', '.join(p['noRecord'])}.")
    return "\n".join(out)


def quote(data, rep, lines, vid):
    st = pick(rep, vid)
    if len(st) != 1:
        sys.exit("say which vehicle with --vehicle: " + ", ".join(str(s["id"]) for s in rep["status"]))
    st = st[0]
    log = [e for e in data.get("log") or [] if e.get("vehicle") == st["id"]]
    out, totals = [], {}
    for q in lines.get("lines", []) if isinstance(lines, dict) else lines:
        name = q.get("name") or q.get("item") or "?"
        keys = {str(q.get("item") or "").lower(), str(name).lower()}
        s = next((s for s in st["service"] if str(s["id"]).lower() in keys or str(s["name"]).lower() in keys), None)
        # a past price only counts when that visit did nothing else
        solo = [e for e in log if s and e.get("items") == [s["id"]] and num(e.get("cost")) and d(e.get("date"))]
        past = num(max(solo, key=lambda e: d(e["date"]))["cost"]) if solo else None
        verdict = {"overdue": "due", "soon": "due", "ok": "not due", "unknown": "no record"}[s["state"]] if s else "not on schedule"
        price = num(q.get("price"))
        totals[verdict] = round(totals.get(verdict, 0) + (price or 0), 2)
        if s and not q.get("name"):
            name = s["name"]
        out.append({"name": name, "price": price, "verdict": verdict, "lastDate": s and s["lastDate"], "lastMiles": s and s["lastMiles"],
                    "dueMiles": s and s["dueMiles"], "dueDate": s and s["dueDate"], "paidBefore": past})
    return {"vehicle": st["name"], "unit": st["unit"], "currency": st["currency"], "lines": out, "totals": totals,
            "total": round(sum(totals.values()), 2)}


def quote_md(r):
    u, cur = r["unit"], r["currency"]
    at = lambda miles, day: " / ".join(x for x in (f"{miles:,.0f} {u}" if miles is not None else "", human(day) if day else "") if x)
    out = [f"**{r['vehicle']}** quote, {money(r['total'], cur)}", "", "| Line | Price | Verdict | Why |", "|---|---:|---|---|"]
    for x in r["lines"]:
        due, last = at(x["dueMiles"], x["dueDate"]), at(x["lastMiles"], x["lastDate"])
        why = {"due": f"due {due}" + (", whichever is first" if " / " in due else ""), "not due": f"last done {last}; next {due}",
               "no record": "never logged; ask when it was last done",
               "not on schedule": "ask what they found, and to see it"}[x["verdict"]]
        why += f"; you paid {money(x['paidBefore'], cur)} last time" if x["paidBefore"] else ""
        out.append(f"| {x['name']} | {money(x['price'], cur)} | {x['verdict']} | {why} |")
    return "\n".join(out + ["", "By verdict: " + ", ".join(f"{k} {money(v, cur)}" for k, v in r["totals"].items()) + "."])


def year_costs(data, rep, year):
    out = []
    by_id = {(v.get("id") or v.get("name")): v for v in rep["vehicles"]}
    for vid, v in by_id.items():
        log = [e for e in data.get("log") or [] if e.get("vehicle") == vid and (e.get("date") or "").startswith(str(year))]
        kinds = {}
        for e in log:
            c = num(e.get("cost"))
            if c:
                k = {"service": "service", "repair": "repairs", "fuel": "fuel"}.get(e.get("kind"), "other")
                kinds[k] = round(kinds.get(k, 0) + c, 2)
        odo = sorted(num(e.get("odometer")) for e in log if num(e.get("odometer")) is not None)
        dist = round(odo[-1] - odo[0]) if len(odo) >= 2 else None
        total = round(sum(kinds.values()), 2)
        out.append({"vehicle": v.get("name"), "year": str(year), "currency": v.get("currency") or (data.get("settings") or {}).get("currency") or "USD",
                    "total": total, "byKind": kinds, "distance": dist, "unit": unit_of(v, data.get("settings") or {}),
                    "perDistance": round(total / dist, 3) if dist else None})
    return out


def history(data, rep, vid):
    st = pick(rep, vid)
    if not st:
        sys.exit(f"no vehicle {vid!r}")
    st = st[0]
    names = {it.get("id"): it.get("name") for v in rep["vehicles"] if (v.get("id") or v.get("name")) == st["id"] for it in v.get("schedule") or []}
    rows = sorted((e for e in data.get("log") or [] if e.get("vehicle") == st["id"] and e.get("kind") in ("service", "repair")),
                  key=lambda e: e.get("date") or "")
    return {"vehicle": st["name"], "unit": st["unit"], "currency": st["currency"], "odometer": st["odometer"],
            "entries": [{"date": e.get("date"), "odometer": num(e.get("odometer")), "kind": e.get("kind"),
                         "work": ", ".join([names.get(i, i) for i in e.get("items") or []] + ([e["notes"]] if e.get("notes") else [])),
                         "shop": e.get("shop"), "cost": num(e.get("cost"))} for e in rows]}


def money(x, cur):
    if x is None:
        return "-"
    sym = {"USD": "$", "EUR": "€", "GBP": "£", "INR": "₹", "CAD": "CA$", "AUD": "A$"}.get(cur)
    return f"{sym}{x:,.2f}" if sym else f"{x:,.2f} {cur}"


def human(iso):
    x = d(iso)
    return f"{x:%b} {x.day}, {x.year}" if x else "-"


def markdown(rep):
    lines = []
    for st in rep["status"]:
        u = st["unit"]
        odo = f"{st['estimatedNow']:,} {u}" if st["estimatedNow"] is not None else "unknown"
        est = f" (estimated from {st['odometer']:,} on {human(st['odometerDate'])}, ~{st['perDay']:g} {u}/day)" if st["estimated"] else ""
        lines.append(f"## {st['name']}: {odo}{est}")
        due = [s for s in st["service"] if s["state"] in ("overdue", "soon")]
        if due:
            lines += ["", "| Service | Due | Left | |", "|---|---|---|---|"]
            for s in due:
                when = " or ".join(x for x in [f"{s['dueMiles']:,} {u}" if s["dueMiles"] else "", human(s["dueDate"]) if s["dueDate"] else ""] if x)
                left = ", ".join(x for x in [f"{s['milesLeft']:,} {u}" if s["milesLeft"] is not None else "", f"{s['daysLeft']} days" if s["daysLeft"] is not None else ""] if x)
                lines.append(f"| {s['name']} | {when} | {left} | {s['state']} |")
        nxt = [s for s in st["service"] if s["state"] == "ok"][:3]
        if nxt:
            lines.append("")
            lines.append("Next up: " + "; ".join(f"{s['name']} around {human(s['dueBy'])}" for s in nxt) + ".")
        unk = [s["name"] for s in st["service"] if s["state"] == "unknown"]
        if unk:
            lines.append(f"No record yet: {', '.join(unk)}.")
        for r in st["renewals"]:
            if r["state"] in ("expired", "act", "plan", "renewing"):
                msg = {"expired": "has expired", "act": "start now", "plan": f"start by {human(r['startBy'])}", "renewing": "renewal in progress"}[r["state"]]
                when = human(r["due"]) if r["due"] else "at {:,.0f} {}".format(r["dueMiles"], u)
                lines.append(f"- {r['name']}: due {when}, {msg}.")
        f = st["fuel"]
        if f["average"] is not None:
            t = f" Trend {f['trendPct']:+g}% over the last 3 fills." if f["trendPct"] is not None else ""
            cpd = f", fuel {money(f['costPerDistance'], st['currency'])}/{u}" if f["costPerDistance"] else ""
            lines.append(f"\nFuel: last {f['last']} {f['unit']}, average {f['average']} {f['unit']}{cpd}, {money(f['spend30'], st['currency'])} in the last 30 days.{t}")
        lines += [f"- Check this entry: {x}." for x in st["oddities"]]
        lines.append("")
    if not rep["status"]:
        lines.append("No vehicles yet.")
    return "\n".join(lines).rstrip() + "\n"


def ics(rep, today):
    out = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//vehicle-manager//EN", "CALSCALE:GREGORIAN"]
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    def ev(uid, day, title, desc, alarm_days):
        x = d(day)
        if not x or x < today - timedelta(days=1):
            return
        out.extend(["BEGIN:VEVENT", f"UID:{uid}@vehicle-manager", f"DTSTAMP:{stamp}", f"DTSTART;VALUE=DATE:{x:%Y%m%d}",
                    f"DTEND;VALUE=DATE:{x + timedelta(days=1):%Y%m%d}", "SUMMARY:" + title.replace(",", "\\,"),
                    "DESCRIPTION:" + desc.replace(",", "\\,"), "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:" + title.replace(",", "\\,"),
                    f"TRIGGER:-P{alarm_days}D", "END:VALARM", "END:VEVENT"])

    for st in rep["status"]:
        for r in st["renewals"]:
            if r["due"]:
                ev(f"{st['id']}-{r['id']}-start", r["startBy"], f"Start: {st['name']} {r['name']}", f"{r['name']} due {human(r['due'])}", 1)
                ev(f"{st['id']}-{r['id']}-due", r["due"], f"{st['name']} {r['name']} due", "Renew before this date.", 3)
        for s in st["service"]:
            if s["dueBy"] and s["state"] != "unknown":
                why = f"due at {s['dueMiles']:,} {st['unit']}" if s["dueMiles"] else "due by date"
                ev(f"{st['id']}-{s['id']}", s["dueBy"], f"{st['name']}: {s['name']}", f"{why} (date is an estimate when based on miles)", 7)
    out.append("END:VCALENDAR")
    return "\r\n".join(out) + "\r\n"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("file", nargs="?")
    p.add_argument("--today")
    p.add_argument("--md", action="store_true")
    p.add_argument("--ics")
    p.add_argument("--schedule", choices=sorted(SCHEDULES))
    p.add_argument("--unit", choices=["mi", "km"], default="mi")
    p.add_argument("--trip", type=float)
    p.add_argument("--trip-days", type=int, default=7)
    p.add_argument("--vehicle")
    p.add_argument("--year")
    p.add_argument("--history")
    p.add_argument("--quote")
    p.add_argument("--plan", type=int, nargs="?", const=12, metavar="MONTHS")
    a = p.parse_args(argv)
    if a.schedule:
        print(json.dumps(schedule(a.schedule, a.unit), indent=1))
        return 0
    if not a.file:
        p.error("give the garage JSON file, or --schedule")
    today = d(a.today) or date.today()
    with open(a.file, encoding="utf-8") as fh:
        data = json.load(fh)
    rep = report(data, today)
    if a.quote:
        with open(a.quote, encoding="utf-8") as fh:
            r = quote(data, rep, json.load(fh), a.vehicle)
        print(quote_md(r) if a.md else json.dumps(r, indent=1))
        return 0
    if a.plan:
        r = plan(data, rep, a.plan, a.vehicle)
        print(plan_md(r) if a.md else json.dumps(r, indent=1))
        return 0
    if a.trip:
        r = trip(rep, a.trip, a.trip_days, a.vehicle)
        print(trip_md(r) if a.md else json.dumps(r, indent=1))
        return 0
    if a.year:
        r = year_costs(data, rep, a.year)
        if a.md:
            print("\n".join(f"**{y['vehicle']}** {y['year']}: {money(y['total'], y['currency'])}"
                            + (" (" + ", ".join(f"{k} {money(c, y['currency'])}" for k, c in sorted(y["byKind"].items(), key=lambda kv: -kv[1])) + ")" if y["byKind"] else "")
                            + (f", {y['distance']:,} {y['unit']} driven, {money(y['perDistance'], y['currency'])} per {y['unit']}" if y["perDistance"] else "")
                            for y in r) or "No vehicles.")
        else:
            print(json.dumps(r, indent=1))
        return 0
    if a.history:
        h = history(data, rep, a.history)
        if a.md:
            lines = [f"**{h['vehicle']}** service history ({h['odometer']:,} {h['unit']} at last reading)" if h["odometer"] else f"**{h['vehicle']}** service history",
                     "", f"| Date | {h['unit']} | Work | Shop | Cost |", "|---|---:|---|---|---:|"]
            for e in h["entries"]:
                odo = "" if e["odometer"] is None else f"{e['odometer']:,.0f}"
                cost = money(e["cost"], h["currency"]) if e["cost"] else ""
                lines.append(f"| {e['date']} | {odo} | {e['work']} | {e['shop'] or ''} | {cost} |")
            print("\n".join(lines) if h["entries"] else f"No services logged for {h['vehicle']} yet.")
        else:
            print(json.dumps(h, indent=1))
        return 0
    if a.ics:
        with open(a.ics, "w", encoding="utf-8", newline="") as fh:
            fh.write(ics(rep, today))
        print(f"wrote {a.ics}")
        return 0
    print(markdown(rep) if a.md else json.dumps(rep, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
