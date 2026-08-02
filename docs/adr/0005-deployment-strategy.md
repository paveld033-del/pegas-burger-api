# ADR 0005: Compose on a VPS with health-gated start-first deploys

Status: accepted · Date: 2026-08-02

## Context
First production target is one Hetzner-class VPS. Deploys must be safe,
repeatable, reversible, and must not require Kubernetes.

## Decision
Docker Compose with `deploy.replicas: 2` for the API behind Traefik.
Deployment = GitHub Actions → SSH → `deploy.sh <image:git-sha>`:

1. pull immutable image (Git-SHA tag; `latest` refused by the script),
2. one-shot `migrate` job (expand/contract migrations),
3. `docker compose up -d --wait` with `update_config.order: start-first`,
4. readiness + version verification (`verify-deployment.sh`),
5. failure → automatic rollback to the previous recorded release.

Release history (last 10 tags) is kept in `/opt/pegas/releases/history`.

## Honest limitation
This is a **near-zero-downtime rolling replace**, not blue-green: for a short
window old and new replicas serve traffic simultaneously (which
expand/contract migrations must — and do — tolerate). A brief blip is
possible if both replicas restart between Traefik health probes. True
blue-green (two full stacks + router switch) was rejected for the base
template as double-RAM complexity with marginal benefit at this scale.

## Migration path
The same image and health checks work unchanged under Docker Swarm or
Kubernetes when multi-server orchestration becomes necessary (scaling.md
stage 3).
