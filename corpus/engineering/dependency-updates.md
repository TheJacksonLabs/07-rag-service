---
title: Dependency updates
tags: [engineering, security, process]
updated: 2026-01-28
---
# Dependency updates

**Renovate** opens pull requests for dependency updates in every repository.

## Service levels

- **Critical vulnerabilities** (CVSS 9.0 or higher) in a production
  dependency: patched within **48 hours**.
- **High** (7.0 to 8.9): within **14 days**.
- Everything else: in the weekly batch.

## The weekly batch

Every team spends Monday morning merging the week's Renovate pull requests.
Minor and patch updates with green CI are merged automatically for tier 3
services. Tier 1 and tier 2 services merge them by hand, after reading the
changelog.

## Base images

Container base images are rebuilt every week even if nothing changed, so
operating system patches arrive without anyone remembering to do it.
