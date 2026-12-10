---
title: "Postmortem: Redis evictions on 30 September 2026"
tags: [postmortem, redis]
updated: 2026-10-05
---
# Postmortem: Redis evictions on 30 September 2026

**Severity:** SEV2. **Duration:** 55 minutes.

## Summary

A new feature stored idempotency records without a TTL. Redis memory grew
for nine days until it reached its limit, then started evicting keys,
including rate-limit counters. Payment latency rose to a p99 of 2.8 seconds
while the payments-api fell back to Postgres for idempotency checks.

## Action items

- A unit test helper that fails any test writing a Redis key without a TTL
  (done).
- `RedisMemoryHigh` alert lowered from 90% to 80% (done).
