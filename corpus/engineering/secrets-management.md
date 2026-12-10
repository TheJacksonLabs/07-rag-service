---
title: Secrets management
tags: [engineering, security]
updated: 2026-06-30
---
# Secrets management

Secrets are API keys, passwords, certificates and anything else that grants
access. They live in **HashiCorp Vault**, and nowhere else.

## Rules

- Never commit a secret to Git. The secret scanner blocks pushes that look
  like secrets; if it fires, rotate the secret anyway, because it may already
  be in someone's clone.
- Applications read secrets from Vault at startup through the Vault agent
  sidecar. Secrets are never baked into images.
- Database credentials are **dynamic**: Vault creates short-lived Postgres
  users with a 24-hour lease.

## Rotation

Static secrets (third-party API keys, signing keys) are rotated every
**90 days**, and immediately when someone who had access leaves the team.
The rotation procedure for customer-facing API keys is in the runbook
[Rotating API keys](../runbooks/rotate-api-keys.md).

## Break glass

If Vault is down during an incident, two members of the Platform team can
unseal the break-glass credentials together. Every use is reviewed in the
next reliability review.
