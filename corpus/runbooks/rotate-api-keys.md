---
title: "Runbook: rotating merchant API keys"
tags: [runbook, security, auth-gateway]
updated: 2026-06-30
---
# Runbook: rotating merchant API keys

Use this when a merchant's secret API key may have leaked (they pushed it to
a public repository, for example), or when the merchant asks.

## Rolling rotation

1. In the admin dashboard, open the merchant, then API keys, then **Roll
   key**.
2. Choose how long the old key keeps working: immediately, 1 hour, 24 hours
   or **7 days** (the maximum).
3. The new key is shown once to the merchant in their dashboard. Larkspur
   staff can never see a full secret key.

If the key is known to be compromised, choose **immediately** even though
the merchant's integration will break until they deploy the new key.

## Check for abuse

After a leak, check the merchant's API logs for the last 30 days for requests
from unfamiliar IP addresses. Refunds and payouts created from unknown
addresses are a SEV1: declare an incident and involve the security team.

## Publishable keys

Publishable keys (`pk_live_...`) are meant to be public and do not need
rotation after exposure.
