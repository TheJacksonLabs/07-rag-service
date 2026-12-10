---
title: Access requests
tags: [engineering, security]
updated: 2026-06-30
---
# Access requests

Production access is **just-in-time**. Nobody has standing access to
production systems, including the CTO.

## Requesting access

Request access in the access portal (Opal), naming the system, the role,
the reason and a ticket or incident link. Access is granted for at most
**8 hours**. Read-only access to dashboards and logs does not need a request.

## Approvals

- Read-only database access: approved by any senior engineer on the owning
  team.
- Write access to a production database or the cardholder data environment:
  approved by the owning team's manager **and** a member of the security
  team.
- During a declared incident, the incident commander can approve any access
  for the people working on it.

## Audit

Every session in production is recorded. The security team reviews a sample
every week, and every write session to a tier 1 database.
