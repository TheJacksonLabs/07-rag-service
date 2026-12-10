---
title: "Runbook: webhook delivery failures"
tags: [runbook, webhooks]
updated: 2026-10-14
alert: WebhookDeliveryFailureRate
---
# Runbook: webhook delivery failures

**Alert:** `WebhookDeliveryFailureRate` fires when more than **10%** of
webhook delivery attempts fail across all merchants for 15 minutes.

Remember that individual merchants' endpoints fail all the time; that is
normal and is handled by retries. This alert is about failures across many
merchants, which usually means a problem on our side.

## How retries work

A webhook is retried with exponential backoff for up to **3 days**: after
1 minute, 5 minutes, 30 minutes, 2 hours, then every 6 hours. After 3 days
it is marked as failed and the merchant can resend it from the dashboard.
A merchant endpoint that fails every attempt for **5 days** is disabled and
the merchant gets an email.

## 1. Our side or theirs?

On the "webhooks" dashboard, group failures by reason:

- `timeout` and `connection_refused` spread over many merchants: check our
  egress (the NAT gateways and the egress proxy).
- `tls_error` across many merchants: check whether a CA bundle update was
  deployed recently.
- `4xx` from many merchants at once: check whether we changed the payload
  or the signature format.

## 2. The egress proxy

All webhooks leave through the egress proxy so merchants can allowlist our
IP addresses. If the proxy is unhealthy, restart it with
`kubectl -n integrations rollout restart deploy/egress-proxy`. The list of
our egress IP addresses must never change without six weeks' notice to
merchants.

## 3. Backlog

If the dispatcher was down, a large backlog will build up. It drains at about
**2,000 webhooks per second**; tell support how long it will take.
