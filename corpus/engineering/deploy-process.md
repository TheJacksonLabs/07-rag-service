---
title: Deploying to production
tags: [engineering, deploys]
updated: 2026-09-20
---
# Deploying to production

Every merge to `main` builds an image and deploys it automatically, first to
staging, then to production. This page explains the pipeline, the rules, and
what to do when a deploy goes wrong.

## The pipeline

1. **Build:** CI builds the container image, runs tests and scans it.
2. **Staging:** Argo CD deploys the image to staging. The smoke test suite
   runs against staging; failures stop the pipeline.
3. **Canary:** in production, the new version first receives **5% of
   traffic** for **15 minutes**. Argo Rollouts compares its error rate and
   p99 latency with the stable version.
4. **Full rollout:** if the canary is healthy, traffic moves to 25%, 50% and
   then 100%, with five-minute pauses.

If the canary's error rate is more than **1.5 times** the stable version's,
or its p99 latency is more than 20% higher, the rollout is aborted and
traffic returns to the stable version automatically.

## Deploy windows

Production deploys run from **Monday to Thursday, 09:00 to 16:00 Lisbon
time**. Outside the window, the pipeline stops after staging. Fixes for an
active incident can deploy at any time with the incident commander's
approval.

## Deploy freeze

There is a company-wide deploy freeze from **15 December to 3 January** and
during the Black Friday week, because those are our customers' busiest days.
Exceptions need approval from the VP of Engineering.

## Database changes

Schema migrations run as a separate step before the application rollout and
must be backward compatible with the running version. See
[database migrations](database-migrations.md).

## When a deploy goes wrong

Roll back first, investigate later. See the runbook
[Rolling back a deploy](../runbooks/rollback-a-deploy.md). Rolling back is
never a failure; leaving a bad version running is.
