---
title: Writing postmortems
tags: [engineering, incidents]
updated: 2026-05-01
---
# Writing postmortems

A postmortem explains what happened, why, and what we will change so it
cannot happen the same way again.

## Blameless

We assume everyone acted reasonably given what they knew at the time.
Write "the deploy pipeline allowed an unreviewed config change", not "Sam
pushed a bad config". People who fear blame hide information, and hidden
information causes the next incident.

## The template

1. **Summary:** two or three sentences anyone in the company can understand.
2. **Impact:** who was affected, for how long, and how much (payments
   failed, money delayed, webhooks late).
3. **Timeline:** in UTC, from the first sign of trouble to resolution.
4. **Root causes and contributing factors:** use "five whys", and stop when
   you reach something we can change.
5. **What went well / what went badly.**
6. **Action items:** each with an owner and a due date, tracked as tickets
   with the `postmortem` label.

## Review

Postmortems for SEV1 incidents are reviewed in the monthly **reliability
review** meeting, held on the first Thursday of each month. Action items
from SEV1 postmortems must be done within **30 days**.
