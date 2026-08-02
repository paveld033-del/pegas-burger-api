# ADR 0003: Uvicorn as the production ASGI server

Status: accepted · Date: 2026-08-02

## Context
The service needs a mature, well-supported ASGI server for FastAPI with
predictable operations under Docker/Traefik.

## Decision
`uvicorn[standard]` (0.52 at time of writing), one process per container,
scaled by container replicas:

    uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8000 \
      --proxy-headers --forwarded-allow-ips "*" --timeout-graceful-shutdown 20

## Rationale
- The FastAPI-documented default path; enormous production footprint.
- `standard` extra enables uvloop + httptools on Linux for a meaningful
  event-loop speedup with zero code changes.
- One process per container keeps images simple, lets the orchestrator own
  replica count, and makes CPU/memory limits per replica meaningful.
- exec-form CMD → uvicorn is PID 1 and receives SIGTERM directly; graceful
  shutdown drains in-flight requests (compose `stop_grace_period: 30s` >
  uvicorn's 20s drain window).

## Alternatives
- **Gunicorn+UvicornWorker**: useful for in-process worker management on bare
  VMs; redundant behind a container orchestrator, adds a supervision layer.
  The deprecated `tiangolo/uvicorn-gunicorn-fastapi` image is explicitly avoided.
- **Granian**: promising Rust server; smaller ecosystem/operational track
  record. Revisit when its FastAPI story matures; switching is a CMD change.
- **Hypercorn**: needed only for HTTP/3 / trio; neither applies (HTTP/2+3
  terminate at Traefik).
