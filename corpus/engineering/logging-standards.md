---
title: Logging standards
tags: [engineering, observability]
updated: 2026-03-22
---
# Logging standards

## Format

Services log **JSON**, one object per line, to standard output. Every line has
`timestamp` (UTC, ISO 8601), `level`, `service`, `message`, and `trace_id`
when there is a trace.

## Levels

- `ERROR`: something failed and a human may need to act.
- `WARN`: something unexpected happened but was handled.
- `INFO`: business events and lifecycle (started, stopped, config loaded).
- `DEBUG`: off in production by default; can be enabled per service for up to
  one hour.

## Never log

Card numbers, CVVs, bank account numbers, API keys, passwords, session
tokens, or full request bodies of payment endpoints. Log the payment ID and
let people look up the rest in the admin tools, which are audited.

## Retention

Logs are kept in Loki for **30 days**. Audit logs are kept separately for
seven years.
