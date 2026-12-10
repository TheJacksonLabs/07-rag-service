---
title: "Runbook: status page updates"
tags: [runbook, incidents, communication]
updated: 2026-05-01
---
# Runbook: status page updates

Our status page is at status.larkspur.example and is run on Atlassian
Statuspage. The communications lead updates it during incidents.

## Components

Card processing, Payouts, Webhooks, API, Dashboard and Sandbox. Pick the
components customers actually feel.

## Templates

- **Investigating:** "We are investigating elevated errors affecting
  [component]. We will post an update within 30 minutes."
- **Identified:** "We have identified the cause and are working on a fix.
  Payments are [not] affected."
- **Monitoring:** "A fix has been applied. We are monitoring the results."
- **Resolved:** "This incident has been resolved. [One sentence of impact.]"

## Rules

- First update within **15 minutes** for SEV1, 30 minutes for SEV2.
- Never name a partner (an acquirer, a bank, a cloud provider) as the cause
  in a public update without approval from Legal.
- Never give an estimated time of resolution unless the incident commander
  agrees to it.
