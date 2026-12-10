---
title: The sandbox environment
tags: [product, api, testing]
updated: 2026-04-02
---
# The sandbox environment

The sandbox is a complete copy of the Larkspur API that never moves real
money. Use it to build and test your integration.

## Keys

Sandbox keys start with `sk_test_` and `pk_test_`. Live keys start with
`sk_live_` and `pk_live_`. A test key never works in live mode, and the
other way round.

## Test cards

- `4242 4242 4242 4242`: always succeeds.
- `4000 0000 0000 0002`: always declined with `card_declined`.
- `4000 0000 0000 9995`: declined with `insufficient_funds`.
- `4000 0027 6000 3184`: requires 3-D Secure authentication.

Use any future expiry date and any three-digit CVC.

## Differences from live

Sandbox data is deleted after **90 days** of account inactivity. Webhooks in
the sandbox are retried for only 24 hours. Payouts in the sandbox are
simulated and never reach a bank.
