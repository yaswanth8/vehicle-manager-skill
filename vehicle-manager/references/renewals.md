# Registration, insurance, inspection and other renewals

Load this when the user asks when or how to renew something for a vehicle, or when one is expired.

## Lead times (days before the due date to start; defaults in `scripts/vehicle.py`, overridable with `leadDays`)

| Type | Lead | Why |
|---|---|---|
| registration | 30 | Most US states mail or email a notice 30-60 days ahead and let you renew online up to ~60-90 days early. If an emissions or safety inspection must pass first, start when the inspection is due, not the registration. |
| insurance | 30 | The renewal premium usually arrives 30-45 days before. That is the window to compare quotes; switching mid-term is allowed, but never let the old policy lapse before the new one starts. |
| inspection / emissions | 30 | Only some states and counties require them, and some tie them to registration. Leave time for a repair and a re-test if it fails. |
| warranty | 60 | Book a check-up before it ends (by date or miles, whichever first) so anything found is fixed for free. |
| lease | 90 | Decide buy-out, return or extend; book a pre-inspection; check the mileage allowance (overage is often $0.15-$0.30 per mile). |
| loan | 30 | For the payoff date; the lender releases the title after. |
| parking-permit, toll-tag | 14 | |

## What to say

- Give the due date, the start-by date, and one line on what the renewal usually needs (e.g. "proof of insurance, a passed emissions test, and the fee").
- Rules differ by state or country: point to the official site ("your state DMV's site; search '<state> DMV registration renewal'") rather than quoting fees or rules. Don't guess fees.
- **Expired registration or insurance**: say plainly that driving without either can mean a ticket, a fine or, for insurance, personal liability for any crash, and suggest renewing before driving again. Many states give no grace period. Don't lecture.
- Moving to another state usually means a new registration and license within 30-90 days of becoming a resident.

## Bill Reminder overlap

If the user also uses the Bill Reminder skill, insurance *premium payments* belong there (they're bills); the *policy renewal date* and *proof of insurance* belong here. Don't keep the same date in both places; ask which they prefer once if both are installed.

## Never

Never renew, pay, file or log in on the user's behalf. Never ask for or store a VIN, plate number, policy number or license number beyond the last 4 characters. A dashboard note like "policy ends …4821" is fine.
