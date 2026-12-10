---
title: Service catalog
tags: [engineering, architecture]
updated: 2026-10-01
---
# Service catalog

| Service | Owner team | Language | Tier | Slack channel |
|---|---|---|---|---|
| auth-gateway | Platform | Go | 1 | #team-platform |
| payments-api | Payments | Java | 1 | #team-payments |
| ledger | Ledger | Java | 1 | #team-ledger |
| webhooks-dispatcher | Integrations | Go | 2 | #team-integrations |
| settlement-batch | Ledger | Python | 1 | #team-ledger |
| payouts-service | Treasury | Java | 1 | #team-treasury |
| fraud-scorer | Risk | Python | 2 | #team-risk |
| analytics-sink | Data | Python | 3 | #team-data |
| dashboard (merchant UI) | Merchant Experience | TypeScript | 2 | #team-mx |
| docs-site | Merchant Experience | TypeScript | 3 | #team-mx |

## Tiers

- **Tier 1**: customer money or the public API stops if it is down. Has a
  24/7 primary and secondary on-call, an availability target of
  **99.95%**, and a tested restore procedure.
- **Tier 2**: important, degraded experience if down. 24/7 on-call, target
  99.9%.
- **Tier 3**: internal or best effort. Business-hours support only.

Every service must have an owner team, a runbook folder and a dashboard
before it reaches production.
