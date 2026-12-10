---
title: "Runbook: TLS certificate expiry"
tags: [runbook, tls]
updated: 2026-07-30
alert: CertificateExpiringSoon
---
# Runbook: TLS certificate expiry

**Alert:** `CertificateExpiringSoon` fires **21 days** before any monitored
certificate expires, and again at 7 days as a SEV2.

## Which certificates

- Public certificates (api.larkspur.example, dashboard, docs) are issued by
  Cloudflare and renewed automatically. If one alerts, Cloudflare renewal is
  failing: check the Cloudflare dashboard for validation errors.
- Internal service certificates come from cert-manager in each cluster and
  renew automatically 30 days before expiry. An alert means cert-manager is
  failing: check `kubectl get certificates -A` and the cert-manager logs.
- **Acquirer mTLS client certificates** are issued by our acquiring partners
  and are renewed **by hand**. These caused the July 2026 incident.

## Renewing an acquirer client certificate

1. Generate a new key and CSR in Vault's PKI path `pki/acquirers`.
2. Send the CSR to the acquirer's technical contact (listed in Vault next to
   the certificate) and ask for a signed certificate.
3. Store the signed certificate in Vault and trigger the payments-api
   rolling restart.
4. Confirm the new expiry date on the "certificates" dashboard.

The acquirer usually needs **5 working days** to sign a certificate, which is
why the first alert fires three weeks in advance.
