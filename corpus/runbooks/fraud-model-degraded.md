---
title: "Runbook: fraud scorer degraded"
tags: [runbook, risk]
updated: 2026-08-29
alert: FraudScorerDegraded
---
# Runbook: fraud scorer degraded

**Alert:** `FraudScorerDegraded` fires when the fraud scorer's p99 latency is
above **300 ms** or its error rate is above 1% for 10 minutes.

The payments-api calls the fraud scorer before capturing a payment, with a
**250 ms** timeout. If the scorer does not answer in time, the payment is
not blocked: it is captured and queued for asynchronous review instead.
That keeps checkout working but raises fraud risk.

## 1. Check the model service

The fraud scorer runs a gradient-boosted model loaded at startup. On the
"fraud scorer" dashboard check latency per model version, pod memory, and the
feature store's latency. Feature store slowness is the most common cause.

## 2. Roll back the model

Models are deployed like code, with a version label. If a new model version
went out in the last 24 hours, roll back to the previous version with the
flag `risk.fraud-model-version`.

## 3. Fallback rules

If the scorer is down for more than 30 minutes, the Risk team on-call
enables the **static rules fallback** with the flag `risk.static-rules`,
which blocks the highest-risk patterns (for example, many cards from one
device) without the model.
