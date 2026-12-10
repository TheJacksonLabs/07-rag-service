---
title: Incident response process
tags: [engineering, incidents]
updated: 2026-05-01
---
# Incident response process

An incident is any unplanned event that hurts customers or puts money,
data or our reputation at risk. This is how we run one.

## 1. Declare

Anyone can declare an incident. Type `/incident declare` in Slack, choose a
severity (see [severity levels](incident-severity.md)), and give it a short
title. The bot creates a channel named `#inc-YYYYMMDD-short-title`, starts a
video call and pages the right people.

Declaring early is good. Declaring late is the most common mistake.

## 2. Roles

- **Incident commander (IC):** runs the incident. Decides, delegates, keeps
  the timeline. The IC does not debug. For SEV1 the IC is the engineering
  manager on call; for SEV2 the primary on-call can act as IC.
- **Operations lead:** the person hands-on in the systems, usually the
  primary on-call for the affected service.
- **Communications lead:** writes status page updates and talks to support,
  sales and leadership. Required for SEV1.
- **Scribe:** keeps the timeline in the incident channel. Often the
  secondary on-call.

## 3. Stabilise first

Your first goal is to stop the bleeding, not to find the root cause. Roll
back the last deploy, fail over, turn off a feature flag, scale up. Root
cause analysis can wait until customers are safe.

## 4. Communicate

- Update the status page for SEV1 within 15 minutes and then at least every
  30 minutes, even if the update is "still investigating".
- Post a short internal update in **#incidents** at the same cadence.
- Use plain language. Never guess at the cause in public updates.

## 5. Resolve and hand over

An incident is resolved when customer impact has ended and the system is
stable for at least 30 minutes. The IC posts a resolution message, closes the
status page incident, and assigns an owner for the postmortem.

## 6. Learn

Write the postmortem within five working days using the template in
[postmortems](postmortems.md). Postmortems are blameless.
