---
title: Refunds
tags: [product, payments]
updated: 2026-03-30
---
# Refunds

You can refund a captured payment in full or in part, from the dashboard or
with `POST /v1/refunds`.

## Rules

- Refunds are possible for up to **180 days** after the payment was captured.
- You can make several partial refunds, as long as their total does not
  exceed the original amount.
- The refund is taken from your Larkspur balance. If your balance is too low,
  the refund waits until enough funds arrive, for up to 7 days, and is then
  cancelled.

## Timing

Refunds reach the customer's card in **5 to 10 working days**, depending on
their bank. The refund object has a status: `pending`, `succeeded`, `failed`
or `canceled`.

## Fees

Refunds have no fee, but the fee for the original payment is not returned.
