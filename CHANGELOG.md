# Changelog

## 1.3.0 (2026-12-31)
- **Year plan**: `--plan` groups the next 12 months of services into as few shop visits as possible, with what each cost last time.
- **Fixed**: one mistyped odometer reading (513,000 for 51,300) put every service overdue; it is now ignored and pointed out (script and dashboard). A service logged without mileage lost its next-due mileage. The road-trip check said nothing about brakes or tires with no record.
- Shorter instructions; 4 back-test cases in `tests/test_backtest.py`, 1 new eval.

## 1.2.0 (2026-12-24)
- **Shop quote check**: `vehicle.py --quote quote.json` marks each line of a mechanic's quote as due, not due yet, no record, or not on the schedule, with what you paid last time and a question to ask.
- Shorter instructions; 1 new test, 1 new eval.

## 1.1.0 (2026-12-10)
- **Road-trip check**: `vehicle.py --trip MILES --trip-days N` lists services that fall due during the trip, paperwork expiring before the return, and the fuel cost at the latest price and average economy.
- **Cost of ownership**: `vehicle.py --year YYYY` gives per-vehicle totals for fuel, service, repairs and other, with distance and cost per mile.
- **Service history**: `vehicle.py --history ID` gives a clean service and repair table for a buyer, warranty claim or new shop.
- SKILL.md tightened; 3 new tests, 2 new evals.

## 1.0.0 (2026-12-09)
- `/vehicle-manager` with a car and whatever you know: current mileage, what's overdue or due soon by miles **or** months (whichever comes first), and what to book together.
- Common service schedules for gas, diesel, hybrid and electric vehicles (miles or km), always secondary to the owner's manual or the car's maintenance minder. Severe-service guidance in `references/maintenance.md`.
- Registration, insurance, inspection / emissions, warranty (date or mileage), lease and loan dates with start-by windows (`references/renewals.md`).
- Fuel and charging economy from full tank to full tank, cost per mile, a drop alert after three bad tanks with the usual causes (cold weather first), and running cost by month.
- Open safety recalls by make, model and year from NHTSA's public API (`scripts/recalls.py`); never sends a VIN.
- Garage dashboard artifact (needs-attention list, per-vehicle service bars, renewals, economy chart, monthly costs, one-tap logging), or a paste-back list on plans without artifacts; `.ics` calendar export; weekly reminders where Claude can schedule tasks; once-per-chat update check. Never books, pays or renews for you.
