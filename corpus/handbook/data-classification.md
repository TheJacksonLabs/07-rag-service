---
title: Data classification
tags: [handbook, security, data]
updated: 2026-04-01
---
# Data classification

Every piece of data at Larkspur has one of four classes. The class decides
where the data may live and who may see it.

| Class | Examples | Rules |
|---|---|---|
| Public | Marketing site, public API docs | Anyone |
| Internal | This handbook, roadmaps, most Slack | Employees and contractors |
| Confidential | Customer contracts, salaries, unreleased financials | Need-to-know, approved systems only |
| Restricted | Card numbers (PAN), bank account numbers, API secrets, government IDs | Only inside the cardholder data environment (CDE) |

## Restricted data

Restricted data never leaves the CDE. In particular:

- Never copy a card number, even a test-looking one, into a ticket, log,
  spreadsheet or chat.
- Logs must mask card numbers to the first six and last four digits.
- Production database snapshots containing restricted data cannot be
  restored outside the CDE; use the anonymised snapshots for debugging.

## Retention

Customer transaction records are kept for **7 years** for regulatory
reasons. Support tickets are deleted after **2 years**. Application logs are
kept for **30 days**.
