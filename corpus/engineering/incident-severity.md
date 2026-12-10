---
title: Incident severity levels
tags: [engineering, incidents]
updated: 2026-05-01
---
# Incident severity levels

Pick the severity from the **customer impact**, not from how scary the cause
looks. When in doubt, pick the higher severity; you can always lower it.

## SEV1: critical

- Customers cannot take payments, or payouts are not being sent.
- Any risk of losing or misdirecting money.
- A confirmed security breach or leak of restricted data.

SEV1 means a status page update within **15 minutes**, an incident commander,
and updates to stakeholders every 30 minutes.

## SEV2: major

- A tier 1 or tier 2 service is degraded for a significant share of
  customers: elevated error rates, latency far above target, webhooks
  delayed by more than 30 minutes.
- A workaround exists, or the impact is limited to some customers.

SEV2 needs a status page update within 30 minutes if customers can see it.

## SEV3: minor

- Small or internal impact: one non-critical feature broken, a dashboard
  missing, an internal tool down.
- No status page update unless customers ask.

## Postmortems

Every SEV1 and SEV2 incident gets a written postmortem within **five working
days**. SEV3 incidents get one if the team thinks it is worth it.
