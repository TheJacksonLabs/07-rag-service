---
title: Architecture overview
tags: [engineering, architecture]
updated: 2026-10-01
---
# Architecture overview

This page is the map. Each service has its own page in the service catalog;
this one shows how they fit together and why.

## The request path

A customer's server calls the public API at `api.larkspur.example`. Traffic
enters through **Cloudflare**, then the **auth-gateway**, which checks the
API key, applies rate limits and forwards the request to the right service.

The **payments-api** handles everything about a payment: creating a payment
intent, authorising a card through the card networks, capturing, refunding.
It is written in Java (Spring Boot) and runs on Kubernetes (EKS) in
`eu-west-1`, with a warm standby in `eu-central-1`.

## Money moves through the ledger

Every movement of money is recorded in the **ledger**, a double-entry
bookkeeping service backed by PostgreSQL. The ledger is the source of truth
for balances. Nothing else is allowed to calculate a balance on its own; if
a number disagrees with the ledger, the other number is wrong.

The ledger database runs on Amazon RDS for PostgreSQL 16 with one
synchronous standby and two asynchronous read replicas. Reporting queries
go to the replicas, never to the primary.

## Events

Services publish domain events (`payment.captured`, `refund.created`,
`payout.paid` and so on) to **Kafka** (Amazon MSK) through a transactional
outbox, so an event is published if and only if the database change
committed. Consumers must be idempotent: Kafka delivers at least once.

Main consumers:

- **webhooks-dispatcher** turns events into webhooks for customers.
- **settlement-batch** groups captured payments into daily settlements and
  payouts.
- **fraud-scorer** scores payments in near-real time and can flag a
  payment for review.
- **analytics-sink** copies events into the data warehouse (Snowflake).

## Caching and rate limiting

**Redis** (ElastiCache) holds rate-limit counters for the auth-gateway and
short-lived idempotency records for the payments-api. Redis is a cache, not
a store of record: losing it must never lose money. If Redis is down, the
auth-gateway fails open for rate limiting and the payments-api falls back to
checking idempotency keys in Postgres, which is slower but correct.

## Batch jobs

The **settlement-batch** runs every day at **02:00 UTC**. It closes the
previous day, computes fees, and creates payouts that the **payouts-service**
sends to banks through our banking partners (SEPA in Europe, EFT in
Canada).

## Observability

Metrics go to Prometheus and Grafana, logs to Loki, and traces to Tempo
through OpenTelemetry. Alerts route through Alertmanager to PagerDuty. Every
alert that can page someone must link to a runbook.

## Environments

- `dev`: shared development cluster, reset weekly.
- `staging`: production-like, with sandbox card networks. Every change goes
  through staging first.
- `production`: the real thing. Access is just-in-time; see access
  requests.

The customer-facing **sandbox** environment is a separate production-grade
deployment with test card networks, so customers can test integrations.

## Why this shape

We split services along the lines where the data and the failure modes
differ: the ledger must be strongly consistent and is deliberately boring;
webhooks must be retried for days; fraud scoring must be fast and can be
wrong. Keeping them apart lets each fail without taking the others down.
