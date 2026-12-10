---
title: Branching and releases
tags: [engineering, process, deploys]
updated: 2026-04-10
---
# Branching and releases

We use **trunk-based development**. Everyone merges small changes into
`main` at least daily. Long-lived feature branches are not allowed;
unfinished work hides behind feature flags.

## Branch names

Use `type/TICKET-short-description`, for example
`fix/PAY-1182-refund-rounding`. Types: `feat`, `fix`, `chore`, `docs`.

## Versions

Services are deployed continuously from `main` and are not versioned for
customers. The public API has dated versions (for example `2026-06-01`);
breaking changes ship only in a new API version, announced at least
**six months** before the old version is retired.

## Hotfixes

A hotfix is a normal change merged to `main` and deployed through the
normal pipeline, with an expedited review. We do not patch production by
hand.
