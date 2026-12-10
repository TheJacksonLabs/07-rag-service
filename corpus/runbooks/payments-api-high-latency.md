---
title: "Runbook: payments-api high latency"
tags: [runbook, payments-api]
updated: 2026-09-02
alert: PaymentsApiHighLatency
---
# Runbook: payments-api high latency

**Alert:** `PaymentsApiHighLatency` fires when the p99 latency of
`POST /v1/payments` is above **1.2 seconds** for 10 minutes.
**Severity:** SEV2 by default; SEV1 if the error rate is also above 5%.

## 1. Check the dashboard

Open the "payments-api overview" Grafana dashboard. Look at:

- p50, p95 and p99 latency per endpoint;
- latency of the card network calls (`network_call_duration_seconds`);
- ledger write latency;
- database connection pool usage (`hikaricp_connections_active`).

## 2. Find where the time goes

- **Card network calls are slow** (more than 800 ms at p99): the problem is
  probably outside Larkspur. Check the network status pages linked on the
  dashboard. See [card authorisation timeouts](card-auth-timeouts.md).
- **Ledger writes are slow**: check the ledger database (CPU, locks,
  replication). See [ledger replication lag](ledger-db-replication-lag.md).
- **Connection pool is exhausted** (active connections at the maximum of
  **50** per pod): pods are waiting for database connections. Usually a slow
  query is holding connections; find it in `pg_stat_activity`.
- **Everything is slow, including health checks**: the pods may be CPU
  throttled. Check CPU throttling on the "Kubernetes pods" dashboard.

## 3. Mitigate

- If a deploy happened in the last hour, roll it back first
  ([rolling back a deploy](rollback-a-deploy.md)).
- If pods are CPU throttled, scale out: `kubectl -n payments scale
  deploy/payments-api --replicas=<current + 50%>`. The HPA maximum is
  **40 replicas**.
- If a single merchant is generating a traffic spike, lower their rate limit
  temporarily in the admin dashboard (Merchants, Limits).

## 4. Escalate

If latency is still above target after 30 minutes, escalate to SEV1 and page
the Payments team's incident commander.
