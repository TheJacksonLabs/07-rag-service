---
title: "Runbook: Kafka consumer lag"
tags: [runbook, kafka]
updated: 2026-06-25
alert: KafkaConsumerLagHigh
---
# Runbook: Kafka consumer lag

**Alert:** `KafkaConsumerLagHigh` fires when a consumer group is more than
**50,000 messages** behind on any topic for 10 minutes.

## 1. Which consumer

The alert names the consumer group. The important ones:

- `webhooks-dispatcher`: customers receive webhooks late. Customer-visible.
- `settlement-batch-loader`: must catch up before the 02:00 UTC settlement
  run, or settlement is delayed.
- `fraud-scorer`: fraud scores arrive late; risky payments may be captured
  before review.
- `analytics-sink`: internal only. Lag here is a SEV3.

## 2. Is it consuming at all?

On the "Kafka consumers" dashboard, compare the consume rate with the produce
rate. If the consume rate is zero, the consumers are stuck: check pod
restarts and the logs for a poison message (the same offset failing over and
over).

## 3. Poison messages

Consumers send a message that fails **5 times** to the topic's dead letter
topic (`<topic>.dlq`) and move on. If a consumer is stuck on a message
instead, it is a bug: page the owning team. Do not skip offsets by hand
without the owning team: skipping a payment event can lose money.

## 4. Too slow

If the consumers are healthy but slower than the producers, scale them out,
up to the number of partitions of the topic (most topics have **24
partitions**). More consumers than partitions do nothing.
