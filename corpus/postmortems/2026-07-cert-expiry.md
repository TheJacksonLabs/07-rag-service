---
title: "Postmortem: acquirer certificate expiry on 3 July 2026"
tags: [postmortem, tls, payments-api]
updated: 2026-07-10
---
# Postmortem: acquirer certificate expiry on 3 July 2026

**Severity:** SEV1. **Duration:** 26 minutes.

## Summary

The mTLS client certificate we use to connect to our secondary acquirer
expired at 00:00 UTC. All authorisations routed to that acquirer failed,
about **30% of card payments**, until traffic was routed to the primary
acquirer with the `payments.acquirer-routing` flag.

## Root causes

Acquirer client certificates are renewed by hand, and the only reminder was
a calendar entry belonging to an engineer who had left the company. The
certificate was not monitored.

## Action items

- Monitor all acquirer client certificates with the `CertificateExpiringSoon`
  alert, starting 21 days before expiry (done).
- Document the renewal procedure in a runbook (done).
- Ask both acquirers to support certificates with a two-year lifetime
  (in progress).
