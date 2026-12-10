---
title: Database migrations
tags: [engineering, databases]
updated: 2026-07-07
---
# Database migrations

Schema changes are made with **Flyway** migrations in the service's
repository. They run in production before the new application version rolls
out, so the old version must keep working with the new schema.

## Expand and contract

Never rename or drop a column in one step. Instead:

1. **Expand:** add the new column or table. Deploy code that writes both.
2. **Backfill:** copy old data in batches of at most **10,000 rows**, with a
   pause between batches.
3. **Switch:** deploy code that reads the new column.
4. **Contract:** in a later release, stop writing the old column and drop it.

## Locks

Adding an index on a large table must use `CREATE INDEX CONCURRENTLY`.
Migrations on the ledger database set `lock_timeout = '3s'`, so a migration
that cannot get its lock fails fast instead of blocking payments.

## Review

Every migration on a tier 1 database is reviewed by a member of the database
guild, in addition to the normal code review.
