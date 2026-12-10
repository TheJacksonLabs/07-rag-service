---
title: Testing strategy
tags: [engineering, process, testing]
updated: 2026-02-18
---
# Testing strategy

## The pyramid we actually use

- **Unit tests** for pure logic: fee calculations, currency rounding,
  state machines. Fast, many, no I/O.
- **Integration tests** against real dependencies in containers
  (Testcontainers): Postgres, Kafka, Redis. No mocked databases; mocks hide
  exactly the bugs we care about.
- **Contract tests** between services, so a change in one service's events
  cannot silently break a consumer.
- **Smoke tests** against staging after every deploy.

## Rules

- Every bug fix comes with a test that fails before the fix.
- Money code (anything that computes amounts) needs **property-based
  tests** as well as examples.
- Flaky tests are quarantined within a day and fixed or deleted within a
  week. A test that fails randomly teaches people to ignore red builds.

## Coverage

We do not enforce a coverage percentage. We do require that every branch in
money-handling code is exercised, and reviewers check this.
