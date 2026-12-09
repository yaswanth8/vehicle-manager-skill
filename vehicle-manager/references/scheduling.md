# Weekly reminders

One recurring job checks every vehicle. Set it up once, after the garage is saved, and reuse it. On plans without scheduled tasks, the calendar file (`scripts/vehicle.py --ics`) is the reminder instead.

## The job prompt

Whatever the scheduler, the prompt is the same, with the dashboard link filled in:

```
Run my vehicle check: use the vehicle-manager skill on my Garage dashboard
(<dashboard URL>). Tell me about any service that is overdue or due within
500 miles or 30 days, any registration, insurance or inspection I should start
renewing, and any fuel economy drop. Check recalls once a month. This is an
unattended run: do not book, pay, renew or change anything except saving the
odometer estimate; only remind me. If the last odometer reading is over 60 days
old, ask me for a fresh one.
```

The "unattended" line matters: nobody is there to say yes, so the run only reminds.

## Pick a scheduler

Use the first one this session has. Look for the tools with ToolSearch before deciding one is missing.

| Environment | Tool | Notes |
|---|---|---|
| Claude Code on the web / cloud sessions | `create_trigger` (claude-code-remote) | A cron routine. Each run is a fresh session, so the prompt must carry the dashboard URL. |
| Claude Code CLI or desktop with scheduled tasks | `CronCreate`, or the app's scheduled tasks | Runs while the app or machine is on. |
| Claude.ai / Cowork with scheduled tasks | the scheduled-task tool or the Schedule button | Same prompt. |
| None of these | The calendar file | Offer `garage.ics`; otherwise suggest saying "check my car" every couple of weeks. |

## Frequency

Weekly is right for cars: service moves by miles, not days. Monday morning: `23 8 * * 1` (8:23 AM in the user's time zone; pick a minute other than :00 so runs don't all start at once). Tell the user the schedule in their own time zone ("Mondays at 8:23 AM"). If the time zone is unknown and the scheduler needs one, use UTC and say so.

Before creating a job, list existing ones (`list_triggers`, `CronList`) and reuse any that already runs the vehicle check. When the last vehicle is sold or removed, offer to delete the job.
