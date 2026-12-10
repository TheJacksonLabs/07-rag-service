---
title: CI pipeline
tags: [engineering, process, testing]
updated: 2026-09-20
---
# CI pipeline

CI runs on **GitHub Actions** with self-hosted runners in our AWS account.

## What runs on every pull request

1. Lint and formatting checks.
2. Unit tests.
3. Integration tests with Testcontainers.
4. The dependency vulnerability scan (Trivy) and the secret scanner
   (Gitleaks).
5. A container image build, which is not pushed.

The median pipeline takes about **9 minutes**. If a repository's pipeline
regularly takes more than **15 minutes**, the owning team must make it
faster: slow CI turns into large pull requests.

## On main

Merges to `main` run the same checks, push the image to ECR signed with
Cosign, and hand the image to Argo CD for deployment.

## Caching

Dependency caches are keyed on the lockfile hash. If a build behaves
strangely, re-run it with the "clear cache" workflow input before
debugging.
