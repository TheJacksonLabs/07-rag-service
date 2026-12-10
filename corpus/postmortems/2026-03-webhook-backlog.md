---
title: "Postmortem: webhook backlog on 9 March 2026"
tags: [postmortem, webhooks]
updated: 2026-03-14
---
# Postmortem: webhook backlog on 9 March 2026

**Severity:** SEV2. **Duration:** 3 hours 20 minutes.

## Summary

The webhooks-dispatcher stopped consuming events after a poison message, an
event with a 2 MB metadata field, made every consumer crash while
serialising it. Webhooks were delayed by up to **3 hours** for all
merchants. No webhooks were lost.

## What happened

The dispatcher retried the poison message forever instead of sending it to
the dead letter topic, because the crash happened before the retry counter
was saved. Consumer lag reached 1.9 million messages.

## Action items

- Persist the retry counter before processing a message (done).
- Limit metadata fields to 50 keys and 500 characters per value at the API
  (done).
- Alert on consumer lag for the dispatcher after 10 minutes instead of 30
  (done).
