---
title: API rate limits
tags: [product, api]
updated: 2026-05-09
---
# API rate limits

To keep the API fast for everyone, requests are rate limited per account.

## Limits

- **Live mode:** 100 read requests and 100 write requests per second.
- **Sandbox:** 25 requests per second in total.
- **Search endpoints** (`/v1/payments/search` and similar): 20 requests per
  second, in both modes.

Enterprise accounts can ask for higher limits through their account manager.

## When you hit a limit

The API returns `429 Too Many Requests` with a `Retry-After` header saying
how many seconds to wait. Retry with exponential backoff and jitter; do not
retry immediately in a tight loop, which only keeps you limited.

## Idempotency

Retried write requests must send the same `Idempotency-Key` header so a
payment is never created twice. Idempotency keys are remembered for
**24 hours**.
