---
title: Feature flags
tags: [engineering, deploys]
updated: 2026-06-12
---
# Feature flags

We use **LaunchDarkly** for feature flags. Flags let us merge unfinished work,
release gradually, and turn features off without a deploy.

## Rules

- Every flag has an owner and a ticket to remove it. Release flags must be
  removed within **90 days** of reaching 100%; the flag dashboard lists
  stale flags every Monday.
- Name flags `team.feature-name`, for example `payments.3ds2-frictionless`.
- Flags that change how money moves need a second engineer to approve each
  change in production, using LaunchDarkly's approval workflow.

## Kill switches

Risky features get a permanent kill switch flag, named with a `kill.`
prefix, for example `kill.instant-payouts`. Kill switches are documented in
the service's runbook so the on-call engineer can flip them at 03:00
without asking.
