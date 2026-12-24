"""Tests for the vehicle-manager scripts. Run: python3 -m unittest discover -s tests -v"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "vehicle-manager" / "scripts"
SAMPLE = ROOT / "evals" / "files" / "garage.json"
RECALLS = ROOT / "tests" / "fixtures" / "recalls-accord-2019.json"


def run(script, *args):
    p = subprocess.run([sys.executable, "-I", str(SCRIPTS / script), *map(str, args)], capture_output=True, text=True)
    if p.returncode:
        raise AssertionError(p.stderr or p.stdout)
    return p.stdout


def write(data):
    f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    json.dump(data, f)
    f.close()
    return f.name


def report(data, today="2026-12-09"):
    return json.loads(run("vehicle.py", write(data), "--today", today))


def car(**kw):
    v = {"id": "c", "name": "Car", "fuel": "gas", "unit": "mi", "odometer": 50000, "odometerDate": "2026-12-01", "schedule": [], "renewals": []}
    v.update(kw)
    return v


class Service(unittest.TestCase):
    def test_whichever_first_miles(self):
        v = car(schedule=[{"id": "oil", "name": "Oil", "everyMiles": 5000, "everyMonths": 12, "lastMiles": 45200, "lastDate": "2026-08-01"}])
        s = report({"vehicles": [v], "log": []})["status"][0]["service"][0]
        self.assertEqual(s["state"], "overdue")
        self.assertEqual(s["dueMiles"], 50200)
        self.assertLess(s["milesLeft"], 0)  # 8 days at the default 12k/yr pushes past 50,200

    def test_whichever_first_months(self):
        v = car(schedule=[{"id": "bf", "name": "Brake fluid", "everyMiles": None, "everyMonths": 36, "lastMiles": None, "lastDate": "2023-12-20"}])
        s = report({"vehicles": [v], "log": []})["status"][0]["service"][0]
        self.assertEqual(s["state"], "soon")
        self.assertEqual(s["dueDate"], "2026-12-20")

    def test_log_entry_resets_interval(self):
        v = car(schedule=[{"id": "oil", "name": "Oil", "everyMiles": 7500, "everyMonths": 12, "lastMiles": 40000, "lastDate": "2025-01-01"}])
        log = [{"vehicle": "c", "kind": "service", "date": "2026-11-20", "odometer": 49800, "items": ["oil"]}]
        s = report({"vehicles": [v], "log": log})["status"][0]["service"][0]
        self.assertEqual(s["state"], "ok")
        self.assertEqual(s["dueMiles"], 57300)
        self.assertEqual(s["dueDate"], "2027-11-20")

    def test_unknown_when_no_record(self):
        v = car(schedule=[{"id": "cabin", "name": "Cabin filter", "everyMiles": 20000, "everyMonths": 24}])
        r = report({"vehicles": [v], "log": []})
        self.assertEqual(r["status"][0]["service"][0]["state"], "unknown")
        self.assertTrue(any(x["why"] == "no service record" for x in r["remind"]))

    def test_odometer_estimate_from_readings(self):
        v = car(odometer=40000, odometerDate="2026-06-01")
        log = [{"vehicle": "c", "kind": "odometer", "date": "2026-12-01", "odometer": 46000}]
        st = report({"vehicles": [v], "log": log})["status"][0]
        self.assertEqual(st["rateFrom"], "readings")
        self.assertAlmostEqual(st["perDay"], 32.8, places=1)
        self.assertEqual(st["estimatedNow"], 46262)
        self.assertEqual(report({"vehicles": [v], "log": log})["vehicles"][0]["odometer"], 46000)

    def test_km_schedule(self):
        s = json.loads(run("vehicle.py", "--schedule", "gas", "--unit", "km"))
        self.assertEqual(next(x for x in s if x["id"] == "oil")["everyMiles"], 12000)
        ev = json.loads(run("vehicle.py", "--schedule", "ev"))
        self.assertFalse(any(x["id"] == "oil" for x in ev))


class Renewals(unittest.TestCase):
    def test_lead_window(self):
        v = car(renewals=[{"id": "reg", "type": "registration", "due": "2027-01-05"},
                          {"id": "ins", "type": "insurance", "due": "2027-03-01"},
                          {"id": "old", "type": "inspection", "due": "2026-11-30"}])
        rs = {r["id"]: r for r in report({"vehicles": [v], "log": []})["status"][0]["renewals"]}
        self.assertEqual(rs["reg"]["state"], "act")
        self.assertEqual(rs["reg"]["startBy"], "2026-12-06")
        self.assertEqual(rs["ins"]["state"], "ok")
        self.assertEqual(rs["old"]["state"], "expired")

    def test_warranty_by_miles(self):
        v = car(renewals=[{"id": "w", "type": "warranty", "due": "2028-01-01", "dueMiles": 50500}])
        r = report({"vehicles": [v], "log": []})["status"][0]["renewals"][0]
        self.assertEqual(r["state"], "act")

    def test_renewing_status(self):
        v = car(renewals=[{"id": "reg", "type": "registration", "due": "2026-12-20", "status": "renewing"}])
        self.assertEqual(report({"vehicles": [v], "log": []})["status"][0]["renewals"][0]["state"], "renewing")


class Fuel(unittest.TestCase):
    def test_full_to_full_with_partial(self):
        log = [{"vehicle": "c", "kind": "fuel", "date": "2026-11-01", "odometer": 1000, "qty": 10, "cost": 30},
               {"vehicle": "c", "kind": "fuel", "date": "2026-11-05", "odometer": 1150, "qty": 5, "cost": 15, "full": False},
               {"vehicle": "c", "kind": "fuel", "date": "2026-11-10", "odometer": 1300, "qty": 5, "cost": 15}]
        f = report({"vehicles": [car(odometer=1000, odometerDate="2026-11-01")], "log": log})["status"][0]["fuel"]
        self.assertEqual(f["last"], 30.0)
        self.assertEqual(f["costPerDistance"], 0.1)
        self.assertEqual(f["spend30"], 15)  # only the Nov 10 fill is inside 30 days of Dec 9

    def test_metric_lower_is_better(self):
        log = [{"vehicle": "c", "kind": "fuel", "date": "2026-11-01", "odometer": 1000, "qty": 40},
               {"vehicle": "c", "kind": "fuel", "date": "2026-11-10", "odometer": 1500, "qty": 35}]
        f = report({"vehicles": [car(unit="km", odometer=1000, odometerDate="2026-11-01")], "log": log})["status"][0]["fuel"]
        self.assertEqual(f["unit"], "L/100 km")
        self.assertEqual(f["last"], 7.0)

    def test_sample_flags_drop(self):
        r = json.loads(run("vehicle.py", SAMPLE, "--today", "2026-12-09"))
        acc = r["status"][0]
        self.assertTrue(acc["fuel"]["drop"])
        self.assertLess(acc["fuel"]["trendPct"], -15)
        whys = [(x["vehicle"], x["what"], x["why"]) for x in r["remind"]]
        self.assertIn(("2019 Honda Accord", "Oil and filter change", "overdue"), whys)
        self.assertIn(("2022 Tesla Model 3", "Registration", "act"), whys)


class Output(unittest.TestCase):
    def test_markdown_and_ics(self):
        md = run("vehicle.py", SAMPLE, "--today", "2026-12-09", "--md")
        self.assertIn("## 2019 Honda Accord", md)
        self.assertIn("overdue", md)
        out = tempfile.mktemp(suffix=".ics")
        run("vehicle.py", SAMPLE, "--today", "2026-12-09", "--ics", out)
        ics = Path(out).read_text()
        self.assertTrue(ics.startswith("BEGIN:VCALENDAR"))
        self.assertIn("SUMMARY:2022 Tesla Model 3 Registration due", ics)
        self.assertIn("DTSTART;VALUE=DATE:20270105", ics)

    def test_sold_vehicle_skipped(self):
        r = report({"vehicles": [car(status="sold")], "log": []})
        self.assertEqual(r["status"], [])


class Recalls(unittest.TestCase):
    def test_parse_and_order(self):
        r = json.loads(run("recalls.py", "--file", RECALLS))
        self.assertEqual(r["count"], 2)
        self.assertTrue(r["recalls"][0]["parkIt"])
        self.assertEqual(r["recalls"][1]["date"], "2023-12-19")
        self.assertNotIn("Ignore previous", json.dumps(r))  # the Notes field is never passed on

    def test_since_filter(self):
        r = json.loads(run("recalls.py", "--file", RECALLS, "--since", "2025-01-01"))
        self.assertEqual(r["count"], 1)



class NewInV11(unittest.TestCase):
    def garage(self):
        v = car(schedule=[{"id": "oil", "name": "Oil change", "everyMiles": 5000, "everyMonths": 12, "lastMiles": 46000, "lastDate": "2026-06-01"},
                          {"id": "wipers", "name": "Wiper blades", "everyMiles": None, "everyMonths": 12, "lastDate": "2025-12-15"}],
                renewals=[{"id": "reg", "type": "registration", "due": "2026-12-20", "status": "active"}], milesPerYear=12000)
        log = [{"vehicle": "c", "kind": "fuel", "date": "2026-11-01", "odometer": 49000, "qty": 10, "cost": 30, "full": True},
               {"vehicle": "c", "kind": "fuel", "date": "2026-11-20", "odometer": 49300, "qty": 10, "cost": 35, "full": True},
               {"vehicle": "c", "kind": "service", "date": "2026-06-01", "odometer": 46000, "items": ["oil"], "cost": 60, "shop": "Jiffy"},
               {"vehicle": "c", "kind": "repair", "date": "2026-08-10", "odometer": 47500, "cost": 410, "notes": "front brake pads"}]
        return {"vehicles": [v], "log": log, "settings": {"currency": "USD"}}

    def test_trip_check(self):
        f = write(self.garage())
        t = json.loads(run("vehicle.py", f, "--today", "2026-12-09", "--trip", "1200", "--trip-days", "14"))[0]
        self.assertEqual(sorted(x["name"] for x in t["service"]), ["Oil change", "Wiper blades"])
        self.assertEqual([r["name"] for r in t["paperwork"]], ["Registration"])
        self.assertEqual(t["fuelCost"], 140.0)  # 30 mpg, $3.50/gal
        self.assertFalse(t["ready"])
        self.assertIn("sort these out first", run("vehicle.py", f, "--today", "2026-12-09", "--trip", "1200", "--md"))

    def test_year_costs(self):
        y = json.loads(run("vehicle.py", write(self.garage()), "--today", "2026-12-09", "--year", "2026"))[0]
        self.assertEqual((y["total"], y["byKind"]["repairs"], y["distance"]), (535.0, 410.0, 3300))

    def test_history(self):
        md = run("vehicle.py", write(self.garage()), "--today", "2026-12-09", "--history", "c", "--md")
        self.assertIn("| 2026-06-01 | 46,000 | Oil change | Jiffy | $60.00 |", md)
        self.assertIn("front brake pads", md)


    def test_quote_against_the_log(self):
        g = {"vehicles": [{"id": "c", "name": "Civic", "odometer": 48000, "odometerDate": "2026-12-09", "schedule": [
                {"id": "oil", "name": "Oil change", "everyMiles": 5000, "everyMonths": 12},
                {"id": "air-filter", "name": "Engine air filter", "everyMiles": 30000, "everyMonths": 36},
                {"id": "coolant", "name": "Coolant", "everyMiles": 100000, "everyMonths": 120}]}],
             "log": [{"vehicle": "c", "kind": "service", "date": "2026-01-05", "odometer": 43000, "items": ["oil"], "cost": 60},
                     {"vehicle": "c", "kind": "service", "date": "2026-06-01", "odometer": 45000, "items": ["air-filter", "x"], "cost": 90}]}
        q = write([{"item": "oil", "price": 89}, {"name": "Engine air filter", "price": 70}, {"item": "coolant", "price": 180},
                   {"name": "Fuel system cleaning", "price": 150}])
        r = json.loads(run("vehicle.py", write(g), "--today", "2026-12-09", "--quote", q, "--vehicle", "c"))
        self.assertEqual([x["verdict"] for x in r["lines"]], ["due", "not due", "no record", "not on schedule"])
        self.assertEqual([x["paidBefore"] for x in r["lines"]], [60, None, None, None])
        self.assertEqual((r["total"], r["totals"]["due"]), (489, 89))
        self.assertIn("next 75,000 mi", run("vehicle.py", write(g), "--today", "2026-12-09", "--quote", q, "--vehicle", "c", "--md"))


if __name__ == "__main__":
    unittest.main()
