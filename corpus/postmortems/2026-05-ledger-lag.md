---
title: "Postmortem: stale merchant balances on 22 May 2026"
tags: [postmortem, ledger, databases]
updated: 2026-05-27
---
# Postmortem: stale merchant balances on 22 May 2026

**Severity:** SEV2. **Duration:** 1 hour 50 minutes.

## Summary

A data analyst ran a long reporting query against a ledger read replica.
The query held back WAL replay on that replica, and **replication lag grew
to 41 minutes**. Merchant dashboards showed balances that were up to 41
minutes old. Payments were not affected.

## Root causes

- The replica's `max_standby_streaming_delay` was set to `-1` (wait forever)
  instead of a bounded value.
- Reporting users had no statement timeout.

## Action items

- Set `max_standby_streaming_delay` to 30 seconds on the replicas (done).
- Add a 5-minute `statement_timeout` for the reporting role (done).
- Move heavy reporting to the data warehouse (in progress).
