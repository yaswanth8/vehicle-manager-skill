"""Back-test: everyday cases the 1.2.0 release got wrong, plus the commands added in 1.3.0."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(os.environ.get("SKILL_ROOT") or Path(__file__).resolve().parent.parent)
SCRIPTS = ROOT / "vehicle-manager" / "scripts"


def run(script, *args, stdin=None, **files):
    """Run a script in a fresh folder holding `files` (name__ext=content); return its text."""
    with tempfile.TemporaryDirectory() as d:
        for name, content in files.items():
            text = content if isinstance(content, str) else json.dumps(content)
            (Path(d) / name.replace("__", ".")).write_text(text)
        r = subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)], cwd=d, input=stdin,
                           capture_output=True, text=True)
        out = r.stdout + "".join(p.read_text() for p in Path(d).glob("*.ics"))
        return out if r.returncode in (0, 1) and out else out + r.stderr


def data(*args, **kw):
    return json.loads(run(*args, **kw))


def car(log):
    sched = [{"id": i, "name": n, "everyMiles": m, "everyMonths": 12, **kw} for i, n, m, kw in (
        ("oil", "Oil change", 7500, {}), ("rotate", "Tire rotation", 7500, {}), ("brakes", "Brake inspection", 15000, {}))]
    return {"vehicles": [{"id": "accord", "name": "Accord", "year": 2019, "fuel": "gas", "unit": "mi", "odometer": 48000,
                          "odometerDate": "2026-09-01", "schedule": sched, "renewals": []}], "log": [dict(x, vehicle="accord") for x in log]}


LOG = [{"kind": "service", "date": "2026-10-01", "items": ["oil"], "cost": 80},
       {"kind": "service", "date": "2026-08-01", "odometer": 47000, "items": ["rotate"], "cost": 25},
       {"kind": "odometer", "date": "2026-11-01", "odometer": 50000}, {"kind": "odometer", "date": "2026-12-01", "odometer": 51000}]
TODAY = ("--today", "2026-12-28")


class Fixes(unittest.TestCase):
    def test_a_typo_does_not_move_the_odometer(self):
        out = run("vehicle.py", "g.json", *TODAY, "--md", g__json=car(LOG + [{"kind": "fuel", "date": "2026-12-10", "odometer": 513000, "qty": 10, "cost": 30}]))
        self.assertIn("51,885 mi", out)
        self.assertIn("Check this entry", out)

    def test_a_service_without_mileage_still_has_a_next_mileage(self):
        self.assertIn('"dueMiles": 56489', run("vehicle.py", "g.json", *TODAY, g__json=car(LOG)))

    def test_a_road_trip_names_what_has_no_record(self):
        self.assertRegex(run("vehicle.py", "g.json", *TODAY, "--trip", 600, "--md", g__json=car(LOG)), r"No record.*Brake inspection")


class Features(unittest.TestCase):
    def test_plan_groups_visits_with_past_prices(self):
        out = run("vehicle.py", "g.json", *TODAY, "--plan", "--md", g__json=car(LOG))
        self.assertIn("$80.00 last time", out)
        self.assertRegex(out, r"Not planned, no record: Brake inspection")


if __name__ == "__main__":
    unittest.main()
