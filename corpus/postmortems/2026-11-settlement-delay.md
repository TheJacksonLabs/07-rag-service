---
title: "Postmortem: delayed payouts on 16 November 2026"
tags: [postmortem, settlement]
updated: 2026-11-20
---
# Postmortem: delayed payouts on 16 November 2026

**Severity:** SEV1. **Duration of impact:** payouts arrived one day late.

## Summary

The FX rate provider failed to deliver rates for the previous day. The
settlement batch failed in its `compute_fees` stage at 02:14 UTC and was
re-run three times without success. Nobody escalated until 09:40 UTC, too
late for the 10:00 UTC bank cut-off, so **all payouts for the day arrived one
working day late**.

## Root causes

- The batch failure alert was SEV2 at all times and nobody felt ownership of
  the deadline.
- There was no manual way to enter FX rates.

## Action items

- The `SettlementBatchFailed` alert becomes SEV1 at 08:00 UTC (done).
- The Treasury team can enter FX rates manually (done).
