---
title: "Runbook: restoring a database from backup"
tags: [runbook, databases]
updated: 2026-07-19
---
# Runbook: restoring a database from backup

Use this when data was deleted or corrupted and must be recovered. It is a
SEV1 procedure for tier 1 databases.

## Backups we have

- **Automated RDS snapshots** every day, kept for **35 days**.
- **Point-in-time recovery** to any second within the last 35 days.
- **Monthly snapshots** copied to a separate AWS account in another region,
  kept for **7 years**.

## Procedure

1. Do **not** restore over the existing instance. Restore to a **new**
   instance with point-in-time recovery, to a time just before the damage.
2. Compare the restored data with production and extract only the rows you
   need.
3. Write the missing rows back through a reviewed script, with the
   owning team and a second engineer watching.

Restoring a 2 TB database takes about **90 minutes**. Plan your
communication accordingly.

## Drills

Every tier 1 database is restored in a drill once per **quarter**, and the
time it took is recorded on the service's page. An untested backup is not a
backup.
