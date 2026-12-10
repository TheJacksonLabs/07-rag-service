---
title: On-call policy
tags: [engineering, on-call, incidents]
updated: 2026-08-15
---
# On-call policy

On-call keeps our customers' money moving at 03:00. This page explains how
the rotation works, what we expect from you, and what you get in return.

## Who is on call

Every engineering team that owns a tier 1 or tier 2 service runs a rotation
with a **primary** and a **secondary** on-call engineer. Engineers join the
rotation after three months at Larkspur and after shadowing at least two
shifts.

Managers are not in the regular rotation, but every team has an engineering
manager acting as **incident commander on call** for SEV1 incidents.

## Shifts and handover

Shifts are one week long and hand over on **Monday at 10:00 Lisbon time**
(05:00 Toronto). The outgoing primary writes a handover note in the team's
on-call channel: open incidents, noisy alerts, risky deploys planned for the
week. The incoming primary acknowledges it before taking the pager.

Nobody is on call more than one week in four. If a team is too small for
that, it merges its rotation with another team.

## Response times

| Severity | Acknowledge within | Who |
|---|---|---|
| SEV1 | 5 minutes | Primary; secondary and incident commander join |
| SEV2 | 15 minutes | Primary |
| SEV3 | Next business day | Team |

If the primary does not acknowledge a page within 5 minutes, PagerDuty
escalates to the secondary, then after another 10 minutes to the
engineering manager.

## What we expect

- Keep your laptop, charger and a working internet connection within
  reach during your shift; be able to start working within **15 minutes**.
- Do not drink alcohol or travel somewhere without signal while carrying the
  pager. Swap shifts instead.
- Follow the runbook first. Improvise only when the runbook does not cover
  the situation, and then write down what you did.
- After every page, add a note to the alert's ticket, even if it was a false
  alarm, so the team can tune noisy alerts.

## Swapping shifts

Swap shifts freely with a teammate; record the swap as a PagerDuty override
so pages go to the right person. Tell your team channel.

## Compensation

On-call engineers receive a flat **on-call allowance of EUR 350 per week**
(CAD 500) as primary and EUR 175 (CAD 250) as secondary. Each page outside
working hours that takes more than 30 minutes earns time off in lieu equal to
the time spent, rounded up to the next hour, to be taken within a month.

## After a rough night

If you were paged between 00:00 and 06:00, start work late the next day or
take the morning off. You do not need to ask: tell your team and go back to
sleep.

## Noisy alerts

An alert that pages and requires no action is a bug. Every alert that fired
more than three times in a week without action is reviewed in the weekly
on-call review on **Tuesday**, and either fixed, downgraded to a ticket, or
deleted.
