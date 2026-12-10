---
title: "Runbook: card authorisation timeouts"
tags: [runbook, payments-api, card-networks]
updated: 2026-08-11
alert: CardAuthTimeouts
---
# Runbook: card authorisation timeouts

**Alert:** `CardAuthTimeouts` fires when more than **1%** of authorisation
requests to a card network time out over 10 minutes.

Authorisations go to the card networks through our acquiring partners. The
payments-api waits **8 seconds** for an authorisation response, then retries
once on a different connection. If the retry also times out, the payment
fails with `ERR-5004` and the customer sees `card_network_timeout`.

## 1. One network or all?

The "card networks" dashboard splits timeouts by network (Visa, Mastercard,
Amex) and by acquirer. If one network is affected, check its status page;
there is usually nothing we can fix ourselves.

## 2. Route around the problem

If one acquirer is timing out and the other is healthy, move traffic with
the feature flag `payments.acquirer-routing`: set the healthy acquirer's
weight to 100. This takes effect within one minute. Note the change in the
incident channel; routing must be restored to the normal **70/30** split
when the acquirer recovers.

## 3. Do not raise the timeout

Raising the authorisation timeout above 8 seconds makes things worse:
customers' checkout pages time out first and they retry, doubling traffic.

## 4. Merchant communication

If timeouts last more than 30 minutes, the communications lead posts on the
status page under "Card processing".
