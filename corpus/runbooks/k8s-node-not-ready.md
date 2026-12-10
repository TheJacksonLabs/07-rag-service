---
title: "Runbook: Kubernetes node not ready"
tags: [runbook, kubernetes]
updated: 2026-04-14
alert: KubeNodeNotReady
---
# Runbook: Kubernetes node not ready

**Alert:** `KubeNodeNotReady` fires when a node has been `NotReady` for
more than **5 minutes**.

## 1. One node or many?

One node is routine: hardware and instances fail. Many nodes at once is an
incident: suspect the network, the AMI, or an AWS problem in one
availability zone.

## 2. One node

1. `kubectl describe node <name>` and read the conditions and events.
2. If the node is unreachable, cordon it: `kubectl cordon <name>`.
3. Drain it: `kubectl drain <name> --ignore-daemonsets
   --delete-emptydir-data`.
4. Terminate the instance in the EC2 console or with the AWS CLI. The
   Karpenter autoscaler replaces it within a few minutes.

## 3. Many nodes in one zone

Check the AWS Health dashboard. If one availability zone is impaired, our
services spread over three zones and should keep running; make sure the
PodDisruptionBudgets are not blocking rescheduling, and tell the incident
channel.
