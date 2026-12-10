---
title: "Runbook: payments-api error rate"
tags: [runbook, payments-api]
updated: 2026-09-02
alert: PaymentsApiErrorRate
---
# Runbook: payments-api error rate

**Alert:** `PaymentsApiErrorRate` fires when more than **2%** of requests to
the payments-api return a 5xx status for 5 minutes.
**Severity:** SEV1 if above 5%; otherwise SEV2.

## 1. Which errors

On the "payments-api overview" dashboard, split errors by endpoint and by
`error_code`. Most 5xx responses carry one of our internal codes:

- `ERR-5001`: unexpected exception. Look at the logs and traces.
- `ERR-5003`: ledger unavailable. The payments-api could not write to the
  ledger; check the ledger service and its database.
- `ERR-5004`: card network timeout after all retries. See
  [card authorisation timeouts](card-auth-timeouts.md).
- `ERR-5009`: idempotency store unavailable (both Redis and the Postgres
  fallback failed).

## 2. Recent changes

Check the deploy log in the **#deploys** channel and the LaunchDarkly audit
log. Most error spikes follow a deploy or a flag change. Roll back or flip
the flag first.

## 3. Dependencies

If the errors are `ERR-5003`, page the Ledger team. If they are `ERR-5009`,
check Redis ([Redis memory pressure](redis-memory-pressure.md)) and the
payments database.

## 4. Communicate

Above 5% for more than 5 minutes is a SEV1: declare the incident, and the
communications lead updates the status page within 15 minutes.
