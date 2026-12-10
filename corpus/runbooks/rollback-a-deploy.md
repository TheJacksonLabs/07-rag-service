---
title: "Runbook: rolling back a deploy"
tags: [runbook, deploys]
updated: 2026-09-20
---
# Runbook: rolling back a deploy

Roll back first, investigate later. Rolling back is always allowed, at any
time, without approval, including during a deploy freeze.

## With Argo CD (preferred)

1. Open the application in Argo CD.
2. Choose **History and rollback** and pick the last healthy revision.
3. Confirm. Argo Rollouts shifts traffic back to the previous version within
   about **2 minutes**.

Or from the command line:

```
kubectl argo rollouts undo <rollout-name> -n <namespace>
```

## After rolling back

- Pause automatic sync for the application, or the next merge will deploy
  the bad version again.
- Post in **#deploys** what you rolled back and why.
- Revert the bad commit on `main`, or fix forward with a reviewed change.

## When rollback is not enough

If the bad version ran a database migration, the old version may not work
with the new schema. This is why migrations must be backward compatible
(expand and contract). If they were not, page the owning team and the
database guild.
