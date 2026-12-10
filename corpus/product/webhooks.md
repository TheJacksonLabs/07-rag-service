---
title: Webhooks
tags: [product, api, webhooks]
updated: 2026-10-14
---
# Webhooks

Webhooks notify your server when something happens in your account, like a
payment being captured or a payout being paid.

## Setting up

Add an endpoint URL in the dashboard under Developers, Webhooks, and choose
the events you want. Endpoints must use HTTPS. You can have up to **16
endpoints** per account.

## Verifying signatures

Every webhook carries a `Larkspur-Signature` header: an HMAC-SHA256 of the
timestamp and the raw request body, using your endpoint's signing secret.
Reject requests whose signature does not match, or whose timestamp is more
than **5 minutes** old, to prevent replay attacks.

## Responding

Return any 2xx status within **10 seconds**. Do slow work after responding,
in a background job. Any other status, or a timeout, counts as a failure.

## Retries

Failed deliveries are retried with exponential backoff for up to **3 days**.
Events can arrive more than once and out of order: use the event ID to
deduplicate, and the object's state, not the event order, as the truth.

## IP addresses

Webhooks come from a fixed set of IP addresses listed in the dashboard. We
announce changes six weeks in advance.
