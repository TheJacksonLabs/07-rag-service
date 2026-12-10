---
title: "Runbook: DNS resolution failures"
tags: [runbook, networking]
updated: 2026-10-28
alert: DnsResolutionErrors
---
# Runbook: DNS resolution failures

**Alert:** `DnsResolutionErrors` fires when more than **1%** of DNS lookups
from a cluster fail for 5 minutes.

## Symptoms

Services log `UnknownHostException` (Java) or `no such host` (Go), usually
for some names but not all. Errors look random because different pods hit
different CoreDNS replicas.

## 1. CoreDNS

```
kubectl -n kube-system get pods -l k8s-app=kube-dns
kubectl -n kube-system top pods -l k8s-app=kube-dns
```

If CoreDNS pods are restarting or CPU throttled, scale them up:
`kubectl -n kube-system scale deploy/coredns --replicas=6`.

## 2. NodeLocal DNSCache

Every node runs NodeLocal DNSCache. If only some nodes are affected, the
cache on those nodes may be broken: cordon and drain the node.

## 3. The ndots trap

Kubernetes resolves short names by trying each search domain first. An
application that looks up external names without a trailing dot can make
five DNS queries per lookup. Our pod spec sets `ndots: 2`; if you see huge
query volumes for names like `api.acquirer.example.svc.cluster.local`,
something overrode it.

## 4. Upstream

If cluster DNS is healthy but external names fail, check the AWS Route 53
Resolver health and the VPC's DNS settings.
