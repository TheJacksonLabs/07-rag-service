---
title: Code review guidelines
tags: [engineering, process]
updated: 2026-04-10
---
# Code review guidelines

Every change to production code is reviewed by at least one other engineer.
Changes to the ledger, payments-api money paths, or authentication need
**two approvals**, one of them from the owning team.

## As an author

- Keep pull requests small: under about **400 changed lines**. Large
  changes get split or reviewed in a call.
- Write a description that says *why*, not just *what*, and how you tested
  it.
- Do not merge your own change without approval, even if you are an admin.

## As a reviewer

- Review within **one working day**. If you cannot, say so and suggest
  someone else.
- Distinguish blocking comments from suggestions. Prefix optional ones with
  "nit:".
- Look for correctness, tests, security and operability (logs, metrics,
  rollback) before style. Formatting is the linter's job.

## Automation

CI must be green before merge: unit and integration tests, the linter, the
dependency vulnerability scan and the secret scanner. Branch protection
enforces this; it cannot be bypassed without a VP's approval recorded in the
change ticket.
