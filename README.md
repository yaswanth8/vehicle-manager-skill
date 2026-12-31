# Vehicle Manager: a Claude skill

Version 1.3.0 · [Changelog](CHANGELOG.md) · [Download](https://github.com/yaswanth8/vehicle-manager-skill/raw/main/dist/vehicle-manager.zip)

Tell Claude about your car, truck or motorcycle and it keeps the logbook: what maintenance is due by miles or months, when registration, insurance and inspection need renewing, what fuel or charging is costing you, and whether there's an open safety recall.

```
/vehicle-manager 2019 Honda Accord, 48,650 miles, last oil change June 20 at 41,200
insurance renews Dec 28 and inspection is due by the end of December
filled up 9.7 gal for $29.10 at 48,910
[photo of a service invoice]
when's my next oil change?
any recalls on my car?
check my car
```

## What you get

```
2019 Honda Accord, about 49,150 mi (last read 48,650 on Nov 28)

Overdue: oil change and tire rotation (due at 48,700 mi, ~450 mi ago). Book them together this week.
Renew soon: insurance renews Dec 28 (compare quotes now), safety inspection due Dec 31.
Next up: brake fluid by Jan 15; engine air filter by March.
No record yet: cabin air filter.

Fuel: 26.1 mpg last tank vs 29.7 average, down 18% over 3 tanks. That's normal for cold
weather and winter fuel; check tire pressure. $69 on gas in the last 30 days, about 10¢ a mile.
```

![The Garage dashboard](docs/dashboard.png)

- **The year in a few visits.** Upcoming services grouped into as few trips to the shop as possible, with your past prices.
- **Catches typos.** A mistyped odometer reading is pointed out instead of turning everything overdue.
- **Check a mechanic's quote.** Line by line: due, not due yet (last done, next due), or not on the schedule, plus what you paid last time.
- **Whichever comes first.** Every service item has a miles (or km) interval and a months interval; it's due at the earlier one. Starts from a common schedule for gas, diesel, hybrid or electric, and you can swap in your owner's manual numbers. Your car's maintenance minder always wins.
- **Mileage between readings.** Today's odometer is estimated from how much you actually drive, so "due in 400 miles" turns into "around Dec 20".
- **Paperwork.** Registration, insurance, safety / emissions inspection, warranty (date or mileage), lease end and mileage cap, loan payoff, each with a start-by date.
- **Fuel and charging economy.** Full tank to full tank (partial fills handled), mpg, L/100 km or mi/kWh, cost per mile, and an alert when the last three tanks are 15% worse, with the usual causes (cold weather first, per fueleconomy.gov).
- **Running cost.** Fuel, service and repairs by month and for the last 12 months.
- **Road-trip check.** "1,200 miles next week": what comes due on the way, paperwork that expires before you're back, and the fuel bill.
- **Cost of ownership.** A year's fuel, service and repairs per vehicle with cost per mile.
- **Service history for resale.** A clean table of every service and repair to hand a buyer, a warranty desk or a new mechanic.
- **Recalls.** Open NHTSA recalls by make, model and year, "park it" recalls first. Sends no VIN.
- **Receipts and photos.** Paste or snap a service invoice; Claude logs the work against your schedule and drops card and invoice numbers.
- **A private dashboard.** On plans with artifacts, a **Garage** dashboard holds everything: needs-attention list, per-vehicle service bars, renewals, an economy chart, monthly costs and one-tap logging for fill-ups, services and odometer readings.
- **Calendar reminders on any plan.** A `.ics` file with renewal start and due dates and projected service dates for Apple, Google or Outlook.
- **Weekly checks** where Claude can schedule tasks. Otherwise, just say "check my car".
- **Safe by design.** It never books, pays, renews or logs into anything, and never keeps a VIN, plate, policy or license number beyond the last 4 characters.

Works on every Claude plan, Free included. Miles or kilometres, any currency. Intervals and lead times are planning help, not your manufacturer's schedule or legal advice.

## Install

- **Claude.ai, any plan including Free**:
  1. Download [`dist/vehicle-manager.zip`](dist/vehicle-manager.zip).
  2. In Settings → Capabilities, turn on **Code execution and file creation** (called **Create and edit files** in newer layouts).
  3. Upload the zip in **Customize → Skills**.
- **Claude Code**: copy the `vehicle-manager/` folder into `~/.claude/skills/`.

## Inside

```
vehicle-manager/
├── SKILL.md                    the workflow: set up, status, keep it, check, log, recalls
├── assets/garage.html          the dashboard (an artifact with a small database)
├── scripts/vehicle.py          service due, odometer estimate, renewals, fuel economy, costs, calendar export
├── scripts/recalls.py          open recalls from NHTSA's public API
├── scripts/check_update.py     tells you when a newer version is on GitHub
├── VERSION                     the installed version
└── references/
    ├── maintenance.md          intervals, severe service, fuel economy drops, recalls
    ├── renewals.md             registration, insurance, inspection, warranty, lease
    └── scheduling.md           weekly reminders; loaded only when scheduling
```

The scripts use only the Python standard library and read only the files you give them.

## Privacy

Your garage stays in your own chat or your own private dashboard. The recall lookup sends only make, model and year to api.nhtsa.gov. The once-per-chat update check reads this repo's `vehicle-manager/VERSION` file (a few bytes) and sends nothing.

## Development

```
python3 -m unittest discover -s tests -v   # script tests
python3 tools/build.py                     # rebuild dist/ after any change
python3 tools/build.py --check             # CI: VERSION, SKILL.md and CHANGELOG agree, dist matches source
```

Release: bump `vehicle-manager/VERSION`, the `Version:` line in `SKILL.md` and this README, add a CHANGELOG entry, run `tools/build.py`, commit, and tag `vX.Y.Z`. `evals/evals.json` holds the test prompts used to check the skill against plain Claude.

MIT licensed.
