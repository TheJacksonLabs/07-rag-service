---
title: "Postmortem: refund rounding error on 18 August 2026"
tags: [postmortem, payments-api]
updated: 2026-08-25
---
# Postmortem: refund rounding error on 18 August 2026

**Severity:** SEV1. **Duration of impact:** 2 hours 5 minutes.

## Summary

A change to the refund calculation rounded partial refunds in zero-decimal
currencies (JPY and KRW) incorrectly, refunding **100 times** the intended
amount. **214 refunds** were affected, totalling the equivalent of
EUR 38,400 in over-refunds. The deploy passed the canary because error rates
did not change: the bug produced wrong numbers, not errors.

## Root causes

- The currency's exponent was hardcoded to 2 in a new code path.
- Tests covered EUR and USD only.

## Action items

- Property-based tests for every money calculation, across all supported
  currencies (done).
- A ledger invariant check that alerts when refunds exceed the original
  payment (done).
- Recovering over-refunded amounts with the affected merchants' consent
  (done, all recovered by 30 September).
