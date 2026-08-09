# ADR 0005: Compose on a VPS with health-gated deploys

Status: accepted · Date: 2026-08-02

## Context
First production target is one Hetzner-class VPS. Deploys must be safe,
repeatable, reversible, and must not require Kubernetes.

## Decision
Docker Compose with `deploy.replicas: 2` for the API behind Traefik.
Deployment = GitHub Actions → SSH → `deploy.sh <image:git-sha>`:

1. pull immutable image (Git-SHA tag; `latest` refused by the script),
2. one-shot `migrate` job (expand/contract migrations),
3. `docker compose up -d --wait`,
4. readiness + version verification (`verify-deployment.sh`),
5. failure → automatic rollback to the previous recorded release.

Release history (last 10 tags) is kept in `/opt/pegas/releases/history`.

## Honest limitation
Compose waits for container health but does not implement Swarm's
`update_config.order: start-first`; it cannot promise a rolling replacement or
zero downtime. Two API replicas make runtime process failures less disruptive,
and Traefik removes an unready replica from routing. A deployment can still
briefly interrupt traffic on this single VPS. True zero-downtime deployments
require an orchestrator and at least two hosts behind an external load
balancer.

## Migration path
The same image and health checks work unchanged under Docker Swarm or
Kubernetes when multi-server orchestration becomes necessary (scaling.md
stage 3).
