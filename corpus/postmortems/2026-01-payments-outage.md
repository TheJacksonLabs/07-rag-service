---
title: "Postmortem: payments outage on 14 January 2026"
tags: [postmortem, payments-api]
updated: 2026-01-20
---
# Postmortem: payments outage on 14 January 2026

**Severity:** SEV1. **Duration:** 47 minutes (13:02 to 13:49 UTC).

## Summary

A configuration change reduced the payments-api's database connection pool
from 50 to 5 connections per pod. Under normal afternoon traffic, requests
queued for connections and timed out. About **31% of payment attempts
failed** during the incident.

## Timeline (UTC)

- 12:55 Configuration change merged and deployed with an application deploy.
- 13:02 `PaymentsApiErrorRate` fires.
- 13:10 Incident declared as SEV1.
- 13:31 Connection pool exhaustion identified.
- 13:41 Rolled back to the previous version.
- 13:49 Error rate back to normal; incident resolved.

## Root causes

The pool size was changed in a shared configuration file as part of an
unrelated cleanup. The review did not notice the change, and the canary did
not catch it because canary traffic (5%) was too low to exhaust a pool of 5
connections.

## Action items

- Configuration changes to connection pools require review from the owning
  team (done).
- The canary analysis now also compares connection pool wait time (done).
- Add a load test to the staging pipeline (in progress).
