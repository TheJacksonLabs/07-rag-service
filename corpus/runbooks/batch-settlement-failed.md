---
title: "Runbook: settlement batch failed"
tags: [runbook, ledger, settlement]
updated: 2026-11-20
alert: SettlementBatchFailed
---
# Runbook: settlement batch failed

**Alert:** `SettlementBatchFailed` fires when the daily settlement batch
exits with an error, or has not finished by **04:00 UTC**.
**Severity:** SEV2. It becomes SEV1 at **08:00 UTC**, because payouts must be
submitted to the banks by 10:00 UTC to arrive the same day.

The settlement-batch runs at 02:00 UTC. It closes the previous day in the
ledger, calculates fees per merchant, and creates payout instructions.

## 1. Look at the run

Each run has a run ID and logs in Loki under `service="settlement-batch"`.
The batch is made of stages: `close_day`, `compute_fees`, `create_payouts`,
`submit`. The logs say which stage failed.

## 2. Re-running

The batch is **idempotent per stage**: a re-run skips stages that completed.
Re-run it with:

```
kubectl -n ledger create job --from=cronjob/settlement-batch settlement-rerun-$(date +%s)
```

Do not re-run more than twice without understanding the failure.

## 3. Common failures

- **Reconciliation mismatch** in `close_day`: the ledger totals do not match
  the payments-api totals. Never force the batch past this check. Page the
  Ledger team; it means money may be wrong.
- **Missing FX rates** in `compute_fees`: the FX rate provider did not
  deliver rates. Re-run after 30 minutes; if still missing, the Treasury
  team can enter rates manually.
- **Bank API errors** in `submit`: see the payouts-service dashboard and
  the banking partner's status page.

## 4. Tell people

If payouts will be late, the communications lead updates the status page and
support sends the prepared "delayed payouts" macro to affected merchants.
