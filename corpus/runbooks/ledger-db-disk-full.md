---
title: "Runbook: ledger database disk space"
tags: [runbook, ledger, databases]
updated: 2026-07-19
alert: LedgerDiskSpaceLow
---
# Runbook: ledger database disk space

**Alert:** `LedgerDiskSpaceLow` fires when free storage on the ledger
primary is below **15%**. A second alert, `LedgerDiskSpaceCritical`, fires at
**5%** and is a SEV1: if the disk fills up, Postgres stops accepting writes
and no payment can be recorded.

## 1. What is using the space

Check the "ledger database" dashboard for:

- table and index growth (a runaway table usually means a bug writing too
  many rows);
- WAL size: a stuck replication slot keeps WAL files forever;
- temporary files from large sorts.

## 2. Replication slots

```sql
SELECT slot_name, active, pg_size_pretty(
  pg_wal_lsn_diff(pg_current_wal_lsn(), restart_lsn)) AS retained
FROM pg_replication_slots;
```

An **inactive** slot retaining many gigabytes is the most common cause. The
slot used by the analytics CDC pipeline (`analytics_cdc`) has caused this
twice. Drop an inactive slot only after confirming with #team-data, with
`SELECT pg_drop_replication_slot('slot_name')`.

## 3. Add space

RDS storage autoscaling is enabled up to **4 TB**. If the database is close
to that limit, or autoscaling is in its six-hour cooldown, increase the
allocated storage manually in the RDS console. This needs write access to
the AWS account (see access requests).

## 4. Never

Never delete WAL files or data files by hand, and never run `VACUUM FULL`
on the ledger primary during business hours: it locks the table.
