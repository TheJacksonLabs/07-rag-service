---
title: "Runbook: rate limiter rejecting legitimate traffic"
tags: [runbook, auth-gateway]
updated: 2026-05-09
alert: RateLimitRejectionsSpike
---
# Runbook: rate limiter rejecting legitimate traffic

**Alert:** `RateLimitRejectionsSpike` fires when the auth-gateway returns more
than **3 times** its usual number of `429 Too Many Requests` responses over
15 minutes.

## 1. One merchant or many?

On the "auth-gateway" dashboard, group 429s by merchant. One merchant with a
traffic spike is usually working as intended: their integration is retrying
too aggressively. Support can contact them; do not raise their limit without
a request from the account manager.

## 2. Many merchants

If many merchants are being limited at once, the limiter itself is probably
wrong:

- Check for a recent deploy of the auth-gateway or a change to the limits
  configuration.
- Check Redis latency: if Redis is slow, the gateway may count requests
  twice on retry.

## 3. Turn it off

The kill switch `kill.rate-limiting` makes the auth-gateway skip rate limit
checks entirely. Use it if legitimate traffic is being rejected at scale and
the cause is not obvious within 15 minutes. It is safe for a few hours: the
backend services have their own concurrency limits.

The default public API limits are in the product documentation
([API rate limits](../product/api-rate-limits.md)).
