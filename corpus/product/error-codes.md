---
title: API error codes
tags: [product, api, errors]
updated: 2026-09-02
---
# API error codes

Every error response has an HTTP status, a machine-readable `code`, and a
human-readable `message`. Build your error handling on `code`; messages may
change.

## Request errors (4xx)

| Code | HTTP | Meaning |
|---|---|---|
| `invalid_request` | 400 | A parameter is missing or invalid. The `param` field names it. |
| `authentication_failed` | 401 | The API key is missing, invalid or revoked. |
| `insufficient_permissions` | 403 | A restricted key was used for an endpoint it cannot call. |
| `resource_missing` | 404 | The object does not exist in this account. |
| `idempotency_conflict` | 409 | The same idempotency key was reused with different parameters. |
| `rate_limited` | 429 | Too many requests; see rate limits. |

## Payment errors (402)

| Code | Meaning | What to do |
|---|---|---|
| `card_declined` | The issuing bank declined the payment. | Ask for another card. |
| `insufficient_funds` | The card has insufficient funds. | Ask for another card. |
| `expired_card` | The card has expired. | Ask the customer to update their card. |
| `incorrect_cvc` | The security code is wrong. | Ask the customer to re-enter it. |
| `authentication_required` | 3-D Secure authentication is needed. | Redirect to the authentication flow. |
| `card_network_timeout` | The card network did not answer in time. | Safe to retry with the same idempotency key. |

## Server errors (5xx)

Server errors have the code `api_error` and include an internal reference
such as `ERR-5003` in the `reference` field. Quote it when you contact
support. Server errors are safe to retry with the same idempotency key.
