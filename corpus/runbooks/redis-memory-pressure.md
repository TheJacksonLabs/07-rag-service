---
title: "Runbook: Redis memory pressure"
tags: [runbook, redis]
updated: 2026-09-30
alert: RedisMemoryHigh
---
# Runbook: Redis memory pressure

**Alert:** `RedisMemoryHigh` fires when the Redis cluster uses more than
**80%** of its maximum memory for 10 minutes.

Redis holds rate-limit counters and short-lived idempotency records. It is
configured with the `volatile-lru` eviction policy, so when it is full it
evicts keys that have a TTL. Every key we write must have a TTL; a key
without one is a bug.

## 1. Find the big keys

Run the big-keys scan against a replica, never the primary:

```
redis-cli -h <replica> --bigkeys
```

Also check the "Redis" dashboard for the key count by prefix. Rate-limit keys
start with `rl:` and idempotency keys with `idem:`.

## 2. Keys without a TTL

```
redis-cli -h <replica> --scan --pattern 'idem:*' | head
```

Then check `TTL <key>` for a sample. If keys have no TTL (`-1`), a recent
change is writing them incorrectly: find the deploy and roll back.

## 3. Scale

If the growth is legitimate (more traffic), add a shard through the
Terraform module `redis-cluster` by raising `num_node_groups`. Resharding
takes about 20 minutes and is safe during traffic.

## 4. If Redis is evicting idempotency keys

The payments-api falls back to Postgres for idempotency checks when a key is
missing, so correctness is preserved, but latency rises. Expect the
`PaymentsApiHighLatency` alert to follow.
