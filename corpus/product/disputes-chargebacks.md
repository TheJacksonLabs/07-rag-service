---
title: Disputes and chargebacks
tags: [product, payments, disputes]
updated: 2026-06-18
---
# Disputes and chargebacks

A dispute (or chargeback) happens when a cardholder asks their bank to
reverse a payment. The bank takes the money back immediately while the
dispute is decided.

## What happens

1. We debit the disputed amount plus the **EUR 15** dispute fee from your
   balance and send a `dispute.created` webhook.
2. You have **7 days** to respond with evidence in the dashboard: receipts,
   delivery confirmation, customer communication.
3. The card network decides, usually within **60 to 75 days**.
4. If you win, the amount and the fee are returned to your balance.

## Dispute rate

If your disputes exceed **0.9%** of your payments in a month, the card
networks may put you in a monitoring programme with extra fees. We will
contact you before that happens.
