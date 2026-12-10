---
title: "Runbook: ledger database replication lag"
tags: [runbook, ledger, databases]
updated: 2026-07-19
alert: LedgerReplicaLagHigh
---
# Runbook: ledger database replication lag

**Alert:** `LedgerReplicaLagHigh` fires when a read replica of the ledger
database is more than **60 seconds** behind the primary for 5 minutes.

Reporting, the merchant dashboard balances and the settlement-batch
pre-checks read from the replicas. Payments themselves write to the primary
and are not affected by replica lag, but merchants may see stale balances.

## 1. Confirm

On the "ledger database" dashboard, check `replica_lag_seconds` for each
replica, and the write throughput on the primary. A lag that grows steadily
usually means the replica cannot keep up with writes; a lag that jumps
suddenly usually means a long query on the replica is blocking replay.

## 2. Long queries on the replica

Connect to the lagging replica (read-only access is enough) and run:

```sql
SELECT pid, now() - query_start AS runtime, query
FROM pg_stat_activity
WHERE state = 'active'
ORDER BY runtime DESC LIMIT 10;
```

Queries running longer than 5 minutes from the reporting users can be
cancelled with `SELECT pg_cancel_backend(pid)`. Tell #team-data.

## 3. Heavy write load

If the primary is taking unusually many writes (for example a large backfill
or a settlement run), lag usually recovers on its own when the load ends.
Pause backfills started by migrations until the lag is below 10 seconds.

## 4. Take a replica out

If one replica stays more than **10 minutes** behind, remove it from the
reader endpoint in the ledger's service configuration so readers use the
healthy replica, and open a ticket for the Ledger team.

## 5. Escalate

If both replicas lag by more than 10 minutes, declare a SEV2: merchant
balances are visibly stale.
